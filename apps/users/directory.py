import ssl
import uuid
from dataclasses import dataclass
from urllib.parse import urlparse
from django.conf import settings
from ldap3 import Server,Connection,Tls,SUBTREE,NONE
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars

class DirectoryUnavailable(Exception): pass

@dataclass(frozen=True)
class DirectoryPerson:
    external_id:str
    username:str
    email:str
    name:str
    department:str
    enabled:bool
    dn:str

class DirectoryClient:
    def __init__(self):
        from apps.system.directory_config import effective_directory
        self.config=effective_directory()
        url=urlparse(self.config.server_uri)
        if url.scheme not in ['ldap','ldaps'] or not url.hostname or url.username or url.query:
            raise DirectoryUnavailable('Invalid directory endpoint')
        self.start_tls=url.scheme=='ldap' and self.config.start_tls
        # Plain LDAP does not load a CA or negotiate TLS. Encrypted modes still verify certificates.
        tls=(Tls(validate=ssl.CERT_REQUIRED,ca_certs_file=self.config.ca_cert_file or None,
                 valid_names=[url.hostname]) if url.scheme=='ldaps' or self.start_tls else None)
        self.server=Server(url.hostname,port=url.port or (636 if url.scheme=='ldaps' else 389),
            use_ssl=url.scheme=='ldaps',tls=tls,get_info=NONE,connect_timeout=self.config.timeout)
    def connection(self,user,password):
        connection=Connection(self.server,user=user,password=password,receive_timeout=self.config.timeout,
            raise_exceptions=False,auto_referrals=False)
        try:
            if not connection.open():
                # ldap3 open may return None on success; closed is the authoritative signal.
                if connection.closed: raise DirectoryUnavailable()
            if self.start_tls and not connection.start_tls(): raise DirectoryUnavailable()
            if not connection.bind():
                code=connection.result.get('result')
                if code==49:
                    connection.unbind(); return None
                raise DirectoryUnavailable()
            return connection
        except (LDAPException,OSError,DirectoryUnavailable) as exc:
            connection.unbind(); raise DirectoryUnavailable() from exc
    def service(self):
        connection=self.connection(self.config.bind_dn,self.config.password)
        if not connection: raise DirectoryUnavailable()
        return connection
    @staticmethod
    def person(entry,email_attribute='mail'):
        data=entry.entry_attributes_as_dict
        def value(key,default=''):
            values=data.get(key,[])
            return values[0] if values else default
        raw=getattr(entry,'entry_raw_attributes',{}).get('objectGUID',[])
        guid=raw[0] if raw else value('objectGUID')
        if isinstance(guid,bytes): guid=str(uuid.UUID(bytes_le=guid))
        if not guid: raise DirectoryUnavailable('Directory identity missing')
        return DirectoryPerson(str(guid).lower(),str(value('sAMAccountName')).lower(),str(value(email_attribute)),
            str(value('displayName')),str(value('department')),not bool(int(value('userAccountControl',0))&2),entry.entry_dn)
    def authenticate(self,username,password):
        if not username or not password: return None
        account=username[3:] if username.lower().startswith('ad.') else username
        escaped=escape_filter_chars(account)
        query=f'(&{self.config.user_filter}(|(sAMAccountName={escaped})(userPrincipalName={escaped})))'
        service=self.service()
        try:
            ok=service.search(self.config.search_base,query,SUBTREE,attributes=list(set(settings.LDAP_ATTRIBUTES+[self.config.email_attribute])),size_limit=2)
            if service.result.get('result') not in [0]: raise DirectoryUnavailable()
            if not ok or len(service.entries)!=1: return None
            person=self.person(service.entries[0],self.config.email_attribute)
        finally: service.unbind()
        if not person.enabled: return person
        bound=self.connection(person.dn,password)
        if not bound: return None
        bound.unbind(); return person
    def all_people(self):
        service=self.service()
        try:
            entries=list(service.extend.standard.paged_search(self.config.search_base,
                self.config.user_filter,search_scope=SUBTREE,attributes=list(set(settings.LDAP_ATTRIBUTES+[self.config.email_attribute])),
                paged_size=500,generator=True))
            if service.result.get('result')!=0: raise DirectoryUnavailable()
            result=[]
            for entry in entries:
                if entry.get('type')!='searchResEntry': continue
                # Reuse parser with the public entry attribute contract.
                from types import SimpleNamespace
                attrs={k:v if isinstance(v,list) else [v] for k,v in entry['attributes'].items()}
                result.append(self.person(SimpleNamespace(entry_attributes_as_dict=attrs,entry_raw_attributes=entry.get('raw_attributes',{}),entry_dn=entry['dn']),self.config.email_attribute))
            return result
        except (LDAPException,OSError) as exc: raise DirectoryUnavailable() from exc
        finally: service.unbind()

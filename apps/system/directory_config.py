import base64,hashlib,re
from types import SimpleNamespace
from urllib.parse import urlparse
from django.conf import settings
from cryptography.fernet import Fernet,InvalidToken
from rest_framework import serializers
from .models import DirectoryConfiguration

def cipher():
    # Domain-separated derivation from the persistent server secret; rotation requires re-saving passwords.
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(('edms.directory:'+settings.SECRET_KEY).encode()).digest()))

def directory_enabled():
    row=DirectoryConfiguration.objects.filter(pk=1).first()
    return row.enabled if row else settings.LDAP_ENABLED

def decrypt_password(row):
    try:return cipher().decrypt(row.password_encrypted.encode()).decode() if row.password_encrypted else ''
    except InvalidToken as exc:
        from apps.users.directory import DirectoryUnavailable
        raise DirectoryUnavailable('Directory credential key mismatch') from exc

def effective_directory():
    row=DirectoryConfiguration.objects.filter(pk=1).first()
    if not row:
        return SimpleNamespace(enabled=settings.LDAP_ENABLED,server_uri=settings.LDAP_SERVER_URI,
            search_base=settings.LDAP_USER_SEARCH_BASE,bind_dn=settings.LDAP_BIND_DN,password=settings.LDAP_BIND_PASSWORD,
            start_tls=settings.LDAP_START_TLS,ca_cert_file=settings.LDAP_CA_CERT_FILE,
            user_filter=settings.LDAP_USER_FILTER,timeout=settings.LDAP_TIMEOUT,config_version=None,email_attribute='mail')
    return SimpleNamespace(enabled=row.enabled,server_uri=row.server_uri,search_base=row.search_base,bind_dn=row.bind_dn,
        password=decrypt_password(row),
        start_tls=row.start_tls,ca_cert_file=row.ca_cert_file,user_filter=row.user_filter,timeout=row.timeout,config_version=row.updated_at,email_attribute=row.email_attribute)

class DirectorySerializer(serializers.ModelSerializer):
    password=serializers.CharField(write_only=True,required=False,allow_blank=True,trim_whitespace=False)
    password_configured=serializers.SerializerMethodField()
    class Meta:
        model=DirectoryConfiguration
        fields=['enabled','server_uri','search_base','bind_dn','password','password_configured','start_tls','ca_cert_file','user_filter','email_attribute','timeout','updated_at','last_sync_at','last_sync_status','sync_requested']
        read_only_fields=['updated_at','last_sync_at','last_sync_status','sync_requested']
    def get_password_configured(self,obj): return bool(obj.password_encrypted)
    def validate_email_attribute(self,value):
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9-]{0,79}',value): raise serializers.ValidationError('请输入有效的 AD 属性名称。')
        return value
    def validate(self,attrs):
        values={field:attrs.get(field,getattr(self.instance,field)) for field in ['enabled','server_uri','search_base','bind_dn','start_tls','timeout','user_filter']}
        if not 1<=values['timeout']<=30: raise serializers.ValidationError('连接超时必须在 1–30 秒之间。')
        if values['server_uri']:
            parsed=urlparse(values['server_uri'])
            if parsed.scheme not in ['ldap','ldaps'] or not parsed.hostname or parsed.username or parsed.path not in ['','/'] or parsed.query or parsed.fragment:
                raise serializers.ValidationError('请输入有效的 ldap:// 或 ldaps:// 服务器地址。')
        if values['enabled'] and not all([values['server_uri'],values['search_base'],values['bind_dn'],attrs.get('password') or self.instance.password_encrypted]):
            raise serializers.ValidationError('启用 AD 前请填写完整连接信息和查询账号密码。')
        if not values['user_filter'].startswith('(') or not values['user_filter'].endswith(')'): raise serializers.ValidationError('目录筛选器格式无效。')
        return attrs
    def update(self,instance,validated_data):
        password=validated_data.pop('password',None)
        if password: instance.password_encrypted=cipher().encrypt(password.encode()).decode()
        return super().update(instance,validated_data)

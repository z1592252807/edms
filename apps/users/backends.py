from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone
from apps.organizations.models import Department
from apps.audit.services import record
from .directory import DirectoryClient,DirectoryUnavailable
from ldap3.core.exceptions import LDAPException

UNSET=object()

@transaction.atomic
def sync_person(person,*,config_version=UNSET):
    from apps.system.models import DirectoryConfiguration
    current=DirectoryConfiguration.objects.select_for_update().filter(pk=1).first()
    if config_version is not UNSET and current and (not current.enabled or current.updated_at!=config_version):
        raise DirectoryUnavailable("Directory configuration changed during authentication")
    User=get_user_model()
    user=User.objects.select_for_update().filter(auth_source='ldap',external_id=person.external_id).first()
    username='ad.'+person.username
    if not person.username or len(username)>150: raise DirectoryUnavailable()
    if User.objects.exclude(pk=user.pk if user else None).filter(username__iexact=username).exists():
        raise DirectoryUnavailable('Identity collision')
    if not user:
        user=User(username=username,auth_source='ldap',external_id=person.external_id)
        user.set_unusable_password()
    user.username=username; user.first_name=person.name[:150]; user.email=person.email[:254]
    user.is_active=person.enabled; user.directory_synced_at=timezone.now()
    # Map existing departments by code/name; never infer elevated roles from AD groups.
    department=Department.objects.filter(code=person.department).first()
    if not department:
        matches=list(Department.objects.filter(name=person.department)[:2])
        department=matches[0] if len(matches)==1 else None
    user.department=department
    user.save(); return user

class LocalBackend(ModelBackend):
    def authenticate(self,request,username=None,password=None,**kwargs):
        if kwargs.get('auth_source','local')!='local': return None
        user=super().authenticate(request,username,password,**kwargs)
        return user if user and user.auth_source=='local' else None

class LDAPBackend(ModelBackend):
    def authenticate(self,request,username=None,password=None,**kwargs):
        if kwargs.get('auth_source','local')!='ldap': return None
        from apps.system.directory_config import directory_enabled
        if not directory_enabled() or not username or not password: return None
        # Explicit LDAP mode creates ad.* identities, including names also used locally.
        try:
            client=DirectoryClient();person=client.authenticate(username,password)
        except (DirectoryUnavailable,LDAPException,OSError):
            raise PermissionDenied('Directory service unavailable')
        if not person: return None
        try:user=sync_person(person,config_version=client.config.config_version)
        except DirectoryUnavailable:raise PermissionDenied("Directory configuration changed")
        if not self.user_can_authenticate(user): return None
        record(user,'directory.login_sync'); return user

    def get_user(self,user_id):
        user=super().get_user(user_id)
        if not user or user.auth_source!='ldap':return None
        from apps.system.models import DirectoryConfiguration
        from apps.system.directory_config import directory_enabled
        if not directory_enabled():return None
        row=DirectoryConfiguration.objects.filter(pk=1).first()
        if row and (not user.directory_synced_at or user.directory_synced_at<row.updated_at):return None
        return user

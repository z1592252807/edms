from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    preferred_signature = models.ForeignKey('signatures.SealAsset',null=True,blank=True,on_delete=models.SET_NULL,related_name='+')
    department = models.ForeignKey('organizations.Department', null=True, blank=True, on_delete=models.SET_NULL, related_name='members')
    auth_source = models.CharField(max_length=10, choices=[('local','本地'),('ldap','AD/LDAP')], default='local')
    external_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    directory_synced_at = models.DateTimeField(null=True, blank=True)

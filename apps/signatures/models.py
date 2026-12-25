import uuid
from django.conf import settings
from django.db import models

class SealAsset(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    object_key = models.CharField(max_length=500, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True)
    class Meta:
        ordering = ['-created_at']

class ApprovalSignature(models.Model):
    task = models.OneToOneField('workflows.ApprovalTask',on_delete=models.PROTECT,related_name='signature')
    seal = models.ForeignKey(SealAsset,on_delete=models.PROTECT)
    approved_on = models.DateField(null=True,blank=True)
    placement = models.JSONField(default=dict)
    file_sha256 = models.CharField(max_length=64)
    seal_sha256 = models.CharField(max_length=64)
    signed_at = models.DateTimeField(auto_now_add=True)

class SealedArtifact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version = models.ForeignKey('documents.DocumentVersion', on_delete=models.PROTECT, related_name='artifacts')
    approval = models.ForeignKey('workflows.Approval', on_delete=models.PROTECT)
    seal = models.ForeignKey(SealAsset, null=True, on_delete=models.PROTECT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    object_key = models.CharField(max_length=500, unique=True)
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-created_at']

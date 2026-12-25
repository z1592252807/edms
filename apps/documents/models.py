import uuid
from django.conf import settings
from django.db import models

class Project(models.Model):
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='created_projects')
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name='participating_projects')
    document_sequence = models.PositiveBigIntegerField(default=0)
    code = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    class Meta:
        ordering = ['code', 'id']
    def __str__(self): return f'{self.code} · {self.name}'

class Document(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', '草稿'
        REVIEW = 'in_review', '审批中'
        APPROVED = 'approved', '已批准'
        RELEASED = 'released', '已发布'
        ARCHIVED = 'archived', '已归档'
    class Visibility(models.TextChoices):
        PROJECT = 'project', '项目参与人员'
        APPROVAL = 'approval', '审批流程参与人员'
        PRIVATE = 'private', '指定人员'
        DEPARTMENT = 'department', '本部门'
        COMPANY = 'company', '全公司'
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    revision_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='working_revisions')
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name='documents')
    code = models.CharField(max_length=120, unique=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='owned_documents')
    department = models.ForeignKey('organizations.Department', null=True, blank=True, on_delete=models.PROTECT)
    catalog = models.ForeignKey('catalogs.Catalog', null=True, blank=True, on_delete=models.PROTECT)
    tags = models.ManyToManyField('tags.Tag', blank=True)
    visibility = models.CharField(max_length=20, choices=Visibility.choices, default=Visibility.PROJECT)
    recipients = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name='shared_documents')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ['-updated_at', 'id']
        indexes = [models.Index(fields=['status', 'department'])]
    def __str__(self): return f'{self.code} · {self.title}'

class DocumentVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name='versions')
    number = models.PositiveIntegerField()
    object_key = models.CharField(max_length=500, unique=True)
    filename = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    content_type = models.CharField(max_length=100)
    note = models.CharField(max_length=500, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    is_released = models.BooleanField(default=False)
    class Meta:
        ordering = ['-number']
        constraints = [models.UniqueConstraint(fields=['document', 'number'], name='unique_document_version')]

class DocumentGrant(models.Model):
    permissions = models.JSONField(null=True, blank=True, default=None)
    class Role(models.TextChoices):
        READER = 'reader', '阅读'
        EDITOR = 'editor', '编辑'
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='grants')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.READER)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['document', 'user'], name='unique_document_grant')]

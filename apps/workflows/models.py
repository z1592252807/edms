import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone

class Approval(models.Model):
    class State(models.TextChoices):
        PENDING = 'pending', '审批中'
        APPROVED = 'approved', '通过'
        REJECTED = 'rejected', '退回'
        CANCELLED = 'cancelled', '撤回'
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey('documents.Document', on_delete=models.PROTECT, related_name='approvals')
    version = models.ForeignKey('documents.DocumentVersion', on_delete=models.PROTECT)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    state = models.CharField(max_length=15, choices=State.choices, default=State.PENDING)
    signatures_required = models.BooleanField(default=True)
    backend = models.CharField(max_length=10, default='local')
    engine_instance_id = models.CharField(max_length=100, blank=True)
    sync_status = models.CharField(max_length=15, default='ready')
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ['-created_at']
        constraints = [models.UniqueConstraint(fields=['document'], condition=models.Q(state='pending'), name='one_pending_approval')]

class ApprovalTask(models.Model):
    role = models.CharField(max_length=15,default='approver',choices=[('checker','校核'),('auditor','审核'),('approver','批准')])
    approval = models.ForeignKey(Approval, on_delete=models.PROTECT, related_name='tasks')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='approval_tasks')
    order = models.PositiveIntegerField()
    decision = models.CharField(max_length=15, default='pending', choices=[('pending','待审批'),('approved','通过'),('rejected','退回')])
    comment = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ['order']
        constraints = [models.UniqueConstraint(fields=['approval','order'], name='unique_approval_step')]

class WorkflowCommand(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    approval=models.ForeignKey(Approval,on_delete=models.PROTECT,related_name='commands')
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    action=models.CharField(max_length=15)
    payload=models.JSONField(default=dict)
    status=models.CharField(max_length=10,default='queued')
    attempts=models.PositiveIntegerField(default=0)
    next_retry_at=models.DateTimeField(default=timezone.now)
    last_error=models.CharField(max_length=200,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering=['created_at']
        constraints=[models.UniqueConstraint(fields=['approval'],condition=~models.Q(status='done'),name='one_active_workflow_command')]

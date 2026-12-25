from django.db import models
from django.utils import timezone
class DirectoryConfiguration(models.Model):
    id=models.PositiveSmallIntegerField(primary_key=True,default=1,editable=False)
    enabled=models.BooleanField(default=False)
    server_uri=models.CharField(max_length=300,blank=True)
    search_base=models.CharField(max_length=500,blank=True)
    bind_dn=models.CharField(max_length=500,blank=True)
    password_encrypted=models.TextField(blank=True)
    start_tls=models.BooleanField(default=False)
    ca_cert_file=models.CharField(max_length=500,blank=True)
    user_filter=models.CharField(max_length=500,default='(&(objectCategory=person)(objectClass=user))')
    email_attribute=models.CharField(max_length=80,default="mail")
    timeout=models.PositiveSmallIntegerField(default=5)
    updated_at=models.DateTimeField(auto_now=True)
    sync_requested=models.BooleanField(default=False)
    last_sync_at=models.DateTimeField(null=True,blank=True)
    last_sync_status=models.CharField(max_length=10,default='idle')


class MailConfiguration(models.Model):
    id=models.PositiveSmallIntegerField(primary_key=True,default=1,editable=False)
    enabled=models.BooleanField(default=False)
    host=models.CharField(max_length=255,blank=True)
    port=models.PositiveIntegerField(default=587)
    security=models.CharField(max_length=10,default='starttls',choices=[('none','不加密'),('starttls','STARTTLS'),('ssl','SSL/TLS')])
    authentication=models.BooleanField(default=True)
    username=models.CharField(max_length=255,blank=True)
    password_encrypted=models.TextField(blank=True)
    from_email=models.EmailField(blank=True)
    from_name=models.CharField(max_length=100,default='EDMS 文档管理系统')
    base_url=models.URLField(blank=True)
    verified_at=models.DateTimeField(null=True,blank=True)
    updated_at=models.DateTimeField(auto_now=True)


class MailNotification(models.Model):
    approval=models.ForeignKey('workflows.Approval',null=True,blank=True,on_delete=models.PROTECT)
    recipient=models.ForeignKey('users.User',null=True,blank=True,on_delete=models.PROTECT)
    event_key=models.CharField(max_length=200,unique=True)
    kind=models.CharField(max_length=20)
    recipient_email=models.CharField(max_length=254,blank=True)
    subject=models.CharField(max_length=500)
    body=models.TextField()
    config_fingerprint=models.CharField(max_length=64,blank=True)
    status=models.CharField(max_length=15,default='queued',choices=[('queued','待发送'),('sending','发送中'),('sent','SMTP 已接受'),('failed','失败'),('skipped','已跳过'),('uncertain','结果待确认')])
    attempts=models.PositiveIntegerField(default=0)
    cycle_attempts=models.PositiveSmallIntegerField(default=0)
    next_retry_at=models.DateTimeField(default=timezone.now)
    last_error=models.CharField(max_length=250,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    sent_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        ordering=['-created_at','-id']
        indexes=[models.Index(fields=['status','next_retry_at'],name='mail_queue_idx')]

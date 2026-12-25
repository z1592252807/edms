"""Transactional workflow outbox and explicit SMTP delivery outcomes."""
import base64
import hashlib
import json
import smtplib
import socket
import ssl
from datetime import timedelta
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate
from email.utils import formataddr, make_msgid
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from .models import MailConfiguration, MailNotification


def cipher():
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(('edms.smtp:'+settings.SECRET_KEY).encode()).digest()))


def fingerprint(row):
    names=['host','port','security','authentication','username','password_encrypted','from_email','from_name','base_url']
    return hashlib.sha256(json.dumps({key:getattr(row,key) for key in names},sort_keys=True).encode()).hexdigest()


class MailConfigurationSerializer(serializers.ModelSerializer):
    password=serializers.CharField(write_only=True,required=False,allow_blank=True,trim_whitespace=False,max_length=2000)
    password_configured=serializers.SerializerMethodField()
    class Meta:
        model=MailConfiguration
        fields=['enabled','host','port','security','authentication','username','password','password_configured','from_email','from_name','base_url','verified_at','updated_at']
        read_only_fields=['verified_at','updated_at']
    def get_password_configured(self,obj): return bool(obj.password_encrypted)
    def validate_host(self,value):
        if value and (any(c.isspace() for c in value) or any(c in value for c in '/@\\')):
            raise serializers.ValidationError('填写 SMTP 主机名或 IP，不包含协议、路径或账号。')
        return value
    def validate_port(self,value):
        if not 1<=value<=65535: raise serializers.ValidationError('端口必须在 1–65535 之间。')
        return value
    def validate_base_url(self,value):
        if value:
            parsed=urlsplit(value)
            if parsed.scheme not in ['http','https'] or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ['','/']:
                raise serializers.ValidationError('请填写系统入口地址，不包含账号、路径、查询参数或 #。')
        return value.rstrip('/')
    def validate_from_name(self,value):
        if '\n' in value or '\r' in value: raise serializers.ValidationError('发件人名称不能包含换行。')
        return value
    def update(self,instance,validated_data):
        old=fingerprint(instance)
        password=validated_data.pop('password',None)
        if password: instance.password_encrypted=cipher().encrypt(password.encode()).decode()
        for key,value in validated_data.items(): setattr(instance,key,value)
        if fingerprint(instance)!=old: instance.verified_at=None
        if instance.enabled and not instance.verified_at:
            raise serializers.ValidationError('请先保存配置并成功发送测试邮件，再启用通知；修改连接信息时请先关闭通知。')
        instance.save()
        return instance


def require_complete(row):
    if not row.host or not row.from_email or not row.base_url:
        raise serializers.ValidationError('请先配置 SMTP 服务器、发件邮箱和系统访问地址。')
    if row.authentication and (not row.username or not row.password_encrypted):
        raise serializers.ValidationError('请配置 SMTP 登录账号和密码，或选择免认证中继。')


def notify_transition(approval):
    """Call within the business transaction, only after local/engine confirmation."""
    config=MailConfiguration.objects.filter(pk=1,enabled=True).first()
    if not config or approval.sync_status!='ready': return
    task=None
    if approval.state=='pending':
        task=approval.tasks.filter(decision='pending').order_by('order').first()
        if not task: return
        recipient=task.reviewer
        key=f'approval:{approval.pk}:task:{task.pk}:pending'
        kind='pending'
        event='待'+task.get_role_display()
        result=f'当前环节：{task.get_role_display()}，请登录系统处理。'
    elif approval.state in ['approved','rejected']:
        recipient=approval.submitted_by
        key=f'approval:{approval.pk}:{approval.state}'
        kind=approval.state
        event='审批已通过' if kind=='approved' else '退回修改'
        last=approval.tasks.exclude(decision='pending').order_by('-decided_at','-order').first()
        result='所有审批环节已通过。'
        if kind=='rejected' and last:
            result=f'退回环节：{last.get_role_display()}\n处理人：{last.reviewer.get_full_name() or last.reviewer.username}\n退回原因：{last.comment}'
    else: return
    doc=approval.document
    link=(config.base_url.rstrip('/')+'/#/approvals') if kind=='pending' else (config.base_url.rstrip('/')+f'/#/documents/{doc.pk}')
    # Strip CR/LF from user-authored title/code before using them in mail headers.
    subject=(' '.join(f'[EDMS] {event} · {doc.code} · {doc.title}'.splitlines()))[:500]
    body=f'''{event}
项目：{doc.project.code} · {doc.project.name}
文档：{doc.code} · {doc.title}
审批版本：A{approval.version.number}
流程发起人：{approval.submitted_by.get_full_name() or approval.submitted_by.username}
时间：{timezone.localtime():%Y-%m-%d %H:%M:%S}
{result}

进入系统：{link}
请使用自己的账号登录，访问和操作仍受系统权限控制。
本邮件不包含附件，请勿直接回复。'''
    MailNotification.objects.get_or_create(event_key=key,defaults=dict(approval=approval,recipient=recipient,kind=kind,subject=subject,body=body))


class DeliveryUncertain(Exception): pass
class PermanentFailure(Exception): pass


def smtp_send(config,row,address):
    """Only DATA transport loss is ambiguous; a positive DATA reply is final acceptance."""
    message=EmailMessage()
    message['From']=formataddr((config.from_name,config.from_email))
    message['To']=address
    message['Subject']=row.subject
    message['Date']=formatdate(localtime=True)
    message['Message-ID']=make_msgid(idstring=f'edms-{row.pk}-{row.attempts}')
    message.set_content(row.body,cte='quoted-printable')
    connection=None
    try:
        if config.security=='ssl':
            connection=smtplib.SMTP_SSL(config.host,config.port,timeout=20,context=ssl.create_default_context())
        else:
            connection=smtplib.SMTP(config.host,config.port,timeout=20)
        connection.ehlo_or_helo_if_needed()
        if config.security=='starttls':
            connection.starttls(context=ssl.create_default_context());connection.ehlo()
        if config.authentication:
            connection.login(config.username,cipher().decrypt(config.password_encrypted.encode()).decode())
        for operation in [lambda:connection.mail(config.from_email),lambda:connection.rcpt(address)]:
            code,_=operation()
            if code>=500: raise PermanentFailure()
            if code>=400: raise smtplib.SMTPResponseException(code,b'rejected')
        try:
            code,_=connection.data(message.as_bytes(policy=SMTP))
        except (smtplib.SMTPServerDisconnected,OSError,socket.timeout) as exc:
            raise DeliveryUncertain() from exc
        if code>=500: raise PermanentFailure()
        if code>=400: raise smtplib.SMTPResponseException(code,b'rejected')
    finally:
        if connection:
            try: connection.quit()
            except Exception: connection.close()


def process_one(notification_id=None):
    now=timezone.now()
    # A worker may have died after SMTP accepted DATA but before committing sent.
    MailNotification.objects.filter(status='sending',updated_at__lt=now-timedelta(minutes=5)).update(status='uncertain',last_error='发送进程中断，投递结果待管理员确认。',updated_at=now)
    with transaction.atomic():
        query=MailNotification.objects.select_for_update().filter(status='queued',next_retry_at__lte=now)
        if notification_id is not None: query=query.filter(pk=notification_id)
        row=query.order_by('created_at').first()
        if not row: return False
        config=MailConfiguration.objects.filter(pk=1).first()
        if not config or (row.kind!='test' and not config.enabled):
            row.status='skipped';row.last_error='邮件通知已关闭。';row.save();return True
        if row.kind=='pending':
            task_id=row.event_key.split(':')[3]
            if row.approval.state!='pending' or not row.approval.tasks.filter(pk=task_id,decision='pending').exists():
                row.status='skipped';row.last_error='该待办环节已处理或流程已结束。';row.save();return True
        address=row.recipient_email
        if row.kind!='test':
            if not row.recipient or not row.recipient.is_active:
                row.status='skipped';row.last_error='收件账号已停用。';row.save();return True
            address=row.recipient.email.strip()
        try: validate_email(address)
        except DjangoValidationError:
            row.recipient_email=address;row.status='skipped';row.last_error='收件账号未配置有效邮箱。';row.save();return True
        if row.kind=='test' and row.config_fingerprint!=fingerprint(config):
            row.status='skipped';row.last_error='配置已更改，请重新发送测试邮件。';row.save();return True
        row.recipient_email=address;row.status='sending';row.attempts+=1;row.cycle_attempts+=1;row.last_error='';row.save()
    try:
        smtp_send(config,row,address)
    except DeliveryUncertain:
        outcome='uncertain';error='SMTP 数据传输中断，可能已投递，请核实邮箱后决定是否补发。'
    except PermanentFailure:
        outcome='failed';error='SMTP 拒绝发件地址、收件地址或邮件内容，请核对配置。'
    except Exception as exc:
        permanent=isinstance(exc,(smtplib.SMTPAuthenticationError,ssl.SSLCertVerificationError)) or (isinstance(exc,smtplib.SMTPResponseException) and exc.smtp_code>=500)
        outcome='failed' if permanent or row.cycle_attempts>=4 else 'queued'
        error='SMTP 发送失败，请检查认证、证书、服务器连接和收件地址。'
    else:
        outcome='sent';error=''
    with transaction.atomic():
        row=MailNotification.objects.select_for_update().get(pk=row.pk)
        row.status=outcome;row.last_error=error
        if outcome=='queued': row.next_retry_at=timezone.now()+timedelta(minutes=[1,5,15][row.cycle_attempts-1])
        if outcome=='sent':
            row.sent_at=timezone.now()
            if row.kind=='test':
                current=MailConfiguration.objects.select_for_update().get(pk=1)
                if fingerprint(current)==row.config_fingerprint:
                    current.verified_at=timezone.now();current.save(update_fields=['verified_at'])
        row.save()
    return True

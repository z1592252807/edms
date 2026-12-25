from uuid import uuid4
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view,permission_classes
from rest_framework.response import Response
from apps.common.permissions import StaffOnly
from apps.audit.services import record
from .models import MailConfiguration,MailNotification
from .mail import MailConfigurationSerializer,require_complete,fingerprint


@api_view(['GET','PATCH'])
@permission_classes([StaffOnly])
def configuration(request):
    row,_=MailConfiguration.objects.get_or_create(pk=1)
    if request.method=='GET': return Response(MailConfigurationSerializer(row).data)
    with transaction.atomic():
        row=MailConfiguration.objects.select_for_update().get(pk=1)
        serializer=MailConfigurationSerializer(row,data=request.data,partial=True)
        serializer.is_valid(raise_exception=True);serializer.save()
        record(request.user,'mail.configuration_update',enabled=row.enabled)
    return Response(serializer.data)


class TestInput(serializers.Serializer):
    email=serializers.EmailField()


@api_view(['POST'])
@permission_classes([StaffOnly])
def test_mail(request):
    serializer=TestInput(data=request.data);serializer.is_valid(raise_exception=True)
    with transaction.atomic():
        row,_=MailConfiguration.objects.get_or_create(pk=1)
        row=MailConfiguration.objects.select_for_update().get(pk=1)
        require_complete(row)
        task=MailNotification.objects.create(event_key='test:'+uuid4().hex,kind='test',recipient_email=serializer.validated_data['email'],
            subject='[EDMS] SMTP 配置测试',body='这是一封 EDMS 邮件配置测试邮件。\n系统地址：'+row.base_url,
            config_fingerprint=fingerprint(row))
        record(request.user,'mail.test_requested',notification=task.pk)
    return Response({'id':task.pk,'detail':'测试任务已加入发送队列，请在发送记录中查看结果。'},status=202)


class NotificationSerializer(serializers.ModelSerializer):
    recipient_name=serializers.SerializerMethodField()
    document_code=serializers.CharField(source='approval.document.code',default='',read_only=True)
    class Meta:
        model=MailNotification
        fields=['id','approval','document_code','kind','recipient_name','recipient_email','subject','status','attempts','cycle_attempts','next_retry_at','last_error','created_at','updated_at','sent_at']
    def get_recipient_name(self,row):
        return (row.recipient.get_full_name() or row.recipient.username) if row.recipient else '测试收件人'


@api_view(['GET'])
@permission_classes([StaffOnly])
def notifications(request):
    try: page=max(1,int(request.query_params.get('page','1')))
    except ValueError: raise serializers.ValidationError('页码无效。')
    query=MailNotification.objects.select_related('recipient','approval__document')
    status=request.query_params.get('status')
    if status: query=query.filter(status=status)
    count=query.count()
    return Response({'count':count,'results':NotificationSerializer(query[(page-1)*25:page*25],many=True).data})


@api_view(['POST'])
@permission_classes([StaffOnly])
def retry(request,pk):
    from django.shortcuts import get_object_or_404
    with transaction.atomic():
        row=get_object_or_404(MailNotification.objects.select_for_update(),pk=pk)
        if row.status not in ['failed','skipped','uncertain']: raise serializers.ValidationError('仅失败、已跳过或结果待确认的任务可补发。')
        config=MailConfiguration.objects.filter(pk=1).first()
        if not config or (row.kind!='test' and not config.enabled): raise serializers.ValidationError('请先启用邮件通知。')
        require_complete(config)
        if row.kind=='test': row.config_fingerprint=fingerprint(config)
        row.status='queued';row.cycle_attempts=0;row.next_retry_at=timezone.now();row.last_error='';row.save()
        record(request.user,'mail.retry_requested',notification=row.pk,document=row.approval.document if row.approval else None)
    return Response({'detail':'已安排补发。'})

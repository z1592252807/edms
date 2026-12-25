from rest_framework.decorators import api_view,permission_classes
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from django.db import transaction
from apps.common.permissions import StaffOnly
from apps.audit.services import record
from .models import DirectoryConfiguration
from .directory_config import DirectorySerializer,effective_directory

@api_view(['GET','PATCH'])
@permission_classes([StaffOnly])
def directory_configuration(request):
    row,_=DirectoryConfiguration.objects.get_or_create(pk=1)
    if request.method=='GET': return Response(DirectorySerializer(row).data)
    with transaction.atomic():
        row=DirectoryConfiguration.objects.select_for_update().get(pk=1)
        serializer=DirectorySerializer(row,data=request.data,partial=True);serializer.is_valid(raise_exception=True);serializer.save()
        record(request.user,'directory.configuration_update',enabled=row.enabled)
    return Response(serializer.data)

@api_view(['POST'])
@permission_classes([StaffOnly])
def directory_test(request):
    from apps.users.directory import DirectoryClient,DirectoryUnavailable
    from ldap3 import BASE
    try:
        client=DirectoryClient();connection=client.service()
        try:
            connection.search(client.config.search_base,'(objectClass=*)',search_scope=BASE,attributes=['distinguishedName'])
            if connection.result.get('result')!=0: raise DirectoryUnavailable()
        finally: connection.unbind()
    except Exception: raise ValidationError('目录连接检查失败，请核对 DNS、证书信任、查询账号和搜索目录。')
    record(request.user,'directory.connection_test')
    return Response({'detail':'查询账号绑定和搜索目录检查通过。'})

@api_view(['POST'])
@permission_classes([StaffOnly])
def directory_ca(request):
    from pathlib import Path
    from uuid import uuid4
    from cryptography import x509
    from django.conf import settings
    upload=request.FILES.get('file')
    if not upload or upload.size>1024*1024: raise ValidationError('请选择小于 1 MB 的 PEM CA 证书。')
    content=upload.read()
    try:
        if b'PRIVATE KEY' in content: raise ValueError()
        certificates=x509.load_pem_x509_certificates(content)
        if not certificates: raise ValueError()
    except ValueError: raise ValidationError('文件必须包含有效 PEM 证书，不能包含私钥。')
    directory=Path(settings.BASE_DIR)/'runtime-certs';directory.mkdir(parents=True,exist_ok=True)
    path=directory/('ad-'+uuid4().hex+'.pem');path.write_bytes(content)
    try:
        with transaction.atomic():
            row,_=DirectoryConfiguration.objects.get_or_create(pk=1)
            row.ca_cert_file=str(path);row.save(update_fields=['ca_cert_file','updated_at'])
            record(request.user,'directory.ca_uploaded',certificates=len(certificates))
    except Exception:
        path.unlink(missing_ok=True);raise
    return Response({'ca_cert_file':str(path)},status=201)

@api_view(['POST'])
@permission_classes([StaffOnly])
def directory_sync(request):
    row,_=DirectoryConfiguration.objects.get_or_create(pk=1)
    if not row.enabled:raise ValidationError('请先启用并测试 AD 配置。')
    row.sync_requested=True;row.save(update_fields=['sync_requested'])
    record(request.user,'directory.sync_requested')
    return Response({'detail':'已安排后台目录同步，稍后刷新查看结果。'},status=202)

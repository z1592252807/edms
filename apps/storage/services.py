import hashlib
from pathlib import PurePosixPath
from uuid import uuid4
from django.conf import settings
from django.core.files.storage import default_storage
from rest_framework.exceptions import ValidationError, APIException

class StorageUnavailable(APIException):
    status_code = 503
    default_detail = '文件存储暂不可用，请稍后重试。'

ALLOWED = {'.pdf': 'application/pdf', '.txt': 'text/plain', '.doc': 'application/msword',
 '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
 '.xls': 'application/vnd.ms-excel', '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
 '.ppt': 'application/vnd.ms-powerpoint', '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
 '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.dwg': 'application/octet-stream', '.zip': 'application/zip'}

UNSIGNABLE_CONTENT_TYPES = ('application/octet-stream', 'application/zip')

def supports_page_signatures(version):
    return version.content_type not in UNSIGNABLE_CONTENT_TYPES

def validate_upload(upload):
    if not upload or not upload.size: raise ValidationError({'file': '请选择非空文件。'})
    if upload.size > settings.EDMS_MAX_UPLOAD_BYTES: raise ValidationError({'file': '文件超过上传大小限制。'})
    name = PurePosixPath(upload.name.replace('\\','/')).name[:255]
    suffix = PurePosixPath(name).suffix.lower()
    if suffix not in ALLOWED: raise ValidationError({'file': '不支持此文件类型。'})
    if suffix == '.pdf':
        if not upload.read(5).startswith(b'%PDF-'): raise ValidationError({'file': '文件不是有效的 PDF。'})
        upload.seek(0)
    digest = hashlib.sha256()
    for chunk in upload.chunks(): digest.update(chunk)
    upload.seek(0)
    return name, suffix, ALLOWED[suffix], digest.hexdigest()

def store(content, prefix, suffix):
    key = f'{prefix}/{uuid4().hex}{suffix}'
    try: return default_storage.save(key, content)
    except Exception as exc: raise StorageUnavailable() from exc

def open_object(key):
    try: return default_storage.open(key,'rb')
    except Exception as exc: raise StorageUnavailable() from exc

def cleanup(key):
    # Best-effort rollback cleanup; failures are observable for later reconciliation.
    import logging
    try: default_storage.delete(key)
    except Exception: logging.getLogger(__name__).error('Object rollback cleanup failed: %s', key)

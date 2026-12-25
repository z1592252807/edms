from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError
from rest_framework.views import exception_handler
from rest_framework.response import Response

def handle_exception(exc, context):
    if isinstance(exc,DjangoValidationError):
        return Response({'detail': '输入格式无效。'},status=400)
    if isinstance(exc,(ProtectedError,IntegrityError)):
        return Response({'detail': '记录仍被使用或与现有数据冲突。'},status=409)
    return exception_handler(exc,context)

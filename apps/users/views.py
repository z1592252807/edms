import hashlib
import json
from django.contrib.auth import authenticate,login,logout,get_user_model,update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET,require_POST
from rest_framework import viewsets,serializers
from rest_framework.decorators import api_view,action
from rest_framework.response import Response
from apps.common.permissions import StaffOnly
from apps.audit.services import record
from .serializers import UserSerializer,DirectorySerializer

@require_GET
def csrf(request):
    from apps.system.directory_config import directory_enabled
    return JsonResponse({'csrfToken':get_token(request),'auth_methods':['local','ldap'] if directory_enabled() else ['local']})

@csrf_protect
@require_POST
def sign_in(request):
    try:
        data=json.loads(request.body)
        username=data.get('username',''); password=data.get('password','')
        if not isinstance(username,str) or not isinstance(password,str) or len(username)>150 or len(password)>1024:
            raise ValueError()
    except (ValueError,AttributeError): return JsonResponse({'detail':'登录信息无效。'},status=400)
    key='edms-login:'+hashlib.sha256((request.META.get('REMOTE_ADDR','')+'|'+username.lower()).encode()).hexdigest()
    try:
        cache.add(key,0,300)
        attempts=cache.incr(key)
        if attempts>10: return JsonResponse({'detail':'尝试次数过多，请五分钟后重试。'},status=429)
    except Exception: return JsonResponse({'detail':'认证服务暂不可用。'},status=503)
    source=data.get('auth_source','local')
    if source not in ['local','ldap']: return JsonResponse({'detail':'登录方式无效。'},status=400)
    user=authenticate(request,username=username,password=password,auth_source=source)
    if not user: return JsonResponse({'detail':'用户名或密码错误。'},status=401)
    cache.delete(key)
    login(request,user)
    record(user,'auth.login')
    return JsonResponse({'id':user.pk,'username':user.username,'is_staff':user.is_staff})

@api_view(['POST'])
def sign_out(request):
    record(request.user,'auth.logout'); logout(request)
    return Response({'detail':'已退出登录。'})

@api_view(['GET'])
def me(request):
    return Response(UserSerializer(request.user,context={'request':request}).data)

@api_view(['GET'])
def directory(request):
    users=get_user_model().objects.filter(is_active=True).order_by('username')
    return Response(DirectorySerializer(users,many=True).data)

@api_view(['POST'])
def change_password(request):
    if request.user.auth_source=='ldap': raise serializers.ValidationError('请通过企业 AD 修改密码。')
    old=request.data.get('old_password',''); new=request.data.get('new_password','')
    if not isinstance(old,str) or not isinstance(new,str) or not request.user.check_password(old):
        raise serializers.ValidationError('原密码不正确。')
    try: validate_password(new,request.user)
    except DjangoValidationError as exc: raise serializers.ValidationError({'new_password':exc.messages})
    request.user.set_password(new); request.user.save(update_fields=['password'])
    update_session_auth_hash(request,request.user)
    record(request.user,'auth.password_change')
    return Response({'detail':'密码已更新。'})

class UserViewSet(viewsets.ModelViewSet):
    queryset=get_user_model().objects.select_related('department').order_by('username')
    serializer_class=UserSerializer
    permission_classes=[StaffOnly]
    http_method_names=['get','post','patch','head','options']
    def perform_create(self, serializer):
        user=serializer.save(); record(self.request.user,'user.create',user_id=user.pk)
    def perform_update(self, serializer):
        user=serializer.save(); record(self.request.user,'user.update',user_id=user.pk)
    @action(detail=True,methods=['post'])
    def reset_password(self,request,pk=None):
        user=self.get_object()
        if user.auth_source=='ldap': raise serializers.ValidationError('AD 密码只能在目录中重置。')
        if user.is_superuser and not request.user.is_superuser: raise serializers.ValidationError('不能重置超级管理员密码。')
        password=request.data.get('password')
        if not isinstance(password,str): raise serializers.ValidationError('请输入新密码。')
        try: validate_password(password,user)
        except DjangoValidationError as exc: raise serializers.ValidationError({'password':exc.messages})
        user.set_password(password); user.save(update_fields=['password'])
        record(request.user,'user.password_reset',user_id=user.pk)
        return Response({'detail':'密码已重置。'})

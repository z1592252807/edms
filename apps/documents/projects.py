from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from rest_framework import serializers, viewsets
from rest_framework.permissions import BasePermission, IsAuthenticated, SAFE_METHODS
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.audit.services import record
from .models import Project

def can_manage_project(user, project):
    return user.is_staff or project.created_by_id == user.pk

class ProjectPermissions(BasePermission):
    def has_object_permission(self,request,view,obj):
        return request.method in SAFE_METHODS or can_manage_project(request.user,obj)

class ProjectSerializer(serializers.ModelSerializer):
    participants=serializers.PrimaryKeyRelatedField(many=True,required=False,queryset=get_user_model().objects.filter(is_active=True))
    created_by_name=serializers.CharField(source='created_by.username',read_only=True,default=None)
    can_manage=serializers.SerializerMethodField()
    can_delete=serializers.SerializerMethodField()
    class Meta:
        model=Project
        fields=['id','code','name','description','created_by','created_by_name','participants','can_manage','can_delete']
        read_only_fields=['created_by']
    def get_can_manage(self,obj):return can_manage_project(self.context['request'].user,obj)
    def get_can_delete(self,obj):return self.get_can_manage(obj) and not obj.documents.exists()

class ProjectViewSet(viewsets.ModelViewSet):
    serializer_class=ProjectSerializer
    permission_classes=[IsAuthenticated,ProjectPermissions]
    http_method_names=['get','post','patch','delete','head','options']
    def get_queryset(self):
        qs=Project.objects.select_related('created_by').prefetch_related('participants')
        q=self.request.query_params.get('q','').strip()[:100]
        return qs.filter(Q(code__icontains=q)|Q(name__icontains=q)) if q else qs
    @action(detail=True,methods=['get'])
    def next_code(self,request,pk=None):
        from .numbering import next_number
        _,code=next_number(self.get_object())
        return Response({'code':code,'detail':'预览编号，保存时自动分配最终流水号。'})
    @transaction.atomic
    def perform_create(self,serializer):
        obj=serializer.save(created_by=self.request.user)
        record(self.request.user,'project.create',project_id=obj.pk,code=obj.code,participants=list(obj.participants.values_list('pk',flat=True)))
    @transaction.atomic
    def perform_update(self,serializer):
        obj=Project.objects.select_for_update().get(pk=serializer.instance.pk)
        if obj.documents.exists() and serializer.validated_data.get('code',obj.code)!=obj.code:
            raise serializers.ValidationError({'code':'项目已有文档，不能修改项目编号。'})
        serializer.instance=obj
        obj=serializer.save()
        record(self.request.user,'project.update',project_id=obj.pk,participants=list(obj.participants.values_list('pk',flat=True)))
    @transaction.atomic
    def perform_destroy(self,instance):
        instance=Project.objects.select_for_update().get(pk=instance.pk)
        uid=instance.pk;instance.delete();record(self.request.user,'project.delete',project_id=uid)

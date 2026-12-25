from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from rest_framework import serializers,viewsets
from rest_framework.permissions import BasePermission,IsAuthenticated,SAFE_METHODS
from apps.audit.services import record
from .models import Tag

def can_manage_tag(user,obj):return user.is_staff or obj.created_by_id==user.pk

class TagPermissions(BasePermission):
    def has_object_permission(self,request,view,obj):
        return request.method in SAFE_METHODS or can_manage_tag(request.user,obj)

class TagSerializer(serializers.ModelSerializer):
    created_by_name=serializers.CharField(source='created_by.username',read_only=True,default=None)
    can_manage=serializers.SerializerMethodField()
    can_delete=serializers.SerializerMethodField()
    class Meta:
        model=Tag
        fields=['id','name','created_by','created_by_name','can_manage','can_delete']
        read_only_fields=['created_by']
    def get_can_manage(self,obj):return can_manage_tag(self.context['request'].user,obj)
    def get_can_delete(self,obj):return self.get_can_manage(obj) and not obj.document_set.exists()

class TagViewSet(viewsets.ModelViewSet):
    serializer_class=TagSerializer
    permission_classes=[IsAuthenticated,TagPermissions]
    pagination_class=None
    http_method_names=['get','post','patch','delete','head','options']
    def get_queryset(self):
        qs=Tag.objects.select_related('created_by')
        q=self.request.query_params.get('q','').strip()[:100]
        return qs.filter(name__icontains=q) if q else qs
    @transaction.atomic
    def perform_create(self,serializer):
        obj=serializer.save(created_by=self.request.user);record(self.request.user,'tags.create',object_id=obj.pk,name=obj.name)
    @transaction.atomic
    def perform_update(self,serializer):
        obj=serializer.save();record(self.request.user,'tags.update',object_id=obj.pk,name=obj.name)
    @transaction.atomic
    def perform_destroy(self,instance):
        if instance.document_set.exists():raise ProtectedError('标签仍被文档使用。',[instance])
        uid=instance.pk;name=instance.name;instance.delete();record(self.request.user,'tags.delete',object_id=uid,name=name)

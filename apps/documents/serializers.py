from rest_framework import serializers
from rest_framework.validators import UniqueValidator
from django.contrib.auth import get_user_model
from .models import Document,DocumentVersion,DocumentGrant
from .access import can_edit,can_manage,can_upgrade,can_manage_grants,can_view,can_download,can_delete,visible_versions

class VersionSerializer(serializers.ModelSerializer):
    uploaded_by_name=serializers.CharField(source='uploaded_by.username',read_only=True)
    class Meta:
        model=DocumentVersion
        fields=['id','number','filename','size','sha256','content_type','note','uploaded_by_name','created_at','is_released']
        read_only_fields=fields

class GrantSerializer(serializers.ModelSerializer):
    username=serializers.CharField(source='user.username',read_only=True)
    class Meta:
        model=DocumentGrant
        fields=['id','user','username','role']

class DocumentSerializer(serializers.ModelSerializer):
    code=serializers.CharField(required=False,allow_blank=True,max_length=120,validators=[UniqueValidator(queryset=Document.objects.all(),message='文档编号已存在，请使用其他编号。')])
    recipients=serializers.PrimaryKeyRelatedField(many=True,required=False,queryset=get_user_model().objects.filter(is_active=True))
    owner_name=serializers.CharField(source='owner.username',read_only=True)
    department_name=serializers.CharField(source='department.name',read_only=True,default=None)
    catalog_name=serializers.CharField(source='catalog.name',read_only=True,default=None)
    project_name=serializers.CharField(source='project.name',read_only=True)
    project_code=serializers.CharField(source='project.code',read_only=True)
    tag_names=serializers.SerializerMethodField()
    latest_version=serializers.SerializerMethodField()
    can_edit=serializers.SerializerMethodField()
    can_manage=serializers.SerializerMethodField()
    can_upgrade=serializers.SerializerMethodField()
    can_manage_grants=serializers.SerializerMethodField()
    can_view=serializers.SerializerMethodField()
    can_download=serializers.SerializerMethodField()
    can_delete=serializers.SerializerMethodField()
    class Meta:
        model=Document
        fields=['id','project','project_name','project_code','code','title','description','owner','owner_name','department','department_name','catalog','catalog_name',
                'tags','tag_names','visibility','recipients','status','created_at','updated_at','latest_version','can_edit','can_manage','can_upgrade','can_manage_grants','can_view','can_download','can_delete']
        read_only_fields=['id','owner','status','created_at','updated_at']
    def get_tag_names(self,obj): return [tag.name for tag in obj.tags.all()]
    def get_latest_version(self,obj):
        version=visible_versions(self.context['request'].user,obj).first()
        return VersionSerializer(version).data if version else None
    def get_can_edit(self,obj): return can_edit(self.context['request'].user,obj)
    def get_can_manage(self,obj): return can_manage(self.context['request'].user,obj)
    def get_can_upgrade(self,obj): return can_upgrade(self.context['request'].user,obj)
    def get_can_manage_grants(self,obj): return can_manage_grants(self.context['request'].user,obj)
    def get_can_view(self,obj):return can_view(self.context['request'].user,obj)
    def get_can_download(self,obj):return can_download(self.context['request'].user,obj)
    def get_can_delete(self,obj):return can_delete(self.context['request'].user,obj)
    def validate(self,attrs):
        user=self.context['request'].user
        if self.instance and not can_manage_grants(user,self.instance):
            changed_scope='visibility' in attrs and attrs['visibility']!=self.instance.visibility
            changed_people='recipients' in attrs and {u.pk for u in attrs['recipients']}!=set(self.instance.recipients.values_list('pk',flat=True))
            changed_department=self.instance.visibility=='department' and 'department' in attrs and getattr(attrs['department'],'pk',None)!=self.instance.department_id
            if changed_scope or changed_people or changed_department:
                from rest_framework.exceptions import PermissionDenied
                raise PermissionDenied('修改授权范围需要管理授权权限。')
        if self.instance and 'code' in attrs and not attrs['code']:
            raise serializers.ValidationError({'code':'文档编号不能为空。'})
        if self.instance and 'project' in attrs and attrs['project'].pk!=self.instance.project_id:
            raise serializers.ValidationError({'project':'已分配编号的文档不能更换项目，请在目标项目新建文档。'})
        department=attrs.get('department',getattr(self.instance,'department',None))
        if not user.is_staff and 'department' in attrs and department and department.pk!=user.department_id:
            raise serializers.ValidationError({'department':'只能选择自己的部门。'})
        visibility=attrs.get('visibility',getattr(self.instance,'visibility','project'))
        if visibility=='department' and not department:
            raise serializers.ValidationError({'department':'部门共享必须指定部门。'})
        return attrs

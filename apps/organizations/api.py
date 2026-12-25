from django.core.exceptions import ValidationError
from rest_framework import serializers,viewsets
from apps.common.permissions import AdminOrReadOnly
from apps.audit.services import record
from .models import Department

class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model=Department
        fields=['id','name','code','parent']
    def validate(self,attrs):
        obj=Department(pk=self.instance.pk if self.instance else None, name=attrs.get('name',getattr(self.instance,'name','')),
            code=attrs.get('code',getattr(self.instance,'code','')),parent=attrs.get('parent',getattr(self.instance,'parent',None)))
        try: obj.clean()
        except ValidationError as exc: raise serializers.ValidationError(exc.message_dict)
        return attrs

class DepartmentViewSet(viewsets.ModelViewSet):
    queryset=Department.objects.select_related('parent').all()
    serializer_class=DepartmentSerializer
    permission_classes=[AdminOrReadOnly]
    pagination_class=None
    def perform_create(self,serializer):
        obj=serializer.save(); record(self.request.user,'department.create',department_id=obj.pk)
    def perform_update(self,serializer):
        obj=serializer.save(); record(self.request.user,'department.update',department_id=obj.pk)
    def perform_destroy(self,instance):
        uid=instance.pk; instance.delete(); record(self.request.user,'department.delete',department_id=uid)

from rest_framework import serializers,viewsets
from apps.common.permissions import AdminOrReadOnly
from apps.audit.services import record
from .models import Catalog

class CatalogSerializer(serializers.ModelSerializer):
    class Meta:
        model=Catalog
        fields=['id','name','description']

class CatalogViewSet(viewsets.ModelViewSet):
    queryset=Catalog.objects.all()
    serializer_class=CatalogSerializer
    permission_classes=[AdminOrReadOnly]
    pagination_class=None
    def perform_create(self,serializer):
        obj=serializer.save(); record(self.request.user,'catalogs.create',object_id=obj.pk)
    def perform_update(self,serializer):
        obj=serializer.save(); record(self.request.user,'catalogs.update',object_id=obj.pk)
    def perform_destroy(self,instance):
        uid=instance.pk; instance.delete(); record(self.request.user,'catalogs.delete',object_id=uid)

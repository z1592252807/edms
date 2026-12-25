from rest_framework import viewsets
from rest_framework.decorators import action
from django.http import FileResponse
from apps.storage.services import open_object
from rest_framework.response import Response
from apps.audit.services import record
from .models import SealAsset
from .serializers import SealSerializer
from .services import upload_seal
class SealViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class=SealSerializer
    def get_queryset(self): return SealAsset.objects.filter(owner=self.request.user,active=True)
    @action(detail=True,methods=['get'])
    def image(self,request,pk=None):
        response=FileResponse(open_object(self.get_object().object_key),content_type='image/png');response['Cache-Control']='private, no-store';response['X-Content-Type-Options']='nosniff';return response
    @action(detail=False,methods=['get','post'],url_path='default')
    def default_signature(self,request):
        from rest_framework import serializers
        from django.contrib.auth import get_user_model
        if request.method=='POST':
            uid=serializers.UUIDField().run_validation(request.data.get('seal'))
            seal=self.get_queryset().filter(pk=uid).first()
            if not seal: raise serializers.ValidationError('请选择本人的有效签名图片。')
            get_user_model().objects.filter(pk=request.user.pk).update(preferred_signature=seal)
            return Response({'seal':str(seal.pk)})
        seal=self.get_queryset().filter(pk=request.user.preferred_signature_id).first()
        if not seal:
            from .models import ApprovalSignature
            signature=ApprovalSignature.objects.filter(task__reviewer=request.user,seal__active=True,seal__owner=request.user).select_related('seal').order_by('-signed_at').first()
            seal=signature.seal if signature else self.get_queryset().first()
        return Response({'seal':str(seal.pk) if seal else None})
    def create(self,request):
        asset=upload_seal(request.user,str(request.data.get('name','')),request.FILES.get('file'))
        return Response(self.get_serializer(asset).data,status=201)
    def destroy(self,request,pk=None):
        asset=self.get_object(); asset.active=False; asset.save(update_fields=['active'])
        record(request.user,'seal.deactivate',seal=str(asset.pk)); return Response(status=204)

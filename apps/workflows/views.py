from rest_framework import viewsets,serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from django.db.models import Q
from django.db import transaction
from apps.documents.access import require_manager,require_view
from .models import WorkflowCommand
from apps.documents.access import visible_documents
from .models import Approval
from .serializers import ApprovalSerializer
from .services import decide,cancel

class ApprovalViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class=ApprovalSerializer
    def get_queryset(self):
        qs=Approval.objects.filter(document__in=visible_documents(self.request.user)).select_related('document','version').prefetch_related('tasks__reviewer')
        if self.request.query_params.get('mine')=='1': qs=qs.filter(Q(tasks__reviewer=self.request.user,state='pending')|Q(tasks__reviewer=self.request.user,state='approved',signatures_required=True,document__status='approved',tasks__signature__isnull=True)).distinct()
        if self.request.query_params.get('document'): qs=qs.filter(document_id=serializers.UUIDField().run_validation(self.request.query_params['document']))
        return qs
    @action(detail=True,methods=['get'])
    def preview(self,request,pk=None):
        from apps.documents.preview import preview_metadata
        obj=self.get_object();require_view(request.user,obj.document)
        return Response(preview_metadata(obj.version,review=True))
    @action(detail=True,methods=['get'],url_path=r'preview/pages/(?P<number>[0-9]+)')
    def preview_page(self,request,pk=None,number=None):
        from apps.documents.preview import page_response
        obj=self.get_object();require_view(request.user,obj.document)
        return page_response(obj.version,int(number),review=True)
    @action(detail=True,methods=['get'],url_path=r'signatures/(?P<task_id>[0-9]+)/image')
    def signature_image(self,request,pk=None,task_id=None):
        from django.shortcuts import get_object_or_404
        from django.http import FileResponse
        from apps.signatures.models import ApprovalSignature
        from apps.storage.services import open_object
        obj=self.get_object();require_view(request.user,obj.document)
        signature=get_object_or_404(ApprovalSignature,task__approval=obj,task_id=task_id)
        response=FileResponse(open_object(signature.seal.object_key),content_type='image/png');response['Cache-Control']='private, no-store';response['X-Content-Type-Options']='nosniff';return response
    @action(detail=True,methods=['post'])
    @transaction.atomic
    def decide(self,request,pk=None):
        approval=self.get_object()
        if request.data.get('decision')=='approved' and approval.signatures_required:
            from apps.signatures.models import ApprovalSignature
            task=approval.tasks.filter(decision='pending').first()
            if task and task.reviewer_id==request.user.pk and not ApprovalSignature.objects.filter(task=task).exists():
                raise serializers.ValidationError('请先插入本人电子签，再通过审批。')
        obj=decide(self.get_object(),request.user,request.data.get('decision'),request.data.get('comment',''))
        return Response(self.get_serializer(obj).data)
    @action(detail=True,methods=['post'])
    def sign(self,request,pk=None):
        from apps.signatures.approval_signing import sign_approval
        seal=serializers.UUIDField().run_validation(request.data.get('seal'))
        sign_approval(self.get_object(),request.user,seal,request.data.get('confirmed'),request.data.get('placement'))
        return Response(self.get_serializer(self.get_object()).data)
    @action(detail=True,methods=['post'])
    def cancel(self,request,pk=None):
        return Response(self.get_serializer(cancel(self.get_object(),request.user)).data)

    @action(detail=True,methods=['post'])
    def retry(self,request,pk=None):
        obj=self.get_object();require_manager(request.user,obj.document)
        WorkflowCommand.objects.filter(approval=obj,status='failed').update(next_retry_at=timezone.now())
        return Response({'detail':'已安排流程同步重试。'},status=202)

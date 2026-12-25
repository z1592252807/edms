from io import BytesIO
from pathlib import PurePosixPath
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import viewsets,serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.audit.services import record
from apps.storage.services import open_object,supports_page_signatures
from apps.workflows.services import submit
from apps.workflows.serializers import ApprovalSerializer
from apps.signatures.services import create_artifact
from apps.signatures.serializers import ArtifactSerializer
from .models import Document,DocumentGrant
from .serializers import DocumentSerializer,VersionSerializer,GrantSerializer
from .access import visible_documents,visible_versions,require_editor,require_manager,require_view,require_download
from .services import upload_version,transition

class DocumentViewSet(viewsets.ModelViewSet):
    serializer_class=DocumentSerializer
    http_method_names=['get','post','patch','delete','head','options']
    def get_queryset(self):
        qs=visible_documents(self.request.user)
        scope=serializers.ChoiceField(choices=['','done','authored','published']).run_validation(self.request.query_params.get('scope',''))
        from .personal import personal_documents
        qs=personal_documents(qs,self.request.user,scope)
        q=self.request.query_params.get('q','').strip()[:100]
        if q: qs=qs.filter(Q(title__icontains=q)|Q(code__icontains=q)|Q(description__icontains=q)|Q(tags__name__icontains=q)|Q(project__name__icontains=q)|Q(project__code__icontains=q)).distinct()
        for key in ['status','catalog','department','project']:
            value=self.request.query_params.get(key)
            if value:
                if key!='status': value=serializers.IntegerField(min_value=1).run_validation(value)
                qs=qs.filter(**{key:value})
        if self.request.query_params.get('mine')=='1': qs=qs.filter(owner=self.request.user)
        return qs
    @transaction.atomic
    def perform_create(self,serializer):
        from .numbering import allocate_code
        from .models import Project
        Project.objects.select_for_update().get(pk=serializer.validated_data['project'].pk)
        code=serializer.validated_data.get('code') or allocate_code(serializer.validated_data['project'].pk)
        document=serializer.save(owner=self.request.user,code=code)
        record(self.request.user,'document.create',document,title=document.title,code=document.code)
    def update(self,request,*args,**kwargs):
        # Reject unauthorized writes before field validation or disclosure of metadata rules.
        require_editor(request.user,self.get_object())
        return super().update(request,*args,**kwargs)
    @transaction.atomic
    def perform_update(self,serializer):
        doc=Document.objects.select_for_update().get(pk=serializer.instance.pk)
        require_editor(self.request.user,doc)
        if doc.status!='draft': raise serializers.ValidationError('仅草稿可编辑，请先撤回审批或建立修订。')
        old_code=doc.code
        serializer.instance=doc; document=serializer.save()
        record(self.request.user,'document.update',document,previous_code=old_code,code=document.code)
    def destroy(self,request,*args,**kwargs):
        doc=transition(self.get_object(),request.user,'archive')
        return Response(self.get_serializer(doc).data)
    @action(detail=True,methods=['get','post'])
    def versions(self,request,pk=None):
        doc=self.get_object()
        if request.method=='GET': return Response(VersionSerializer(visible_versions(request.user,doc),many=True).data)
        version=upload_version(doc,request.user,request.FILES.get('file'),str(request.data.get('note','')))
        return Response(VersionSerializer(version).data,status=201)
    def preview_version(self,version_id):
        doc=self.get_object();require_view(self.request.user,doc);uid=serializers.UUIDField().run_validation(version_id)
        return get_object_or_404(visible_versions(self.request.user,doc),pk=uid)
    @action(detail=True,methods=['get'],url_path=r'versions/(?P<version_id>[^/.]+)/preview')
    def version_preview(self,request,pk=None,version_id=None):
        from .preview import preview_metadata
        return Response(preview_metadata(self.preview_version(version_id)))
    @action(detail=True,methods=['get'],url_path=r'versions/(?P<version_id>[^/.]+)/preview/pages/(?P<number>[0-9]+)')
    def version_preview_page(self,request,pk=None,version_id=None,number=None):
        from .preview import page_response
        return page_response(self.preview_version(version_id),int(number))
    @action(detail=True,methods=['get'],url_path=r'versions/(?P<version_id>[^/.]+)/download')
    def download(self,request,pk=None,version_id=None):
        doc=self.get_object(); require_download(request.user,doc); uid=serializers.UUIDField().run_validation(version_id)
        version=get_object_or_404(visible_versions(request.user,doc),pk=uid)
        approval=doc.approvals.filter(version=version,state='approved').first()
        signable=supports_page_signatures(version)
        signed_pdf=signable and approval and approval.tasks.filter(signature__isnull=False).exists()
        if signed_pdf:
            from apps.signatures.services import approved_pdf
            stream=BytesIO(approved_pdf(approval,watermark=False))
        else:
            stream=open_object(version.object_key)
        try: record(request.user,'document.download',doc,version=str(version.pk))
        except Exception: stream.close(); raise
        response=FileResponse(stream,as_attachment=True,filename=PurePosixPath(version.filename).with_suffix('.pdf').name if signed_pdf else version.filename,content_type='application/pdf' if signed_pdf else 'application/octet-stream')
        if not signable: response['X-EDMS-Signature-Unavailable']='1'
        response['X-Content-Type-Options']='nosniff'; response['Cache-Control']='private, no-store'
        return response
    @action(detail=True,methods=['get','post','delete'])
    def grants(self,request,pk=None):
        from django.contrib.auth import get_user_model
        from .authorization import effective_grants,PERMISSIONS,normalize_permissions
        from .access import require_grant_manager
        doc=self.get_object()
        if request.method=='GET':return Response(effective_grants(doc))
        with transaction.atomic():
            doc=Document.objects.select_for_update().get(pk=doc.pk)
            require_grant_manager(request.user,doc)
            uid=serializers.IntegerField(min_value=1).run_validation(request.data.get('user'))
            user=get_object_or_404(get_user_model(),pk=uid)
            if not user.is_active or user.pk==doc.owner_id or user.is_staff:raise serializers.ValidationError('负责人和管理员权限固定，请选择有效的其他成员。')
            if request.method=='DELETE':
                doc.grants.filter(user=user).delete();record(request.user,'document.revoke',doc,user_id=user.pk,restored_scope=True)
            else:
                if 'permissions' in request.data:
                    perms=serializers.ListField(child=serializers.ChoiceField(choices=PERMISSIONS)).run_validation(request.data['permissions'])
                    perms=normalize_permissions(perms)
                    role='editor' if 'upgrade' in perms else 'reader'
                else:
                    role=serializers.ChoiceField(choices=['reader','editor']).run_validation(request.data.get('role','reader'))
                    perms=None
                DocumentGrant.objects.update_or_create(document=doc,user=user,defaults={'role':role,'permissions':perms})
                record(request.user,'document.grant',doc,user_id=user.pk,role=role,permissions=perms)
        return Response(effective_grants(doc))
    @action(detail=True,methods=['post'])
    def submit(self,request,pk=None):
        approval=submit(self.get_object(),request.user,{key:request.data.get(key) for key in ['checker','auditor','approver']})
        return Response(ApprovalSerializer(approval,context={'request':request}).data,status=201)
    @action(detail=True,methods=['post'])
    def release(self,request,pk=None):
        return Response(self.get_serializer(transition(self.get_object(),request.user,'release')).data)
    @action(detail=True,methods=['post'])
    def revise(self,request,pk=None):
        return Response(self.get_serializer(transition(self.get_object(),request.user,'revise')).data)
    @action(detail=True,methods=['post'])
    def archive(self,request,pk=None):
        return Response(self.get_serializer(transition(self.get_object(),request.user,'archive')).data)
    @action(detail=True,methods=['get','post'])
    def artifacts(self,request,pk=None):
        doc=self.get_object()
        if request.method=='POST':
            seal=request.data.get('seal')
            if seal: seal=serializers.UUIDField().run_validation(seal)
            return Response(ArtifactSerializer(create_artifact(doc,request.user,seal)).data,status=201)
        artifacts=doc.versions.filter(pk__in=visible_versions(request.user,doc).values('pk'))
        from apps.signatures.models import SealedArtifact
        return Response(ArtifactSerializer(SealedArtifact.objects.filter(version__in=artifacts),many=True).data)
    @action(detail=True,methods=['get'],url_path=r'artifacts/(?P<artifact_id>[^/.]+)/download')
    def artifact_download(self,request,pk=None,artifact_id=None):
        doc=self.get_object(); require_download(request.user,doc); uid=serializers.UUIDField().run_validation(artifact_id)
        from apps.signatures.models import SealedArtifact
        artifact=get_object_or_404(SealedArtifact,pk=uid,version__in=visible_versions(request.user,doc))
        stream=open_object(artifact.object_key)
        try: record(request.user,'document.approved_download',doc,artifact=str(artifact.pk))
        except Exception: stream.close(); raise
        response=FileResponse(stream,as_attachment=True,filename=doc.code+'-approved.pdf',content_type='application/pdf')
        response['Cache-Control']='private, no-store'; return response

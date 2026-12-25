import hashlib
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError,PermissionDenied
from apps.documents.models import Document
from apps.workflows.models import Approval
from apps.storage.services import open_object,supports_page_signatures
from apps.audit.services import record
from .models import ApprovalSignature,SealAsset

def validate_placement(version,placement):
    if not supports_page_signatures(version): raise ValidationError('此文件格式无法插入电子签。')
    if placement is None: return {}  # Existing API clients retain an appended signature page.
    import math
    from pypdf import PdfReader
    from io import BytesIO
    from apps.documents.preview import review_pdf
    if not isinstance(placement,dict): raise ValidationError('签名位置无效。')
    try:
        number=placement['page']
        if isinstance(number,bool) or not isinstance(number,int): raise ValueError()
        values={key:float(placement[key]) for key in ['x','y','width','height']}
        if not all(math.isfinite(v) for v in values.values()): raise ValueError()
        x,y,w,h=[values[k] for k in ['x','y','width','height']]
        if not (0<=x<=1 and 0<=y<=1 and .02<=w<=.5 and .01<=h<=.3 and x+w<=1.000001 and y+h<=1.000001): raise ValueError()
        reader=PdfReader(BytesIO(review_pdf(version)))
        if not 1<=number<=len(reader.pages): raise ValueError()
    except ValidationError: raise
    except Exception as exc: raise ValidationError('签名页码或位置无效，签名必须位于页面内。') from exc
    return {'page':number,**values}

def generate_if_complete(approval,actor):
    if approval.state=='approved' and signatures_complete(approval) and approval.version.content_type=='application/pdf':
        from .services import create_artifact
        try: create_artifact(approval.document,actor)
        except Exception:
            import logging
            logging.getLogger(__name__).exception('Approved PDF generation failed; document manager may retry.')

def signatures_complete(approval):
    return not approval.tasks.filter(signature__isnull=True).exists()

@transaction.atomic
def sign_approval(approval,actor,seal_id,confirmed,placement=None):
    doc=Document.objects.select_for_update().get(pk=approval.document_id)
    current=Approval.objects.select_for_update().get(pk=approval.pk)
    if confirmed is not True: raise ValidationError('请确认本人签署当前审批版本。')
    if current.state not in ['pending','approved'] or current.sync_status!='ready' or doc.status not in ['in_review','approved'] or doc.versions.first().pk!=current.version_id:
        raise ValidationError('仅当前审批中的步骤或已批准未发布的版本可以签署。')
    task=current.tasks.filter(reviewer=actor).first()
    if current.state=='pending' and task!=current.tasks.filter(decision='pending').first(): raise PermissionDenied('仅当前审批步骤可以插入签名。')
    if not task: raise PermissionDenied('仅本人可以签署分配给自己的审批步骤。')
    existing=ApprovalSignature.objects.select_for_update().filter(task=task).first()
    if existing and (current.state!='pending' or task.decision!='pending'):
        raise ValidationError('通过审批后禁止修改电子签。')
    seal=SealAsset.objects.filter(pk=seal_id,owner=actor,active=True).first()
    if not seal: raise ValidationError('请选择本人的有效签名图片。')
    placement=validate_placement(current.version,placement)
    with open_object(current.version.object_key) as stream:
        if hashlib.sha256(stream.read()).hexdigest()!=current.version.sha256:
            raise ValidationError('原文件哈希校验失败，不能签署。')
    with open_object(seal.object_key) as stream: seal_hash=hashlib.sha256(stream.read()).hexdigest()
    previous=None
    if existing:
        previous={'seal':str(existing.seal_id),'placement':existing.placement,'file_sha256':existing.file_sha256,'seal_sha256':existing.seal_sha256,'signed_at':existing.signed_at.isoformat()}
        signature=existing;signature.seal=seal;signature.placement=placement;signature.file_sha256=current.version.sha256;signature.seal_sha256=seal_hash;signature.signed_at=timezone.now();signature.approved_on=timezone.localdate(signature.signed_at);signature.save(update_fields=['seal','placement','file_sha256','seal_sha256','signed_at','approved_on'])
    else:
        signature=ApprovalSignature.objects.create(task=task,seal=seal,placement=placement,file_sha256=current.version.sha256,seal_sha256=seal_hash,approved_on=timezone.localdate(task.decided_at) if task.decision=='approved' and task.decided_at else timezone.localdate())
    from django.contrib.auth import get_user_model
    get_user_model().objects.filter(pk=actor.pk).update(preferred_signature=seal)
    record(actor,'approval.signature_modify' if existing else 'approval.sign',doc,previous=previous,approval=str(current.pk),role=task.role,signature=signature.pk,file_sha256=signature.file_sha256,seal_sha256=seal_hash,placement=placement)
    if current.state=='approved' and signatures_complete(current) and current.version.content_type=='application/pdf':
        from .services import create_artifact
        create_artifact(doc,actor)
    return signature

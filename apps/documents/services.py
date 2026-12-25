from django.db import transaction
from rest_framework.exceptions import ValidationError
from apps.audit.services import record
from apps.storage.services import validate_upload, store, cleanup
from .models import Document, DocumentVersion
from .access import require_upgrade, require_manager, require_delete

def upload_version(document, actor, upload, note=''):
    name, suffix, content_type, digest = validate_upload(upload)
    if len(note)>500: raise ValidationError({'note': '版本说明最多 500 字。'})
    key = None
    try:
        with transaction.atomic():
            doc = Document.objects.select_for_update().get(pk=document.pk)
            require_upgrade(actor, doc)
            if doc.status != 'draft': raise ValidationError('仅草稿可上传文件；请先撤回审批或建立修订。')
            last = doc.versions.order_by('-number').first()
            key = store(upload, f'documents/{doc.pk}', suffix)
            version = DocumentVersion.objects.create(document=doc, number=(last.number+1 if last else 1),
                object_key=key, filename=name, size=upload.size, sha256=digest,
                content_type=content_type, note=note, uploaded_by=actor)
            doc.save(update_fields=['updated_at'])
            record(actor, 'document.upload', doc, version=str(version.pk), number=version.number, sha256=digest)
            return version
    except Exception:
        if key: cleanup(key)
        raise

@transaction.atomic
def transition(document, actor, action):
    doc = Document.objects.select_for_update().get(pk=document.pk)
    if action=='revise':require_upgrade(actor,doc)
    elif action=='archive':require_delete(actor,doc)
    else:require_manager(actor,doc)
    if action == 'release':
        latest = doc.versions.first()
        if doc.status!='approved' or not latest or not doc.approvals.filter(state='approved', version=latest).exists():
            raise ValidationError('只有当前版本审批通过后才能发布。')
        approval=doc.approvals.filter(state='approved',version=latest).first()
        from apps.signatures.approval_signing import signatures_complete
        if approval.signatures_required and not signatures_complete(approval): raise ValidationError('请等待校核、审核、批准参与人完成本人电子签名后发布。')
        latest.is_released=True; latest.save(update_fields=['is_released'])
        doc.status='released'
        doc.revision_by=None
    elif action == 'revise':
        if doc.status not in ['approved','released']: raise ValidationError('仅已批准或已发布文档可建立修订。')
        doc.status='draft'
        doc.revision_by=actor
    elif action == 'archive':
        if doc.status in ['in_review','archived']: raise ValidationError('审批中或已归档的文档不能执行此操作。')
        doc.status='archived'
    else: raise ValidationError('未知操作。')
    doc.save(update_fields=['status','revision_by','updated_at'])
    record(actor, 'document.'+action, doc)
    return doc

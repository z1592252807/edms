from django.contrib.auth import get_user_model
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError, PermissionDenied
from apps.documents.models import Document
from apps.documents.access import require_upgrade, require_manager
from apps.audit.services import record
from apps.storage.services import supports_page_signatures
from .models import Approval, ApprovalTask, WorkflowCommand
from apps.system.mail import notify_transition

@transaction.atomic
def submit(document, actor, reviewers):
    doc = Document.objects.select_for_update().get(pk=document.pk)
    require_upgrade(actor, doc)
    if doc.status!='draft': raise ValidationError('仅草稿可提交审批。')
    version=doc.versions.first()
    if not version: raise ValidationError('请先上传文档文件。')
    named=isinstance(reviewers,dict)
    if named:
        if not reviewers.get('approver'): raise ValidationError({'approver':'请选择批准人。'})
        steps=[(role,reviewers.get(role)) for role in ['checker','auditor','approver'] if reviewers.get(role) is not None and reviewers.get(role)!='']
        reviewers=[uid for role,uid in steps]
    else:
        steps=[('approver' if i==len(reviewers)-1 else ('checker' if i==0 else 'auditor'),uid) for i,uid in enumerate(reviewers)] if isinstance(reviewers,list) else []
    if not isinstance(reviewers,list) or not 1<=len(reviewers)<=10: raise ValidationError('请选择 1–10 名审批人。')
    try: ids=[int(value) for value in reviewers]
    except (TypeError,ValueError): raise ValidationError('审批人编号无效。')
    if len(set(ids))!=len(ids) or actor.pk in ids or doc.owner_id in ids:
        raise ValidationError('审批人不能重复，负责人和提交人不能审批自己的文档。')
    valid=set(get_user_model().objects.filter(pk__in=ids,is_active=True).values_list('id',flat=True))
    if valid!=set(ids): raise ValidationError('存在无效或已停用审批人。')
    if supports_page_signatures(version) and version.content_type!='application/pdf':
        from apps.documents.preview import prepare_review_pdf
        prepare_review_pdf(version)
    approval=Approval.objects.create(document=doc,version=version,submitted_by=actor,backend=settings.WORKFLOW_BACKEND,signatures_required=supports_page_signatures(version),
        sync_status='queued' if settings.WORKFLOW_BACKEND=='flowable' else 'ready')
    ApprovalTask.objects.bulk_create([ApprovalTask(approval=approval,reviewer_id=uid,order=i+1,role=steps[i][0]) for i,uid in enumerate(ids)])
    if approval.backend=='flowable':
        WorkflowCommand.objects.create(approval=approval,actor=actor,action='start',payload={
            'business_key':str(approval.pk),'definition_key':settings.FLOWABLE_DEFINITION_KEY,
            'reviewers':[str(uid) for uid in ids],'expected_state':'pending'})
    doc.status='in_review'; doc.save(update_fields=['status','updated_at'])
    notify_transition(approval)
    record(actor,'approval.submit',doc,approval=str(approval.pk),version=str(version.pk),reviewers=ids)
    return approval

@transaction.atomic
def decide(approval, actor, decision, comment):
    # Always lock document before approval, matching submit/cancel and avoiding lock inversion.
    doc=Document.objects.select_for_update().get(pk=approval.document_id)
    current=Approval.objects.select_for_update().get(pk=approval.pk)
    if current.sync_status!='ready': raise ValidationError('流程正在同步或等待重试，不能重复提交决定。')
    if current.state!='pending' or doc.status!='in_review': raise ValidationError('审批已结束。')
    task=current.tasks.filter(decision='pending').order_by('order').first()
    if not task or task.reviewer_id!=actor.pk: raise PermissionDenied('当前审批步骤未分配给你。')
    if decision not in ['approved','rejected']: raise ValidationError('审批结果无效。')
    if not isinstance(comment,str) or len(comment)>2000: raise ValidationError('审批意见最多 2000 字。')
    if decision=='rejected' and not comment.strip(): raise ValidationError('退回时请填写原因。')
    if current.backend=='flowable':
        remaining=current.tasks.filter(decision='pending').count()
        expected='rejected' if decision=='rejected' else ('approved' if remaining==1 else 'pending')
        WorkflowCommand.objects.create(approval=current,actor=actor,action='decide',payload={
            'process_id':current.engine_instance_id,'actor_id':str(actor.pk),'decision':decision,'comment':comment.strip(),
            'local_task_id':task.pk,'expected_state':expected})
        current.sync_status='queued';current.save(update_fields=['sync_status'])
        record(actor,'flowable.decision_queued',doc,approval=str(current.pk),decision=decision)
        return current
    if decision=='approved':
        from apps.signatures.models import ApprovalSignature
        ApprovalSignature.objects.filter(task=task).update(approved_on=timezone.localdate())
    task.decision=decision; task.comment=comment.strip(); task.decided_at=timezone.now(); task.save()
    if decision=='rejected':
        current.state='rejected'; doc.status='draft'
    elif not current.tasks.filter(decision='pending').exists():
        current.state='approved'; doc.status='approved'
    if current.state!='pending': current.completed_at=timezone.now()
    current.save(); doc.save(update_fields=['status','updated_at'])
    if current.state=='approved':
        from apps.signatures.approval_signing import generate_if_complete
        transaction.on_commit(lambda:generate_if_complete(current,actor))
    notify_transition(current)
    record(actor,'approval.'+decision,doc,approval=str(current.pk),step=task.order,comment=task.comment)
    return current

def can_withdraw(approval, actor):
    from apps.documents.access import can_manage
    return (
        approval.state=='pending'
        and approval.sync_status=='ready'
        and (approval.submitted_by_id==actor.pk or can_manage(actor,approval.document))
        and not approval.tasks.exclude(decision='pending').exists()
        and not approval.tasks.filter(signature__isnull=False).exists()
    )

@transaction.atomic
def cancel(approval, actor):
    doc=Document.objects.select_for_update().get(pk=approval.document_id)
    current=Approval.objects.select_for_update().get(pk=approval.pk)
    if current.state!='pending': raise ValidationError('仅进行中的审批可撤回。')
    if current.sync_status!='ready': raise ValidationError('流程同步完成后才能撤回。')
    if not can_withdraw(current,actor):
        raise PermissionDenied('仅提交人或文档管理人员可在首个审批环节尚未签名或处理时撤回。')
    if current.backend=='flowable':
        WorkflowCommand.objects.create(approval=current,actor=actor,action='cancel',payload={
            'process_id':current.engine_instance_id,'reason':'Cancelled by EDMS owner/administrator','expected_state':'cancelled'})
        current.sync_status='queued';current.save(update_fields=['sync_status'])
        record(actor,'flowable.cancel_queued',doc,approval=str(current.pk));return current
    current.state='cancelled'; current.completed_at=timezone.now(); current.save()
    doc.status='draft'; doc.save(update_fields=['status','updated_at'])
    record(actor,'approval.cancel',doc,approval=str(current.pk))
    return current

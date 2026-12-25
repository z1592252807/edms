from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from apps.documents.models import Document
from apps.audit.services import record
from .models import Approval,WorkflowCommand
from apps.system.mail import notify_transition
from .client import FlowableClient,FlowableUnavailable

@transaction.atomic
def dispatch(command_id):
    command_info=WorkflowCommand.objects.get(pk=command_id)
    doc=Document.objects.select_for_update().get(pk=command_info.approval.document_id)
    approval=Approval.objects.select_for_update().get(pk=command_info.approval_id)
    command=WorkflowCommand.objects.select_for_update().get(pk=command_id)
    if command.status=='done': return True
    command.attempts+=1
    try:
        result=FlowableClient().execute(command)
        expected=command.payload.get('expected_state')
        if expected and result['state']!=expected: raise FlowableUnavailable()
        if approval.engine_instance_id and result['process_id']!=approval.engine_instance_id: raise FlowableUnavailable()
        if command.action=='decide':
            task=approval.tasks.get(pk=command.payload['local_task_id'])
            if task.decision!='pending': raise FlowableUnavailable()
            task.decision=command.payload['decision']; task.comment=command.payload['comment'];task.decided_at=timezone.now();task.save()
            if task.decision=='approved':
                from apps.signatures.models import ApprovalSignature
                ApprovalSignature.objects.filter(task=task).update(approved_on=timezone.localdate(task.decided_at))
            record(command.actor,'approval.'+task.decision,doc,approval=str(approval.pk),step=task.order,comment=task.comment)
        approval.engine_instance_id=result['process_id']; approval.sync_status='ready'
        if result['state']!='pending':
            approval.state=result['state'];approval.completed_at=timezone.now()
            doc.status='approved' if result['state']=='approved' else 'draft'
            doc.save(update_fields=['status','updated_at'])
        approval.save()
        if approval.state=='approved':
            from apps.signatures.approval_signing import generate_if_complete
            transaction.on_commit(lambda:generate_if_complete(approval,command.actor))
        notify_transition(approval)
        command.status='done';command.last_error=''
        record(command.actor,'flowable.command_confirmed',doc,approval=str(approval.pk),command=str(command.pk),operation=command.action)
        command.save();return True
    except FlowableUnavailable:
        command.status='failed';command.last_error='流程引擎尚未确认，请检查内网服务和配置。'
        command.next_retry_at=timezone.now()+timedelta(seconds=min(300,5*2**min(command.attempts,6)))
        command.save();approval.sync_status='failed';approval.save(update_fields=['sync_status']);return False

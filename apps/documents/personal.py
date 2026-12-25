from django.db.models import Q,Subquery
from apps.workflows.models import ApprovalTask
from apps.audit.models import AuditEvent

def personal_documents(qs,user,scope):
    if scope=='done':
        ids=ApprovalTask.objects.filter(reviewer=user,decision__in=['approved','rejected']).values('approval__document_id')
        return qs.filter(pk__in=Subquery(ids))
    if scope=='authored':return qs.filter(Q(owner=user)|Q(versions__uploaded_by=user)).distinct()
    if scope=='published':
        ids=AuditEvent.objects.filter(actor=user,action='document.release',document__isnull=False).values('document_id')
        return qs.filter(pk__in=Subquery(ids))
    return qs

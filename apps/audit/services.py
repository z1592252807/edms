from .models import AuditEvent

def record(actor, action, document=None, **detail):
    return AuditEvent.objects.create(actor=actor, action=action, document=document, detail=detail)

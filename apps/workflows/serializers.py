from rest_framework import serializers
from .models import Approval,ApprovalTask
from apps.documents.access import can_manage,can_view
from apps.storage.services import supports_page_signatures

class TaskSerializer(serializers.ModelSerializer):
    signature_seal=serializers.UUIDField(source='signature.seal_id',read_only=True,default=None)
    signature_date=serializers.SerializerMethodField()
    signature_placement=serializers.JSONField(source='signature.placement',read_only=True,default=dict)
    signed_at=serializers.DateTimeField(source='signature.signed_at',read_only=True,default=None)
    reviewer_name=serializers.CharField(source='reviewer.username',read_only=True)
    def get_signature_date(self,obj):
        from django.utils import timezone
        if not hasattr(obj,'signature'): return None
        fallback=obj.decided_at if obj.decision=='approved' and obj.decided_at else obj.signature.signed_at
        return (obj.signature.approved_on or timezone.localdate(fallback)).isoformat()
    class Meta:
        model=ApprovalTask
        fields=['id','reviewer','reviewer_name','role','signed_at','signature_seal','signature_placement','signature_date','order','decision','comment','decided_at']

class ApprovalSerializer(serializers.ModelSerializer):
    tasks=TaskSerializer(many=True,read_only=True)
    document_title=serializers.CharField(source='document.title',read_only=True)
    document_code=serializers.CharField(source='document.code',read_only=True)
    version_number=serializers.IntegerField(source='version.number',read_only=True)
    can_decide=serializers.SerializerMethodField()
    can_cancel=serializers.SerializerMethodField()
    can_sign=serializers.SerializerMethodField()
    can_modify_signature=serializers.SerializerMethodField()
    signatures_complete=serializers.SerializerMethodField()
    can_retry=serializers.SerializerMethodField()
    can_view=serializers.SerializerMethodField()
    supports_signatures=serializers.SerializerMethodField()
    def get_supports_signatures(self,obj):
        return supports_page_signatures(obj.version)
    class Meta:
        model=Approval
        fields=['id','document','document_title','document_code','version','version_number','state','submitted_by','created_at','completed_at','tasks','can_decide','can_sign','can_modify_signature','signatures_complete','signatures_required','can_cancel','backend','sync_status','engine_instance_id','can_retry','can_view','supports_signatures']
    def get_can_view(self,obj):return can_view(self.context['request'].user,obj.document)
    def get_signatures_complete(self,obj):
        from apps.signatures.approval_signing import signatures_complete
        return signatures_complete(obj)
    def get_can_sign(self,obj):
        return supports_page_signatures(obj.version) and obj.state in ['pending','approved'] and obj.sync_status=='ready' and obj.document.status in ['in_review','approved'] and obj.document.versions.first().pk==obj.version_id and obj.tasks.filter(reviewer=self.context['request'].user,signature__isnull=True).exists() and (obj.state=='approved' or (obj.tasks.filter(decision='pending').first() and obj.tasks.filter(decision='pending').first().reviewer_id==self.context['request'].user.pk))
    def get_can_modify_signature(self,obj):
        return supports_page_signatures(obj.version) and self.get_can_decide(obj) and obj.document.status=='in_review' and obj.tasks.filter(reviewer=self.context['request'].user,signature__isnull=False,decision='pending').exists()
    def get_can_decide(self,obj):
        if obj.state!='pending' or obj.sync_status!='ready': return False
        task=obj.tasks.filter(decision='pending').first()
        return bool(task and task.reviewer_id==self.context['request'].user.pk)
    def get_can_cancel(self,obj):
        from .services import can_withdraw
        return can_withdraw(obj,self.context['request'].user)

    def get_can_retry(self,obj):
        return obj.backend=='flowable' and obj.sync_status=='failed' and can_manage(self.context['request'].user,obj.document)

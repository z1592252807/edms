from rest_framework import serializers,viewsets
from .models import AuditEvent
class AuditSerializer(serializers.ModelSerializer):
    actor_name=serializers.CharField(source='actor.username',read_only=True,default=None)
    class Meta:
        model=AuditEvent
        fields=['id','actor_name','action','document','detail','created_at']
class AuditViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class=AuditSerializer
    def get_queryset(self):
        qs=AuditEvent.objects.select_related('actor')
        if not self.request.user.is_staff:
            qs=qs.filter(actor=self.request.user)
        if self.request.query_params.get('document'): qs=qs.filter(document_id=serializers.UUIDField().run_validation(self.request.query_params['document']))
        return qs

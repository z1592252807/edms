from django.db.models import Count
from rest_framework.decorators import api_view
from rest_framework.response import Response
from apps.documents.access import visible_documents
from apps.workflows.models import Approval
@api_view(['GET'])
def dashboard(request):
    docs=visible_documents(request.user)
    counts={item['status']:item['count'] for item in docs.values('status').annotate(count=Count('id',distinct=True)).order_by()}
    actionable=0
    for approval in Approval.objects.filter(state='pending',sync_status='ready',tasks__reviewer=request.user).distinct():
        task=approval.tasks.filter(decision='pending').first()
        if task and task.reviewer_id==request.user.pk: actionable+=1
    actionable+=Approval.objects.filter(state='approved',signatures_required=True,sync_status='ready',document__status='approved',tasks__reviewer=request.user,tasks__signature__isnull=True).distinct().count()
    from apps.documents.personal import personal_documents
    return Response({'documents':docs.count(),'states':counts,'pending_tasks':actionable,
        'my_done':personal_documents(docs,request.user,'done').count(),'my_documents':personal_documents(docs,request.user,'authored').count(),'my_published':personal_documents(docs,request.user,'published').count()})

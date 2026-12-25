from django.db.models import Q,Subquery
from rest_framework.exceptions import PermissionDenied
from .models import Document,DocumentGrant
from .authorization import permissions_for

def visible_documents(user):
    qs=Document.objects.select_related('owner','department','catalog','project').prefetch_related('tags')
    if user.is_staff:return qs
    overrides=DocumentGrant.objects.filter(user=user)
    permitted=overrides.exclude(permissions=[]).values('document_id')
    sharing=Q(status='released',visibility='company')
    sharing|=Q(status='released',visibility='project')&(Q(project__participants=user)|Q(project__created_by=user))
    sharing|=Q(status='released',visibility='private',recipients=user)
    if user.department_id:sharing|=Q(status='released',visibility='department',department_id=user.department_id)
    shared=Document.objects.filter(sharing).exclude(pk__in=Subquery(overrides.values('document_id'))).values('pk')
    revising=Document.objects.filter(revision_by=user).exclude(pk__in=Subquery(overrides.values('document_id'))).values('pk')
    return qs.filter(Q(owner=user)|Q(approvals__tasks__reviewer=user)|Q(pk__in=Subquery(permitted))|Q(pk__in=Subquery(shared))|Q(pk__in=Subquery(revising))).distinct()

def can_edit(user,document):return can_manage(user,document)

def can_view(user,document):return 'view' in permissions_for(user,document) or document.approvals.filter(tasks__reviewer=user).exists()

def can_download(user,document):return 'download' in permissions_for(user,document)

def can_delete(user,document):return 'delete' in permissions_for(user,document)
def can_upgrade(user,document):return 'upgrade' in permissions_for(user,document)
def can_manage_grants(user,document):return 'manage' in permissions_for(user,document)
def can_manage(user,document):return 'manage' in permissions_for(user,document)

def require_view(user,document):
    if not can_view(user,document):raise PermissionDenied('没有查看权限。')
def require_download(user,document):
    if not can_download(user,document):raise PermissionDenied('没有下载权限。')
def require_delete(user,document):
    if not can_delete(user,document):raise PermissionDenied('没有删除权限。')

def require_editor(user,document):
    if not can_edit(user,document):raise PermissionDenied('没有编辑权限。')
def require_upgrade(user,document):
    if not can_upgrade(user,document):raise PermissionDenied('没有升版权限。')
def require_grant_manager(user,document):
    if not can_manage_grants(user,document):raise PermissionDenied('没有管理授权权限。')
def require_manager(user,document):
    if not can_manage(user,document):raise PermissionDenied('需要管理权限。')

def visible_versions(user,document):
    qs=document.versions.all()
    if can_manage(user,document) or document.revision_by_id==user.pk or can_edit(user,document) or document.grants.filter(user=user).exclude(permissions=[]).exists() or document.approvals.filter(tasks__reviewer=user).exists():return qs
    return qs.filter(is_released=True)

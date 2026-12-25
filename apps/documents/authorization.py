from django.contrib.auth import get_user_model
from django.db.models import Q
from .models import DocumentGrant

PERMISSIONS=['manage','view','download','upgrade','delete']
DEFAULT_PERMISSIONS=['view','download','upgrade']

def normalize_permissions(values):
    values=set(values)
    if 'manage_grants' in values:values.add('manage')
    if 'view_download' in values:values.update(['view','download'])
    if 'manage' in values:return list(PERMISSIONS)
    return [p for p in PERMISSIONS if p in values]

def grant_permissions(grant):
    if grant.permissions is not None:return normalize_permissions(grant.permissions)
    return list(DEFAULT_PERMISSIONS) if grant.role=='editor' else ['view','download']

def scope_users(doc):
    qs=get_user_model().objects.filter(is_active=True)
    if doc.visibility=='company':return qs
    if doc.visibility=='project':return qs.filter(Q(participating_projects=doc.project)|Q(pk=doc.project.created_by_id)).distinct()
    if doc.visibility=='private':return qs.filter(shared_documents=doc)
    if doc.visibility=='approval':return qs.filter(approval_tasks__approval__document=doc).distinct()
    if doc.visibility=='department' and doc.department_id:return qs.filter(department_id=doc.department_id)
    return qs.none()

def permissions_for(user,doc):
    if user.is_staff or doc.owner_id==user.pk:return list(PERMISSIONS)
    override=doc.grants.filter(user=user).first()
    if override is not None:return grant_permissions(override)
    if doc.revision_by_id==user.pk:return list(DEFAULT_PERMISSIONS)
    if doc.status=='released' and scope_users(doc).filter(pk=user.pk).exists():return list(DEFAULT_PERMISSIONS)
    return []

def effective_grants(doc):
    scoped=set(scope_users(doc).values_list('pk',flat=True))
    overrides={g.user_id:g for g in doc.grants.select_related('user')}
    reviewers=set(doc.approvals.values_list('tasks__reviewer_id',flat=True));reviewers.discard(None)
    ids=scoped|set(overrides)|reviewers|{doc.owner_id}
    if doc.revision_by_id:ids.add(doc.revision_by_id)
    result=[]
    scope_label={'project':'项目参与人员','company':'全公司人员','approval':'审批流程参与人员','private':'指定人员','department':'本部门'}[doc.visibility]
    for user in get_user_model().objects.filter(pk__in=ids).order_by('username'):
        locked=user.is_staff or user.pk==doc.owner_id
        grant=overrides.get(user.pk)
        if locked:perms=list(PERMISSIONS);source='管理员' if user.is_staff else '文档负责人'
        elif grant is not None:perms=grant_permissions(grant);source='个人覆盖授权'
        elif user.pk==doc.revision_by_id:perms=list(DEFAULT_PERMISSIONS);source='本次升版人员'
        elif user.pk in scoped:perms=list(DEFAULT_PERMISSIONS);source=scope_label
        else:perms=[];source='审批流程参与人员'
        if user.pk in reviewers and 'view' not in perms:perms=[*perms,'view']
        result.append({'id':grant.pk if grant else None,'user':user.pk,'username':user.username,'name':user.get_full_name() or user.username,'role':grant.role if grant else 'reader','permissions':perms,'source':source,'overridden':grant is not None,'locked':locked,'workflow_access':user.pk in reviewers,'pending_release':not locked and grant is None and user.pk in scoped and user.pk not in reviewers and user.pk!=doc.revision_by_id and doc.status!='released'})
    return result

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient
from apps.workflows.models import Approval,ApprovalTask
from .models import Document,DocumentVersion,Project

class ProjectMembershipTests(TestCase):
 def setUp(self):
  U=get_user_model();self.owner=U.objects.create_user('creator');self.member=U.objects.create_user('member');self.other=U.objects.create_user('other');self.admin=U.objects.create_user('admin',is_staff=True)
  self.client=APIClient();self.client.force_authenticate(self.owner)
  self.project=Project.objects.create(code='P',name='公开项目名',created_by=self.owner);self.project.participants.add(self.member)
 def test_everyone_can_list_create_but_only_creator_or_admin_can_manage(self):
  url=f'/api/v1/projects/{self.project.pk}/'
  self.client.force_authenticate(self.other)
  self.assertEqual(self.client.get('/api/v1/projects/').data['count'],1)
  self.assertFalse(self.client.get(url).data['can_manage'])
  self.assertEqual(self.client.patch(url,{'name':'unauthorized'},format='json').status_code,403)
  self.assertEqual(self.client.delete(url).status_code,403)
  response=self.client.post('/api/v1/projects/',{'code':'OWN','name':'自己的项目','created_by':self.owner.pk,'participants':[self.member.pk]},format='json')
  self.assertEqual(response.status_code,201,response.data);self.assertEqual(response.data['created_by'],self.other.pk)
  own=f"/api/v1/projects/{response.data['id']}/"
  self.assertEqual(self.client.patch(own,{'name':'修改'},format='json').status_code,200)
  self.assertEqual(self.client.delete(own).status_code,204)
  self.client.force_authenticate(self.member)
  self.assertEqual(self.client.patch(url,{'participants':[self.other.pk]},format='json').status_code,403)
  self.client.force_authenticate(self.admin)
  self.assertEqual(self.client.patch(url,{'name':'管理员维护'},format='json').status_code,200)
 def test_creator_participant_changes_and_protected_deletion(self):
  url=f'/api/v1/projects/{self.project.pk}/'
  self.assertEqual(self.client.patch(url,{'participants':[self.other.pk]},format='json').status_code,200)
  self.assertEqual(list(self.project.participants.values_list('pk',flat=True)),[self.other.pk])
  Document.objects.create(code='P-1',title='文件',project=self.project,owner=self.owner)
  self.assertEqual(self.client.delete(url).status_code,409)
  self.assertEqual(self.client.patch(url,{'code':'NEW'},format='json').status_code,400)
 def test_legacy_project_admin_only_and_unauthenticated_denied(self):
  p=Project.objects.create(code='OLD',name='历史项目')
  self.assertEqual(self.client.patch(f'/api/v1/projects/{p.pk}/',{'name':'claim'},format='json').status_code,403)
  self.client.force_authenticate(None)
  self.assertIn(self.client.get('/api/v1/projects/').status_code,[401,403])
 def make_doc(self,visibility):
  d=Document.objects.create(code='P-'+str(Document.objects.count()),title='设计',project=self.project,owner=self.owner,visibility=visibility,status='released')
  v=DocumentVersion.objects.create(document=d,number=1,object_key=str(d.pk),filename='design.txt',size=4,sha256='a'*64,content_type='text/plain',uploaded_by=self.owner,is_released=True)
  return d,v
 def can_read(self,user,doc):
  self.client.force_authenticate(user)
  return self.client.get(f'/api/v1/documents/{doc.pk}/').status_code==200
 def test_project_scope_is_default_and_not_a_draft_or_edit_grant(self):
  r=self.client.post('/api/v1/documents/',{'project':self.project.pk,'title':'默认项目范围'},format='json')
  self.assertEqual(r.status_code,201,r.data);self.assertEqual(r.data['visibility'],'project')
  d=Document.objects.get(pk=r.data['id']);self.assertFalse(self.can_read(self.member,d))
  d.status='released';d.save();self.assertTrue(self.can_read(self.member,d));self.assertFalse(self.can_read(self.other,d))
  self.client.force_authenticate(self.member)
  self.assertEqual(self.client.patch(f'/api/v1/documents/{d.pk}/',{'title':'hack'},format='json').status_code,403)
  self.project.participants.remove(self.member);self.assertFalse(self.can_read(self.member,d))
  self.project.participants.add(self.other);self.assertTrue(self.can_read(self.other,d))
 def test_creator_included_and_only_released_versions_are_shared(self):
  d,v=self.make_doc('project');d.owner=self.other;d.save()
  self.assertTrue(self.can_read(self.owner,d))
  DocumentVersion.objects.create(document=d,number=2,object_key='draft-key',filename='draft.txt',size=1,sha256='b'*64,content_type='text/plain',uploaded_by=self.other)
  self.client.force_authenticate(self.member)
  r=self.client.get(f'/api/v1/documents/{d.pk}/versions/');self.assertEqual([x['id'] for x in r.data],[str(v.pk)])
  d.status='draft';d.save();self.assertFalse(self.can_read(self.member,d))
 def test_company_and_specified_recipients_do_not_mix_with_project_members(self):
  company,_=self.make_doc('company');self.assertTrue(self.can_read(self.other,company))
  private,_=self.make_doc('private');private.recipients.add(self.other)
  self.assertTrue(self.can_read(self.other,private));self.assertFalse(self.can_read(self.member,private))
  private.recipients.clear();self.assertFalse(self.can_read(self.other,private))
  private.status='draft';private.save();private.recipients.add(self.other);self.assertFalse(self.can_read(self.other,private))
 def test_workflow_scope_only_assigned_reviewer_gets_access(self):
  d,v=self.make_doc('approval');a=Approval.objects.create(document=d,version=v,submitted_by=self.owner)
  ApprovalTask.objects.create(approval=a,reviewer=self.other,order=1)
  self.assertTrue(self.can_read(self.other,d));self.assertFalse(self.can_read(self.member,d))
 def test_recipients_save_and_invalid_members_rejected(self):
  r=self.client.post('/api/v1/documents/',{'project':self.project.pk,'title':'定向发布','visibility':'private','recipients':[self.other.pk]},format='json')
  self.assertEqual(r.status_code,201,r.data);self.assertEqual(r.data['recipients'],[self.other.pk])
  self.assertEqual(self.client.patch(f'/api/v1/projects/{self.project.pk}/',{'participants':[99999]},format='json').status_code,400)
  self.other.is_active=False;self.other.save()
  self.assertEqual(self.client.post('/api/v1/documents/',{'project':self.project.pk,'title':'invalid','recipients':[self.other.pk]},format='json').status_code,400)

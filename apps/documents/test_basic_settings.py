from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from apps.documents.models import Project,Document
from apps.audit.models import AuditEvent
from apps.tags.models import Tag

class BasicSettingsTests(TestCase):
 def setUp(self):
  U=get_user_model();self.owner=U.objects.create_user('owner');self.other=U.objects.create_user('other');self.admin=U.objects.create_user('admin',is_staff=True)
  self.project=Project.objects.create(code='RD',name='项目',created_by=self.owner)
  self.client=APIClient();self.client.force_authenticate(self.owner)
 def create(self,**fields):
  return self.client.post('/api/v1/documents/',{'project':self.project.pk,'title':'设计',**fields},format='json')
 def test_manual_code_and_automatic_defaults(self):
  a=self.create(code='CUSTOM-DESIGN-001');self.assertEqual(a.status_code,201,a.data);self.assertEqual(a.data['code'],'CUSTOM-DESIGN-001')
  b=self.create();self.assertEqual(b.status_code,201,b.data);self.assertEqual(b.data['code'],'RD-0001')
  self.assertEqual(self.create(code='').data['code'],'RD-0002')
  self.assertEqual(self.create(code='CUSTOM-DESIGN-001').status_code,400)
 def test_manual_code_can_reserve_next_sequence(self):
  self.assertEqual(self.create(code='RD-0001').status_code,201)
  self.assertEqual(self.create().data['code'],'RD-0002')
 def test_draft_code_edit_uniqueness_permissions_and_audit(self):
  a=self.create(code='OLD').data;b=self.create(code='OTHER').data;url=f"/api/v1/documents/{a['id']}/"
  response=self.client.patch(url,{'code':'NEW'},format='json');self.assertEqual(response.status_code,200,response.data)
  event=AuditEvent.objects.filter(action='document.update').first();self.assertEqual(event.detail['previous_code'],'OLD');self.assertEqual(event.detail['code'],'NEW')
  self.assertEqual(self.client.patch(url,{'code':'OTHER'},format='json').status_code,400)
  self.assertEqual(self.client.patch(url,{'code':' '},format='json').status_code,400)
  self.client.force_authenticate(self.other);self.assertEqual(self.client.patch(url,{'code':'HACK'},format='json').status_code,404)
  self.client.force_authenticate(self.owner);Document.objects.filter(pk=a['id']).update(status='in_review')
  self.assertEqual(self.client.patch(url,{'code':'LATE'},format='json').status_code,400)
 def test_tag_creator_is_server_owned_and_other_users_read_only(self):
  r=self.client.post('/api/v1/tags/',{'name':'设计标签','created_by':self.admin.pk},format='json');self.assertEqual(r.status_code,201,r.data);self.assertEqual(r.data['created_by'],self.owner.pk)
  url=f"/api/v1/tags/{r.data['id']}/"
  self.client.force_authenticate(self.other)
  self.assertEqual(self.client.get('/api/v1/tags/').status_code,200)
  self.assertFalse(self.client.get(url).data['can_manage'])
  self.assertEqual(self.client.patch(url,{'name':'hack'},format='json').status_code,403)
  self.assertEqual(self.client.delete(url).status_code,403)
  self.client.force_authenticate(self.owner);self.assertEqual(self.client.patch(url,{'name':'重命名'},format='json').status_code,200)
  self.client.force_authenticate(self.admin);self.assertEqual(self.client.patch(url,{'name':'管理员修改'},format='json').status_code,200)
  self.assertEqual(self.client.delete(url).status_code,204)
 def test_tag_in_use_is_not_deleted(self):
  tag=Tag.objects.create(name='已使用',created_by=self.owner);d=Document.objects.create(code='USED',title='设计',project=self.project,owner=self.owner);d.tags.add(tag)
  url=f'/api/v1/tags/{tag.pk}/';self.assertFalse(self.client.get(url).data['can_delete'])
  self.assertEqual(self.client.delete(url).status_code,409);self.assertTrue(d.tags.filter(pk=tag.pk).exists())
 def test_legacy_tag_admin_only_and_search(self):
  tag=Tag.objects.create(name='历史标签');url=f'/api/v1/tags/{tag.pk}/'
  self.assertEqual(self.client.patch(url,{'name':'claim'},format='json').status_code,403)
  self.assertEqual(len(self.client.get('/api/v1/tags/?q=历史').data),1)
  self.assertEqual(len(self.client.get('/api/v1/tags/?q=missing').data),0)
  self.client.force_authenticate(self.admin);self.assertEqual(self.client.patch(url,{'name':'管理员维护'},format='json').status_code,200)
 def test_audit_only_own_even_on_owned_documents_and_detail_routes(self):
  d=Document.objects.create(code='AUDIT',title='设计',project=self.project,owner=self.owner)
  own=AuditEvent.objects.create(actor=self.owner,action='document.create',document=d)
  other=AuditEvent.objects.create(actor=self.other,action='document.download',document=d)
  system=AuditEvent.objects.create(actor=None,action='system.check',document=d)
  own_ids=[str(own.pk)]
  for suffix in ('',f'?document={d.pk}',f'?actor={self.other.pk}'):
   result=self.client.get('/api/v1/audit/'+suffix);self.assertEqual([x['id'] for x in result.data['results']],own_ids)
  self.assertEqual(self.client.get(f'/api/v1/audit/{other.pk}/').status_code,404)
  self.assertEqual(self.client.get(f'/api/v1/audit/{system.pk}/').status_code,404)
  self.client.force_authenticate(self.admin);self.assertEqual(self.client.get('/api/v1/audit/').data['count'],3)
  self.assertEqual(self.client.get(f'/api/v1/audit/{other.pk}/').status_code,200)

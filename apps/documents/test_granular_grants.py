from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from django.core.files.uploadedfile import SimpleUploadedFile
from .models import Document,DocumentVersion,Project,DocumentGrant
from apps.workflows.models import Approval,ApprovalTask

class GranularGrantTests(TestCase):
 def setUp(self):
  U=get_user_model();self.owner=U.objects.create_user('owner');self.member=U.objects.create_user('member');self.delegate=U.objects.create_user('delegate');self.other=U.objects.create_user('other')
  self.p=Project.objects.create(code='P',name='项目',created_by=self.owner);self.p.participants.add(self.member)
  self.d=Document.objects.create(code='P-1',title='设计',project=self.p,owner=self.owner,visibility='project',status='released')
  self.v=DocumentVersion.objects.create(document=self.d,number=1,filename='v.txt',object_key='v',size=1,sha256='a'*64,content_type='text/plain',uploaded_by=self.owner,is_released=True)
  self.url=f'/api/v1/documents/{self.d.pk}/';self.c=APIClient();self.c.force_authenticate(self.owner)
 def grant(self,user,permissions):return self.c.post(self.url+'grants/',{'user':user.pk,'permissions':permissions},format='json')
 def test_scope_members_shown_before_release_and_default_rights_enforced(self):
  rows=self.c.get(self.url+'grants/').data;member=next(x for x in rows if x['user']==self.member.pk)
  self.assertEqual(member['permissions'],['view','download','upgrade']);self.assertFalse(member['overridden'])
  self.c.force_authenticate(self.member);doc=self.c.get(self.url).data
  self.assertTrue(doc['can_upgrade']);self.assertFalse(doc['can_edit']);self.assertFalse(doc['can_manage_grants'])
  self.assertEqual(self.c.patch(self.url,{'title':'no'},format='json').status_code,403)
  self.assertEqual(self.grant(self.other,['view','download']).status_code,403)
  self.c.force_authenticate(self.owner);self.d.status='draft';self.d.save()
  row=next(x for x in self.c.get(self.url+'grants/').data if x['user']==self.member.pk);self.assertTrue(row['pending_release'])
 def test_scope_override_can_remove_upgrade_deny_access_and_restore(self):
  self.assertEqual(self.grant(self.member,['view','download']).status_code,200)
  self.c.force_authenticate(self.member);self.assertFalse(self.c.get(self.url).data['can_upgrade']);self.assertEqual(self.c.post(self.url+'revise/').status_code,403)
  self.c.force_authenticate(self.owner);self.assertEqual(self.grant(self.member,[]).status_code,200)
  self.c.force_authenticate(self.member);self.assertEqual(self.c.get(self.url).status_code,404)
  self.c.force_authenticate(self.owner);self.assertEqual(self.c.delete(self.url+'grants/',{'user':self.member.pk},format='json').status_code,200)
  self.c.force_authenticate(self.member);self.assertTrue(self.c.get(self.url).data['can_upgrade'])
 def test_upgrade_can_revise_upload_submit_but_not_edit_or_publish(self):
  self.c.force_authenticate(self.member);self.assertEqual(self.c.post(self.url+'revise/').status_code,200)
  self.assertEqual(self.c.get(self.url).status_code,200)
  self.assertEqual(self.c.post(self.url+'versions/',{'file':SimpleUploadedFile('v2.txt',b'new')},format='multipart').status_code,201)
  self.assertEqual(self.c.patch(self.url,{'title':'no'},format='json').status_code,403)
  self.assertEqual(self.c.post(self.url+'release/').status_code,403)
  self.assertEqual(self.c.post(self.url+'submit/',{'approver':self.other.pk},format='json').status_code,201)
 def test_delete_permission_does_not_grant_edit_upgrade_or_authorization(self):
  self.d.status='draft';self.d.save();self.assertEqual(self.grant(self.other,['delete']).status_code,200)
  self.c.force_authenticate(self.other);self.assertEqual(self.c.patch(self.url,{'title':'edited'},format='json').status_code,403)
  self.assertEqual(self.c.post(self.url+'versions/',{'file':SimpleUploadedFile('a.txt',b'a')},format='multipart').status_code,403)
  self.assertEqual(self.c.patch(self.url,{'visibility':'company'},format='json').status_code,403)
  self.assertEqual(self.c.post(self.url+'submit/',{'approver':self.member.pk},format='json').status_code,403)
 def test_manager_can_delegate_but_cannot_override_workflow_or_owner(self):
  self.assertEqual(self.grant(self.delegate,['manage']).status_code,200)
  self.c.force_authenticate(self.delegate);self.assertTrue(self.c.get(self.url).data['can_manage_grants'])
  self.assertEqual(self.grant(self.other,['view','download','upgrade']).status_code,200)
  self.assertEqual(self.grant(self.owner,[]).status_code,400)
  self.assertEqual(self.c.post(self.url+'release/').status_code,400)
  self.assertEqual(self.grant(self.member,['unknown']).status_code,400)
 def test_scope_changes_dynamic_and_reviewers_keep_required_view(self):
  self.p.participants.remove(self.member);self.c.force_authenticate(self.member);self.assertEqual(self.c.get(self.url).status_code,404)
  self.p.participants.add(self.other);self.c.force_authenticate(self.owner)
  row=next(x for x in self.c.get(self.url+'grants/').data if x['user']==self.other.pk);self.assertEqual(row['permissions'],['view','download','upgrade'])
  a=Approval.objects.create(document=self.d,version=self.v,submitted_by=self.owner);ApprovalTask.objects.create(approval=a,reviewer=self.other,order=1)
  self.assertEqual(self.grant(self.other,[]).status_code,200)
  self.c.force_authenticate(self.other);self.assertEqual(self.c.get(self.url).status_code,200);self.assertFalse(self.c.get(self.url).data['can_upgrade'])
 def test_all_company_specific_and_approval_ranges_list_actual_members(self):
  self.d.visibility='company';self.d.save();self.assertIn(self.other.pk,[x['user'] for x in self.c.get(self.url+'grants/').data])
  self.d.visibility='private';self.d.save();self.d.recipients.add(self.other)
  self.assertIn(self.other.pk,[x['user'] for x in self.c.get(self.url+'grants/').data]);self.assertNotIn(self.member.pk,[x['user'] for x in self.c.get(self.url+'grants/').data])
  self.d.visibility='approval';self.d.save();a=Approval.objects.create(document=self.d,version=self.v,submitted_by=self.owner);ApprovalTask.objects.create(approval=a,reviewer=self.member,order=1)
  row=next(x for x in self.c.get(self.url+'grants/').data if x['user']==self.member.pk);self.assertIn('upgrade',row['permissions'])
 def test_view_and_download_are_enforced_independently_on_all_file_routes(self):
  from io import BytesIO
  from unittest.mock import patch
  from apps.signatures.models import SealedArtifact
  a=Approval.objects.create(document=self.d,version=self.v,submitted_by=self.owner,state='approved')
  artifact=SealedArtifact.objects.create(version=self.v,approval=a,created_by=self.owner,object_key='approved-file',sha256='b'*64)
  raw=self.url+f'versions/{self.v.pk}/download/';approved=self.url+f'artifacts/{artifact.pk}/download/'
  preview=self.url+f'versions/{self.v.pk}/preview/';approval_preview=f'/api/v1/approvals/{a.pk}/preview/'
  self.assertEqual(self.grant(self.other,['view']).status_code,200)
  self.c.force_authenticate(self.other)
  self.assertTrue(self.c.get(self.url).data['can_view']);self.assertFalse(self.c.get(self.url).data['can_download'])
  self.assertEqual(self.c.get(raw).status_code,403);self.assertEqual(self.c.get(approved).status_code,403)
  with patch('apps.documents.preview.preview_metadata',return_value={'pages':[]}):
   self.assertEqual(self.c.get(preview).status_code,200);self.assertEqual(self.c.get(approval_preview).status_code,200)
  self.c.force_authenticate(self.owner);self.assertEqual(self.grant(self.other,['download']).status_code,200)
  self.c.force_authenticate(self.other)
  self.assertFalse(self.c.get(self.url).data['can_view']);self.assertTrue(self.c.get(self.url).data['can_download'])
  self.assertEqual(self.c.get(preview).status_code,403);self.assertEqual(self.c.get(approval_preview).status_code,403)
  self.assertEqual(self.c.get(f'/api/v1/approvals/{a.pk}/preview/pages/1/').status_code,403)
  with patch('apps.documents.views.open_object',side_effect=lambda key:BytesIO(b'file bytes')):
   self.assertEqual(self.c.get(raw).status_code,200);self.assertEqual(self.c.get(approved).status_code,200)
 def test_manage_automatically_expands_and_allows_management_and_delete(self):
  from .authorization import PERMISSIONS
  self.assertEqual(self.grant(self.delegate,['manage']).status_code,200)
  saved=DocumentGrant.objects.get(document=self.d,user=self.delegate);self.assertEqual(saved.permissions,PERMISSIONS)
  self.c.force_authenticate(self.delegate);data=self.c.get(self.url).data
  for field in ['can_manage','can_manage_grants','can_view','can_download','can_upgrade','can_delete','can_edit']:self.assertTrue(data[field])
  self.assertEqual(self.c.post(self.url+'revise/').status_code,200)
  self.assertEqual(self.c.patch(self.url,{'title':'manager edit'},format='json').status_code,200)
  self.assertEqual(self.c.delete(self.url).status_code,200)
  self.d.refresh_from_db();self.assertEqual(self.d.status,'archived');self.assertTrue(DocumentVersion.objects.filter(pk=self.v.pk).exists())
 def test_delete_is_soft_and_does_not_allow_management(self):
  self.assertEqual(self.grant(self.other,['delete']).status_code,200)
  self.c.force_authenticate(self.other);self.assertFalse(self.c.get(self.url).data['can_manage'])
  self.assertEqual(self.c.delete(self.url).status_code,200)
  self.d.refresh_from_db();self.assertEqual(self.d.status,'archived');self.assertTrue(Document.objects.filter(pk=self.d.pk).exists())
 def test_legacy_edit_does_not_silently_grant_delete(self):
  DocumentGrant.objects.create(document=self.d,user=self.other,role='editor')
  self.c.force_authenticate(self.other);data=self.c.get(self.url).data
  self.assertTrue(data['can_view']);self.assertTrue(data['can_download']);self.assertTrue(data['can_upgrade']);self.assertFalse(data['can_delete']);self.assertFalse(data['can_manage']);self.assertFalse(data['can_edit'])

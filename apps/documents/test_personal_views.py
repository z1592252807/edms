from django.core.files.uploadedfile import SimpleUploadedFile
from apps.documents.services import upload_version
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from apps.workflows.models import Approval,ApprovalTask
from apps.audit.models import AuditEvent
from .models import Document,Project

class PersonalDocumentViewsTests(TestCase):
    def setUp(self):
        User=get_user_model();self.user=User.objects.create_user('mine');self.other=User.objects.create_user('other')
        self.project=Project.objects.create(code='PERSONAL',name='个人列表验证')
        self.own=Document.objects.create(code='OWN',title='我的编写',project=self.project,owner=self.user)
        self.handled=Document.objects.create(code='HANDLED',title='已处理',project=self.project,owner=self.other)
        self.waiting=Document.objects.create(code='WAITING',title='尚未处理',project=self.project,owner=self.other)
        self.version=upload_version(self.handled,self.other,SimpleUploadedFile('test.txt',b'Workflow test'))
        approval=Approval.objects.create(document=self.handled,version=self.version,submitted_by=self.other)
        ApprovalTask.objects.create(approval=approval,reviewer=self.user,order=1,decision='approved',decided_at=timezone.now())
        other_version=upload_version(self.waiting,self.other,SimpleUploadedFile('test.txt',b'Workflow test'))
        other_approval=Approval.objects.create(document=self.waiting,version=other_version,submitted_by=self.other)
        ApprovalTask.objects.create(approval=other_approval,reviewer=self.user,order=1)
        self.client=APIClient();self.client.force_authenticate(self.user)
    def codes(self,scope):
        result=self.client.get('/api/v1/documents/',{'scope':scope})
        self.assertEqual(result.status_code,200)
        return {d['code'] for d in result.data['results']}
    def test_done_only_includes_confirmed_personal_decisions(self):
        self.assertEqual(self.codes('done'),{'HANDLED'})
        self.assertEqual(self.client.get('/api/v1/dashboard/').data['my_done'],1)
    def test_authored_includes_creator_and_version_author(self):
        self.assertEqual(self.codes('authored'),{'OWN'})
        self.version.uploaded_by=self.user;self.version.save(update_fields=['uploaded_by'])
        self.assertEqual(self.codes('authored'),{'OWN','HANDLED'})
    def test_published_uses_actual_publisher_and_counts_documents_once(self):
        AuditEvent.objects.create(actor=self.other,action='document.release',document=self.own)
        self.assertEqual(self.codes('published'),set())
        for _ in range(2): AuditEvent.objects.create(actor=self.user,action='document.release',document=self.own)
        self.assertEqual(self.codes('published'),{'OWN'})
        self.assertEqual(self.client.get('/api/v1/dashboard/').data['my_published'],1)
    def test_personal_scope_validation_and_admin_does_not_expand_my_documents(self):
        self.assertEqual(self.client.get('/api/v1/documents/?scope=invalid').status_code,400)
        self.user.is_staff=True;self.user.save(update_fields=['is_staff'])
        self.assertEqual(self.codes('authored'),{'OWN'})

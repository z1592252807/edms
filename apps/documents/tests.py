from io import BytesIO
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from reportlab.pdfgen import canvas
from pypdf import PdfReader
from PIL import Image
from apps.organizations.models import Department
from apps.workflows.models import Approval
from apps.audit.models import AuditEvent
from .models import Project,Document,DocumentVersion
from .services import upload_version

class DocumentFlowTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.dept=Department.objects.create(name='研发中心',code='RD')
        self.owner=User.objects.create_user('owner',password='StrongPassword!234',department=self.dept)
        self.reviewer=User.objects.create_user('reviewer',password='StrongPassword!234',department=self.dept)
        self.reviewer2=User.objects.create_user('reviewer2',password='StrongPassword!234')
        self.reader=User.objects.create_user('reader',password='StrongPassword!234',department=self.dept)
        self.outsider=User.objects.create_user('outsider',password='StrongPassword!234')
        self.admin=User.objects.create_superuser('admin',password='StrongPassword!234')
        self.client=APIClient(); self.client.force_authenticate(self.owner)
        response=self.client.post('/api/v1/documents/',{'project':Project.objects.create(code='TEST',name='测试项目').pk,'code':'RD-001','title':'设计规范','department':self.dept.pk,'visibility':'department'},format='json')
        self.assertEqual(response.status_code,201,response.data)
        self.doc=Document.objects.get(pk=response.data['id']); self.url=f'/api/v1/documents/{self.doc.pk}/'
    def upload(self,content=b'engineering notes',name='design.txt'):
        response=self.client.post(self.url+'versions/',{'file':SimpleUploadedFile(name,content),'note':'初始设计'},format='multipart')
        self.assertEqual(response.status_code,201,response.data); return response.data
    def submit(self,reviewers=None):
        response=self.client.post(self.url+'submit/',{'checker':(reviewers[0] if reviewers and len(reviewers)>1 else None),'approver':(reviewers[-1] if reviewers else self.reviewer.pk)},format='json')
        self.assertEqual(response.status_code,201,response.data); Approval.objects.filter(pk=response.data['id']).update(signatures_required=False); return response.data
    def decision(self,approval,user,decision='approved',comment='核查通过'):
        self.client.force_authenticate(user)
        return self.client.post(f'/api/v1/approvals/{approval["id"]}/decide/',{'decision':decision,'comment':comment},format='json')
    def test_private_draft_not_visible_to_department(self):
        self.upload(); self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get(self.url).status_code,404)
        self.assertEqual(self.client.get('/api/v1/documents/?q=设计').data['count'],0)
    def test_version_hash_and_non_disclosure_of_key(self):
        import hashlib
        version=self.upload(); self.assertEqual(version['sha256'],hashlib.sha256(b'engineering notes').hexdigest())
        self.assertNotIn('object_key',version)
        result=self.client.get(self.url+f'versions/{version["id"]}/download/')
        self.assertEqual(result.status_code,200); self.assertEqual(b''.join(result.streaming_content),b'engineering notes')
        self.assertTrue(AuditEvent.objects.filter(action='document.download').exists())
    def test_unassigned_user_cannot_download_known_version(self):
        version=self.upload(); self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get(self.url+f'versions/{version["id"]}/download/').status_code,404)
    def test_reader_grant_cannot_modify_or_upload(self):
        response=self.client.post(self.url+'grants/',{'user':self.reader.pk,'role':'reader'},format='json')
        self.assertEqual(response.status_code,200)
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get(self.url).status_code,200)
        self.assertEqual(self.client.patch(self.url,{'title':'changed'},format='json').status_code,403)
        self.assertEqual(self.client.post(self.url+'versions/',{'file':SimpleUploadedFile('test.txt',b'content')},format='multipart').status_code,403)
    def test_editor_cannot_regrant_or_publish(self):
        self.client.post(self.url+'grants/',{'user':self.reader.pk,'role':'editor'},format='json')
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.patch(self.url,{'title':'新标题'},format='json').status_code,403)
        self.assertEqual(self.client.post(self.url+'grants/',{'user':self.outsider.pk,'role':'editor'},format='json').status_code,403)
        self.assertEqual(self.client.post(self.url+'release/').status_code,403)
    def test_submit_requires_file_and_separate_reviewer(self):
        self.assertEqual(self.client.post(self.url+'submit/',{'approver':self.reviewer.pk},format='json').status_code,400)
        self.upload()
        self.assertEqual(self.client.post(self.url+'submit/',{'approver':self.owner.pk},format='json').status_code,400)
        self.assertEqual(self.client.post(self.url+'submit/',{'checker':self.reviewer.pk,'approver':self.reviewer.pk},format='json').status_code,400)
    def test_sequential_review_freezes_version(self):
        self.upload(); approval=self.submit([self.reviewer.pk,self.reviewer2.pk])
        response=self.client.post(self.url+'versions/',{'file':SimpleUploadedFile('new.txt',b'new')},format='multipart')
        self.assertEqual(response.status_code,400)
        self.assertEqual(self.client.patch(self.url,{'title':'new'},format='json').status_code,400)
        self.assertEqual(self.decision(approval,self.reviewer2).status_code,403)
        self.assertEqual(self.decision(approval,self.reviewer).status_code,200)
        self.doc.refresh_from_db(); self.assertEqual(self.doc.status,'in_review')
        self.assertEqual(self.decision(approval,self.reviewer).status_code,403)
        self.assertEqual(self.decision(approval,self.reviewer2).status_code,200)
        self.doc.refresh_from_db(); self.assertEqual(self.doc.status,'approved')
    def test_release_department_scope_and_new_revision(self):
        version=self.upload(); approval=self.submit(); self.decision(approval,self.reviewer)
        self.client.force_authenticate(self.owner); self.assertEqual(self.client.post(self.url+'release/').status_code,200)
        self.client.force_authenticate(self.reader); self.assertEqual(self.client.get(self.url).status_code,200)
        self.assertEqual(self.client.get(self.url+'versions/').data[0]['id'],version['id'])
        self.client.force_authenticate(self.outsider); self.assertEqual(self.client.get(self.url).status_code,404)
        self.client.force_authenticate(self.owner); self.client.post(self.url+'revise/')
        next_version=self.upload(b'new'); self.assertEqual(next_version['number'],2)
        self.assertEqual(self.client.post(self.url+'release/').status_code,400)
        self.client.force_authenticate(self.reader); self.assertEqual(self.client.get(self.url).status_code,404)
    def test_rejection_requires_comment_and_returns_to_draft(self):
        self.upload(); approval=self.submit()
        self.assertEqual(self.decision(approval,self.reviewer,'rejected','').status_code,400)
        self.assertEqual(self.decision(approval,self.reviewer,'rejected','请补充计算依据').status_code,200)
        self.doc.refresh_from_db(); self.assertEqual(self.doc.status,'draft')
    def test_owner_can_cancel_but_reviewer_cannot(self):
        self.upload(); approval=self.submit()
        url=f'/api/v1/approvals/{approval["id"]}/cancel/'
        self.client.force_authenticate(self.reviewer); self.assertEqual(self.client.post(url).status_code,403)
        self.client.force_authenticate(self.owner); self.assertEqual(self.client.post(url).status_code,200)
        self.doc.refresh_from_db(); self.assertEqual(self.doc.status,'draft')
    def test_invalid_upload_and_size_limit(self):
        self.assertEqual(self.client.post(self.url+'versions/',{'file':SimpleUploadedFile('fake.pdf',b'not pdf')},format='multipart').status_code,400)
        self.assertEqual(self.client.post(self.url+'versions/',{'file':SimpleUploadedFile('run.exe',b'bad')},format='multipart').status_code,400)
        with override_settings(EDMS_MAX_UPLOAD_BYTES=2):
            self.assertEqual(self.client.post(self.url+'versions/',{'file':SimpleUploadedFile('file.txt',b'large')},format='multipart').status_code,400)
    def test_failed_metadata_write_cleans_uploaded_object(self):
        with patch('apps.documents.services.DocumentVersion.objects.create',side_effect=RuntimeError('database unavailable')),patch('apps.documents.services.cleanup') as cleanup:
            with self.assertRaises(RuntimeError): upload_version(self.doc,self.owner,SimpleUploadedFile('design.txt',b'text'))
            cleanup.assert_called_once()
        self.assertEqual(self.doc.versions.count(),0)
    def test_pdf_approval_preserves_original_and_generates_watermark(self):
        stream=BytesIO(); c=canvas.Canvas(stream); c.drawString(30,700,'Original engineering design'); c.showPage(); c.save()
        original=stream.getvalue(); version=self.upload(original,'design.pdf'); approval=self.submit(); self.decision(approval,self.reviewer)
        self.client.force_authenticate(self.owner)
        response=self.client.post(self.url+'artifacts/',{},format='json'); self.assertEqual(response.status_code,201,response.data)
        file=self.client.get(self.url+f'artifacts/{response.data["id"]}/download/')
        rendered=b''.join(file.streaming_content); parsed=PdfReader(BytesIO(rendered))
        self.assertIn('APPROVED',parsed.pages[0].extract_text())
        original_key=DocumentVersion.objects.get(pk=version['id']).object_key
        self.assertEqual(default_storage.open(original_key).read(),original)
    def test_seal_owner_boundary(self):
        image=BytesIO(); Image.new('RGBA',(40,40),'red').save(image,format='PNG')
        response=self.client.post('/api/v1/seals/',{'name':'我的印章','file':SimpleUploadedFile('seal.png',image.getvalue())},format='multipart')
        self.assertEqual(response.status_code,201,response.data)
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get('/api/v1/seals/').data['count'],0)
        self.assertEqual(self.client.delete(f'/api/v1/seals/{response.data["id"]}/').status_code,404)
    def test_archive_is_soft_and_rejects_pending(self):
        self.upload(); approval=self.submit(); self.assertEqual(self.client.delete(self.url).status_code,400)
        self.client.post(f'/api/v1/approvals/{approval["id"]}/cancel/')
        self.assertEqual(self.client.delete(self.url).status_code,200)
        self.doc.refresh_from_db(); self.assertEqual(self.doc.status,'archived'); self.assertEqual(self.doc.versions.count(),1)
    def test_anonymous_api_denied(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get('/api/v1/documents/').status_code,403)
    def test_invalid_uuid_returns_404(self):
        self.assertEqual(self.client.get('/api/v1/documents/not-a-uuid/').status_code,404)


    def test_public_reader_sees_only_released_versions(self):
        first=self.upload(); second=self.upload(b'revised design')
        approval=self.submit(); self.decision(approval,self.reviewer)
        self.client.force_authenticate(self.owner); self.client.post(self.url+'release/')
        self.client.force_authenticate(self.reader)
        result=self.client.get(self.url+'versions/')
        self.assertEqual([v['id'] for v in result.data],[second['id']])
        self.assertEqual(self.client.get(self.url+f'versions/{first["id"]}/download/').status_code,404)
    def test_invalid_numeric_filter_returns_400(self):
        self.assertEqual(self.client.get('/api/v1/documents/?catalog=invalid').status_code,400)
        self.assertEqual(self.client.get('/api/v1/documents/?department=-1').status_code,400)
    def test_grant_revocation_removes_access(self):
        self.upload(); self.client.post(self.url+'grants/',{'user':self.outsider.pk,'role':'reader'},format='json')
        self.client.force_authenticate(self.outsider); self.assertEqual(self.client.get(self.url).status_code,200)
        self.client.force_authenticate(self.owner); self.client.delete(self.url+'grants/',{'user':self.outsider.pk},format='json')
        self.client.force_authenticate(self.outsider); self.assertEqual(self.client.get(self.url).status_code,404)
    def test_unapproved_pdf_artifact_rejected(self):
        self.upload(); self.assertEqual(self.client.post(self.url+'artifacts/',{},format='json').status_code,400)
    def test_company_release_is_visible_but_not_editable(self):
        self.client.patch(self.url,{'visibility':'company'},format='json')
        self.upload(); approval=self.submit(); self.decision(approval,self.reviewer)
        self.client.force_authenticate(self.owner); self.client.post(self.url+'release/')
        self.client.force_authenticate(self.outsider); self.assertEqual(self.client.get(self.url).status_code,200)
        self.assertEqual(self.client.patch(self.url,{'title':'unauthorized'},format='json').status_code,403)

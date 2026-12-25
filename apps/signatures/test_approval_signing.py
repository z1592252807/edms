from io import BytesIO
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient
from PIL import Image
from reportlab.pdfgen import canvas
from pypdf import PdfReader
from apps.documents.models import Project,Document
from apps.documents.services import upload_version
from apps.workflows.services import submit,decide
from apps.storage.services import open_object
from .services import upload_seal
from .models import ApprovalSignature,SealedArtifact

class ApprovalSigningTests(TestCase):
    def test_signed_download_preserves_pages_without_signatures(self):
        from .services import render_approved_pdf

        source=BytesIO()
        pdf=canvas.Canvas(source)
        for title in ['First page', 'Signed page', 'Last page']:
            pdf.drawString(40,700,title)
            pdf.showPage()
        pdf.save()
        image=BytesIO()
        Image.new('RGB',(100,40),'black').save(image,format='PNG')
        signature={'placement':{'page':2,'x':.2,'y':.3,'width':.2,'height':.08},
                   'image':image.getvalue(),'date':'2026-11-09'}
        result=PdfReader(BytesIO(render_approved_pdf(source,'test',signatures=[signature],watermark=False)))
        self.assertEqual(len(result.pages),3)
        self.assertIn('First page',result.pages[0].extract_text())
        self.assertIn('2026-11-09',result.pages[1].extract_text())
        self.assertTrue(result.pages[1].images)
        self.assertIn('Last page',result.pages[2].extract_text())

    def test_date_font_scales_with_signature_and_fits_its_width(self):
        from .date_layout import date_font_size
        from reportlab.pdfbase.pdfmetrics import stringWidth
        small={'width':.08,'height':.025};large={'width':.3,'height':.12}
        small_font=date_font_size(595,842,small,'2026-10-14')
        large_font=date_font_size(595,842,large,'2026-10-14')
        self.assertGreater(large_font,small_font)
        self.assertLessEqual(stringWidth('2026-10-14','Helvetica',small_font),595*.08*.9)
        self.assertGreater(date_font_size(1190,1684,large,'2026-10-14'),large_font)
    def setUp(self):
        User=get_user_model();self.owner=User.objects.create_user('owner');self.checker=User.objects.create_user('checker');self.auditor=User.objects.create_user('auditor');self.approver=User.objects.create_user('approver')
        self.project=Project.objects.create(code='P',name='测试')
        self.doc=Document.objects.create(project=self.project,code='P-0001',title='设计',owner=self.owner)
        stream=BytesIO();c=canvas.Canvas(stream);c.drawString(40,700,'Original engineering PDF');c.save();self.original=stream.getvalue()
        self.version=upload_version(self.doc,self.owner,SimpleUploadedFile('design.pdf',self.original))
        self.client=APIClient();self.client.force_authenticate(self.owner);self.url=f'/api/v1/documents/{self.doc.pk}/'
        self.seals={}
        for user in [self.checker,self.auditor,self.approver]:
            image=BytesIO();Image.new('RGBA',(100,40),(20,40,60,255)).save(image,format='PNG')
            self.seals[user.pk]=upload_seal(user,'本人签名',SimpleUploadedFile('sign.png',image.getvalue()))
    def approve(self,roles):
        approval=submit(self.doc,self.owner,roles)
        for task in approval.tasks.all(): decide(approval,task.reviewer,'approved','核查通过')
        approval.refresh_from_db();return approval
    def sign(self,approval,user,seal=None,confirmed=True):
        self.client.force_authenticate(user)
        return self.client.post(f'/api/v1/approvals/{approval.pk}/sign/',{'seal':str((seal or self.seals[user.pk]).pk),'confirmed':confirmed},format='json')
    def test_optional_steps_and_required_approver(self):
        for data in [{},{'checker':self.checker.pk},{'reviewers':[self.approver.pk]},{'checker':self.approver.pk,'approver':self.approver.pk}]:
            self.assertEqual(self.client.post(self.url+'submit/',data,format='json').status_code,400)
        result=self.client.post(self.url+'submit/',{'approver':self.approver.pk},format='json')
        self.assertEqual(result.status_code,201)
        self.assertEqual([t['role'] for t in result.data['tasks']],['approver'])
    def test_three_roles_and_signatures_before_release(self):
        approval=self.approve({'checker':self.checker.pk,'auditor':self.auditor.pk,'approver':self.approver.pk})
        self.assertEqual(list(approval.tasks.values_list('role',flat=True)),['checker','auditor','approver'])
        self.assertEqual(self.client.post(self.url+'release/').status_code,400)
        for user in [self.checker,self.auditor,self.approver]: self.assertEqual(self.sign(approval,user).status_code,200)
        artifact=SealedArtifact.objects.get(approval=approval)
        with open_object(artifact.object_key) as stream: pdf=PdfReader(BytesIO(stream.read()))
        self.assertEqual(len(pdf.pages),2)
        text=pdf.pages[-1].extract_text();self.assertIn(self.version.sha256,text);self.assertIn('checker / checker',text);self.assertIn('auditor / auditor',text);self.assertIn('approver / approver',text)
        self.assertEqual(ApprovalSignature.objects.count(),3)
        self.client.force_authenticate(self.owner);self.assertEqual(self.client.post(self.url+'release/').status_code,200)
        with open_object(self.version.object_key) as stream:self.assertEqual(stream.read(),self.original)
    def test_signer_cannot_use_other_image_or_duplicate_signature(self):
        approval=self.approve({'approver':self.approver.pk})
        self.assertEqual(self.sign(approval,self.approver,self.seals[self.checker.pk]).status_code,400)
        self.assertEqual(self.sign(approval,self.approver,confirmed=False).status_code,400)
        self.assertEqual(self.sign(approval,self.approver).status_code,200)
        self.assertEqual(self.sign(approval,self.approver).status_code,400)
        self.assertEqual(ApprovalSignature.objects.count(),1)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(f'/api/v1/approvals/{approval.pk}/sign/',{'seal':str(self.seals[self.approver.pk].pk),'confirmed':True},format='json').status_code,403)
    def test_current_step_can_sign_but_superseded_approval_cannot(self):
        approval=submit(self.doc,self.owner,{'approver':self.approver.pk})
        self.assertEqual(self.sign(approval,self.approver).status_code,200)
        decide(approval,self.approver,'approved','通过')
        self.client.force_authenticate(self.owner);self.assertEqual(self.client.post(self.url+'revise/').status_code,200)
        self.assertEqual(self.sign(approval,self.approver).status_code,400)
    def test_online_preview_enforces_access_and_renders_frozen_version(self):
        approval=submit(self.doc,self.owner,{'approver':self.approver.pk})
        self.client.force_authenticate(self.approver)
        url=f'/api/v1/approvals/{approval.pk}/preview/'
        response=self.client.get(url)
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['version'],str(self.version.pk))
        self.assertEqual(response.data['sha256'],self.version.sha256)
        self.assertEqual(len(response.data['pages']),1)
        page=self.client.get(url+'pages/1/')
        self.assertEqual(page.status_code,200)
        self.assertTrue(page.content.startswith(b'\x89PNG'))
        self.assertEqual(self.client.get(url+'pages/2/').status_code,400)
        outsider=get_user_model().objects.create_user('outsider')
        self.client.force_authenticate(outsider)
        self.assertEqual(self.client.get(url).status_code,404)
        self.assertEqual(self.client.get(url+'pages/1/').status_code,404)
    def test_place_signature_during_current_step_and_render_on_source_page(self):
        approval=submit(self.doc,self.owner,{'checker':self.checker.pk,'approver':self.approver.pk})
        pos={'page':1,'x':.2,'y':.3,'width':.2,'height':.08}
        self.client.force_authenticate(self.approver)
        self.assertEqual(self.client.post(f'/api/v1/approvals/{approval.pk}/sign/',{'seal':str(self.seals[self.approver.pk].pk),'confirmed':True,'placement':pos},format='json').status_code,403)
        for person in [self.checker,self.approver]:
            self.client.force_authenticate(person)
            response=self.client.post(f'/api/v1/approvals/{approval.pk}/sign/',{'seal':str(self.seals[person.pk].pk),'confirmed':True,'placement':pos},format='json')
            self.assertEqual(response.status_code,200,response.data)
            decide(approval,person,'approved','通过')
        from .services import create_artifact
        artifact=create_artifact(self.doc,self.owner)
        with open_object(artifact.object_key) as stream: pdf=PdfReader(BytesIO(stream.read()))
        self.assertIn('/XObject',pdf.pages[0]['/Resources'])
        self.assertEqual(ApprovalSignature.objects.first().placement,pos)
        self.client.force_authenticate(self.owner)
        response=self.client.get(f'/api/v1/documents/{self.doc.pk}/versions/{approval.version_id}/download/')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response['Content-Type'],'application/pdf')
        downloaded=PdfReader(BytesIO(b''.join(response.streaming_content)))
        self.assertEqual(len(downloaded.pages),1)
        self.assertIn('/XObject',downloaded.pages[0]['/Resources'])
        self.assertIn(ApprovalSignature.objects.first().approved_on.isoformat(),downloaded.pages[0].extract_text())

    def test_text_and_image_download_as_signed_pdf(self):
        image=BytesIO()
        Image.new('RGB',(600,400),'white').save(image,format='PNG')
        for filename,content in [('notes.txt',b'Engineering notes'),('drawing.png',image.getvalue())]:
            with self.subTest(filename=filename):
                doc=Document.objects.create(project=self.project,code=filename,title=filename,owner=self.owner)
                version=upload_version(doc,self.owner,SimpleUploadedFile(filename,content))
                approval=submit(doc,self.owner,{'approver':self.approver.pk})
                self.client.force_authenticate(self.approver)
                base=f'/api/v1/approvals/{approval.pk}/'
                from django.core.files.storage import default_storage
                from apps.documents.preview import review_pdf_key
                self.assertTrue(default_storage.exists(review_pdf_key(version)))
                self.assertTrue(self.client.get(base+'preview/').data['signable'])
                pos={'page':1,'x':.2,'y':.3,'width':.2,'height':.08}
                result=self.client.post(base+'sign/',{'seal':str(self.seals[self.approver.pk].pk),'confirmed':True,'placement':pos},format='json')
                self.assertEqual(result.status_code,200,result.data)
                self.assertEqual(self.client.post(base+'decide/',{'decision':'approved'},format='json').status_code,200)
                self.client.force_authenticate(self.owner)
                response=self.client.get(f'/api/v1/documents/{doc.pk}/versions/{version.pk}/download/')
                self.assertEqual(response.status_code,200)
                self.assertIn(filename.rsplit('.',1)[0]+'.pdf',response['Content-Disposition'])
                pdf=PdfReader(BytesIO(b''.join(response.streaming_content)))
                signature=ApprovalSignature.objects.get(task__approval=approval)
                self.assertIn(signature.approved_on.isoformat(),pdf.pages[0].extract_text())
                self.assertTrue(pdf.pages[0].images)

    def test_dwg_and_zip_can_be_approved_and_downloaded_without_signing(self):
        for filename in ['drawing.dwg','archive.zip']:
            with self.subTest(filename=filename):
                doc=Document.objects.create(project=self.project,code=filename,title=filename,owner=self.owner)
                version=upload_version(doc,self.owner,SimpleUploadedFile(filename,b'original'))
                approval=submit(doc,self.owner,{'approver':self.approver.pk})
                self.assertFalse(approval.signatures_required)
                self.assertEqual(self.sign(approval,self.approver).status_code,400)
                response=self.client.post(f'/api/v1/approvals/{approval.pk}/decide/',{'decision':'approved'},format='json')
                self.assertEqual(response.status_code,200,response.data)
                self.client.force_authenticate(self.owner)
                self.assertEqual(self.client.post(f'/api/v1/documents/{doc.pk}/release/').status_code,200)
                response=self.client.get(f'/api/v1/documents/{doc.pk}/versions/{version.pk}/download/')
                self.assertEqual(response['X-EDMS-Signature-Unavailable'],'1')
                self.assertEqual(b''.join(response.streaming_content),b'original')

    def test_reject_out_of_bounds_and_nonfinite_signature_positions(self):
        approval=self.approve({'approver':self.approver.pk})
        self.client.force_authenticate(self.approver)
        for pos in [{'page':1,'x':.95,'y':.3,'width':.2,'height':.08},{'page':0,'x':.1,'y':.2,'width':.2,'height':.08},{'page':1,'x':'NaN','y':.2,'width':.2,'height':.08}]:
            response=self.client.post(f'/api/v1/approvals/{approval.pk}/sign/',{'seal':str(self.seals[self.approver.pk].pk),'confirmed':True,'placement':pos},format='json')
            self.assertEqual(response.status_code,400)
        self.assertEqual(ApprovalSignature.objects.count(),0)
    def test_signature_image_is_private_and_approval_image_uses_document_access(self):
        approval=self.approve({'approver':self.approver.pk})
        self.assertEqual(self.sign(approval,self.approver).status_code,200)
        task=approval.tasks.first()
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(f'/api/v1/seals/{self.seals[self.approver.pk].pk}/image/').status_code,404)
        self.assertEqual(self.client.get(f'/api/v1/approvals/{approval.pk}/signatures/{task.pk}/image/').status_code,200)
    def test_insert_then_approve_saves_signature_date_and_remembers_choice(self):
        from django.utils import timezone
        approval=submit(self.doc,self.owner,{'approver':self.approver.pk})
        self.client.force_authenticate(self.approver)
        pos={'page':1,'x':.2,'y':.3,'width':.2,'height':.08}
        payload={'seal':str(self.seals[self.approver.pk].pk),'confirmed':True,'placement':pos}
        self.assertEqual(self.client.post(f'/api/v1/approvals/{approval.pk}/decide/',{'decision':'approved','comment':'通过',**payload},format='json').status_code,400)
        self.assertFalse(ApprovalSignature.objects.filter(task__approval=approval).exists())
        inserted=self.client.post(f'/api/v1/approvals/{approval.pk}/sign/',payload,format='json')
        self.assertEqual(inserted.status_code,200,inserted.data)
        self.assertEqual(inserted.data['tasks'][0]['role'],'approver')
        self.assertEqual(inserted.data['tasks'][0]['signature_date'],timezone.localdate().isoformat())
        self.assertEqual(self.client.get(f'/api/v1/approvals/{approval.pk}/').data['state'],'pending')
        result=self.client.post(f'/api/v1/approvals/{approval.pk}/decide/',{'decision':'approved','comment':'通过'},format='json')
        self.assertEqual(result.status_code,200,result.data)
        signature=ApprovalSignature.objects.get(task__approval=approval)
        self.assertEqual(signature.approved_on,timezone.localdate())
        self.assertEqual(self.client.get('/api/v1/seals/default/').data['seal'],str(signature.seal_id))
        self.assertEqual(result.data['tasks'][0]['signature_date'],timezone.localdate().isoformat())
    def test_failed_combined_decision_rolls_back_signature_and_reject_does_not_sign(self):
        approval=submit(self.doc,self.owner,{'approver':self.approver.pk})
        self.client.force_authenticate(self.approver)
        payload={'decision':'approved','comment':'a'*2001,'seal':str(self.seals[self.approver.pk].pk),'confirmed':True,'placement':{'page':1,'x':.2,'y':.3,'width':.2,'height':.08}}
        self.assertEqual(self.client.post(f'/api/v1/approvals/{approval.pk}/decide/',payload,format='json').status_code,400)
        self.assertFalse(ApprovalSignature.objects.exists())
        payload.update(decision='rejected',comment='补充依据')
        self.assertEqual(self.client.post(f'/api/v1/approvals/{approval.pk}/decide/',payload,format='json').status_code,200)
        self.assertFalse(ApprovalSignature.objects.exists())
    def test_default_signature_selection_is_private_and_document_version_preview_is_authorized(self):
        self.client.force_authenticate(self.approver)
        self.assertEqual(self.client.post('/api/v1/seals/default/',{'seal':str(self.seals[self.checker.pk].pk)},format='json').status_code,400)
        self.assertEqual(self.client.post('/api/v1/seals/default/',{'seal':str(self.seals[self.approver.pk].pk)},format='json').status_code,200)
        self.assertEqual(self.client.get(self.url+f'versions/{self.version.pk}/preview/').status_code,404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(self.url+f'versions/{self.version.pk}/preview/').status_code,200)
        self.assertEqual(self.client.get(self.url+f'versions/{self.version.pk}/preview/pages/1/').status_code,200)
    def test_confirmed_signature_can_be_modified_before_approval_with_audit(self):
        from apps.audit.models import AuditEvent
        approval=submit(self.doc,self.owner,{'approver':self.approver.pk})
        self.client.force_authenticate(self.approver)
        original={'page':1,'x':.2,'y':.3,'width':.2,'height':.08}
        body={'seal':str(self.seals[self.approver.pk].pk),'confirmed':True,'placement':original}
        first=self.client.post(f'/api/v1/approvals/{approval.pk}/sign/',body,format='json')
        self.assertEqual(first.status_code,200)
        self.assertTrue(first.data['can_modify_signature'])
        body['placement']={**original,'x':.5}
        changed=self.client.post(f'/api/v1/approvals/{approval.pk}/sign/',body,format='json')
        self.assertEqual(changed.status_code,200,changed.data)
        self.assertEqual(ApprovalSignature.objects.filter(task__approval=approval).count(),1)
        self.assertEqual(changed.data['tasks'][0]['signature_placement']['x'],.5)
        audit=AuditEvent.objects.get(action='approval.signature_modify')
        self.assertEqual(audit.detail['previous']['placement'],original)
        approved=self.client.post(f'/api/v1/approvals/{approval.pk}/decide/',{'decision':'approved','comment':'通过'},format='json')
        self.assertEqual(approved.status_code,200)
        self.assertFalse(approved.data['can_modify_signature'])
        self.assertEqual(self.client.post(f'/api/v1/approvals/{approval.pk}/sign/',body,format='json').status_code,400)
        self.assertEqual(ApprovalSignature.objects.get(task__approval=approval).placement['x'],.5)
    def test_signature_is_locked_immediately_when_flowable_decision_is_queued(self):
        approval=submit(self.doc,self.owner,{'approver':self.approver.pk})
        self.assertEqual(self.sign(approval,self.approver).status_code,200)
        approval.backend='flowable';approval.engine_instance_id='synthetic-test';approval.save(update_fields=['backend','engine_instance_id'])
        response=self.client.post(f'/api/v1/approvals/{approval.pk}/decide/',{'decision':'approved','comment':'通过'},format='json')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data['sync_status'],'queued')
        self.assertFalse(response.data['can_modify_signature'])
        self.assertEqual(self.sign(approval,self.approver).status_code,400)
    def test_each_role_has_date_immediately_on_confirm_and_in_pdf_record_sheet(self):
        from django.utils import timezone
        approval=submit(self.doc,self.owner,{'checker':self.checker.pk,'auditor':self.auditor.pk,'approver':self.approver.pk})
        today=timezone.localdate().isoformat()
        for user in [self.checker,self.auditor,self.approver]:
            response=self.sign(approval,user);self.assertEqual(response.status_code,200,response.data)
            task=next(t for t in response.data['tasks'] if t['reviewer']==user.pk)
            self.assertEqual(task['decision'],'pending');self.assertEqual(task['signature_date'],today)
            with self.captureOnCommitCallbacks(execute=True):decide(approval,user,'approved','通过')
        artifact=SealedArtifact.objects.filter(approval=approval).first();self.assertIsNotNone(artifact)
        with open_object(artifact.object_key) as stream:pdf=PdfReader(BytesIO(stream.read()))
        self.assertGreaterEqual(pdf.pages[-1].extract_text().count(today),3)

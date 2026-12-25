from django.core.files.uploadedfile import SimpleUploadedFile
from apps.documents.services import upload_version
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
import socketserver
import threading
import smtplib

from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient
from apps.documents.models import Project,Document
from apps.workflows.services import submit,decide
from apps.workflows.dispatch import dispatch
from apps.workflows.client import FlowableUnavailable
from apps.users.directory import DirectoryClient
from .models import MailConfiguration,MailNotification,DirectoryConfiguration
from .mail import notify_transition,process_one,smtp_send,DeliveryUncertain,cipher,fingerprint


class MailTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.owner=User.objects.create_user('author',email='author@example.test')
        self.reviewer=User.objects.create_user('checker',email='checker@example.test')
        self.approver=User.objects.create_user('approver',email='approver@example.test')
        self.admin=User.objects.create_superuser('admin',email='admin@example.test')
        self.client=APIClient();self.client.force_authenticate(self.admin)
        self.config=MailConfiguration.objects.create(enabled=True,host='smtp.example.test',port=25,security='none',authentication=False,from_email='edms@example.test',base_url='http://edms.example.test',verified_at=timezone.now())
        project=Project.objects.create(code='MAIL',name='邮件项目')
        self.doc=Document.objects.create(project=project,code='MAIL-0001',title='邮件测试',owner=self.owner)
        upload_version(self.doc,self.owner,SimpleUploadedFile('test.txt',b'Workflow test'))
    def start(self): return submit(self.doc,self.owner,{'checker':self.reviewer.pk,'approver':self.approver.pk})
    def notice(self): return MailNotification.objects.first()
    def test_staff_only_configuration_records_and_retry(self):
        self.client.force_authenticate(self.owner)
        for url in ['configuration/','notifications/']:
            self.assertEqual(self.client.get('/api/v1/system/mail/'+url).status_code,403)
        self.assertEqual(self.client.post('/api/v1/system/mail/test/',{},format='json').status_code,403)
        self.assertEqual(self.client.post('/api/v1/system/mail/notifications/1/retry/').status_code,403)
    def test_encrypted_write_only_password_and_test_gate(self):
        self.config.enabled=False;self.config.save()
        response=self.client.patch('/api/v1/system/mail/configuration/',{'password':'smtp-test-secret','authentication':True,'username':'service'},format='json')
        self.assertEqual(response.status_code,200,response.data);self.assertNotIn('password',response.data)
        self.config.refresh_from_db();self.assertNotIn('smtp-test-secret',self.config.password_encrypted)
        self.assertEqual(cipher().decrypt(self.config.password_encrypted.encode()),b'smtp-test-secret')
        self.assertEqual(self.client.patch('/api/v1/system/mail/configuration/',{'enabled':True},format='json').status_code,400)
        self.assertEqual(self.client.post('/api/v1/system/mail/test/',{'email':'test@example.test'},format='json').status_code,202)
        with patch('apps.system.mail.smtp_send'): process_one()
        self.assertEqual(self.client.patch('/api/v1/system/mail/configuration/',{'enabled':True},format='json').status_code,200)
    def test_config_change_invalidates_old_test_and_cannot_enable(self):
        self.config.enabled=False;self.config.save()
        self.client.post('/api/v1/system/mail/test/',{'email':'test@example.test'},format='json')
        self.client.patch('/api/v1/system/mail/configuration/',{'host':'other.example.test'},format='json')
        with patch('apps.system.mail.smtp_send') as sender: process_one();sender.assert_not_called()
        self.assertEqual(self.notice().status,'skipped')
        self.assertEqual(self.client.patch('/api/v1/system/mail/configuration/',{'enabled':True},format='json').status_code,400)
    def test_invalid_configuration_and_test_recipient(self):
        for values in [{'host':'smtp://host'},{'port':0},{'base_url':'https://user:secret@example.test/#/x'},{'from_name':'Bad\nHeader'}]:
            self.assertEqual(self.client.patch('/api/v1/system/mail/configuration/',values,format='json').status_code,400)
        self.assertEqual(self.client.post('/api/v1/system/mail/test/',{'email':'bad'},format='json').status_code,400)
    def test_optional_steps_and_outbox_dedup(self):
        approval=submit(self.doc,self.owner,{'approver':self.approver.pk})
        notify_transition(approval);notify_transition(approval)
        self.assertEqual(MailNotification.objects.count(),1)
        row=self.notice();self.assertEqual(row.recipient,self.approver);self.assertIn('待批准',row.subject)
        self.assertIn('A1',row.body);self.assertIn('http://edms.example.test/#/approvals',row.body)
    def test_approval_progress_and_completion_notify_submitter(self):
        approval=self.start();self.assertEqual(self.notice().recipient,self.reviewer)
        decide(approval,self.reviewer,'approved','通过')
        self.assertEqual(self.notice().recipient,self.approver)
        decide(approval,self.approver,'approved','通过')
        row=self.notice();self.assertEqual(row.kind,'approved');self.assertEqual(row.recipient,self.owner)
        self.assertEqual(MailNotification.objects.count(),3)
    def test_reject_notify_actual_submitter_and_resubmit(self):
        approval=self.start();decide(approval,self.reviewer,'rejected','补充图纸')
        row=self.notice();self.assertEqual(row.recipient,self.owner);self.assertIn('补充图纸',row.body);self.assertIn('校核',row.body)
        again=self.start();self.assertNotEqual(again.pk,approval.pk);self.assertEqual(MailNotification.objects.count(),3)
    def test_outbox_rolled_back_with_business_transaction(self):
        with transaction.atomic():
            self.start();transaction.set_rollback(True)
        self.assertEqual(MailNotification.objects.count(),0)
    @override_settings(WORKFLOW_BACKEND='flowable')
    def test_flowable_sends_only_after_ack_and_not_on_replay(self):
        approval=self.start();command=approval.commands.get()
        self.assertEqual(MailNotification.objects.count(),0)
        with patch('apps.workflows.dispatch.FlowableClient.execute',side_effect=FlowableUnavailable()):dispatch(command.pk)
        self.assertEqual(MailNotification.objects.count(),0)
        with patch('apps.workflows.dispatch.FlowableClient.execute',return_value={'process_id':'mail-engine','state':'pending'}):
            dispatch(command.pk);dispatch(command.pk)
        self.assertEqual(MailNotification.objects.count(),1)
        approval.refresh_from_db();decide(approval,self.reviewer,'rejected','引擎退回')
        self.assertEqual(MailNotification.objects.count(),1)
        command=approval.commands.exclude(status='done').get()
        with patch('apps.workflows.dispatch.FlowableClient.execute',return_value={'process_id':'mail-engine','state':'rejected'}):dispatch(command.pk)
        self.assertEqual(self.notice().kind,'rejected');self.assertIn('引擎退回',self.notice().body)
    def test_disabled_feature_does_not_backfill(self):
        self.config.enabled=False;self.config.save();approval=self.start()
        self.assertEqual(MailNotification.objects.count(),0)
        self.config.enabled=True;self.config.save();decide(approval,self.reviewer,'approved','')
        self.assertEqual(MailNotification.objects.count(),1);self.assertEqual(self.notice().recipient,self.approver)
    def test_each_step_has_separate_notification_key(self):
        approval=self.start()
        decide(approval,self.reviewer,'approved','')
        self.assertEqual(MailNotification.objects.count(),2)
    def test_missing_email_or_inactive_user_skips_without_smtp(self):
        self.start();self.reviewer.email='';self.reviewer.save()
        with patch('apps.system.mail.smtp_send') as sender: process_one();sender.assert_not_called()
        self.assertEqual(self.notice().status,'skipped')
    def test_delivery_uses_latest_synced_mail_and_skips_obsolete_pending(self):
        approval=self.start();first=self.notice()
        self.reviewer.email='new@example.test';self.reviewer.save()
        with patch('apps.system.mail.smtp_send') as sender:
            process_one();self.assertEqual(sender.call_args.args[2],'new@example.test')
        decide(approval,self.reviewer,'approved','');next_row=self.notice()
        decide(approval,self.approver,'approved','')
        with patch('apps.system.mail.smtp_send') as sender: process_one(next_row.pk);sender.assert_not_called()
        next_row.refresh_from_db();self.assertEqual(next_row.status,'skipped')
    def test_transient_failures_retry_1_5_15_then_stop(self):
        self.start();row=self.notice()
        with patch('apps.system.mail.smtp_send',side_effect=OSError('do-not-leak-secret')):
            for attempt,minutes in enumerate([1,5,15,None],1):
                now=timezone.now();process_one();row.refresh_from_db()
                self.assertNotIn('do-not-leak-secret',row.last_error);self.assertEqual(row.attempts,attempt)
                if minutes:
                    self.assertEqual(row.status,'queued');self.assertAlmostEqual((row.next_retry_at-now).total_seconds(),minutes*60,delta=3)
                    MailNotification.objects.filter(pk=row.pk).update(next_retry_at=timezone.now())
                else:self.assertEqual(row.status,'failed')
    def test_uncertain_delivery_not_automatically_retried_and_manual_retry_audited(self):
        self.start();row=self.notice()
        with patch('apps.system.mail.smtp_send',side_effect=DeliveryUncertain()):process_one()
        row.refresh_from_db();self.assertEqual(row.status,'uncertain');self.assertFalse(process_one())
        response=self.client.post(f'/api/v1/system/mail/notifications/{row.pk}/retry/')
        self.assertEqual(response.status_code,200)
        with patch('apps.system.mail.smtp_send'):process_one()
        row.refresh_from_db();self.assertEqual(row.status,'sent');self.assertEqual(row.attempts,2)
        self.assertEqual(self.client.post(f'/api/v1/system/mail/notifications/{row.pk}/retry/').status_code,400)
        from apps.audit.models import AuditEvent
        self.assertTrue(AuditEvent.objects.filter(action='mail.retry_requested').exists())
    def test_stale_sending_becomes_uncertain(self):
        self.start();row=self.notice();MailNotification.objects.filter(pk=row.pk).update(status='sending',updated_at=timezone.now()-timedelta(minutes=6))
        self.assertFalse(process_one());row.refresh_from_db();self.assertEqual(row.status,'uncertain')
    def test_permanent_auth_failure_not_retried(self):
        self.start()
        with patch('apps.system.mail.smtp_send',side_effect=smtplib.SMTPAuthenticationError(535,b'secret')):process_one()
        self.assertEqual(self.notice().status,'failed')
    def test_new_local_email_required_existing_user_untouched(self):
        url='/api/v1/users/'
        data={'username':'newlocal','password':'StrongLocalPassword!239'}
        self.assertEqual(self.client.post(url,data,format='json').status_code,400)
        self.assertEqual(self.client.post(url,{**data,'email':'bad'},format='json').status_code,400)
        self.assertEqual(self.client.post(url,{**data,'email':'new@example.test'},format='json').status_code,201)
        old=get_user_model().objects.create_user('oldlocal')
        self.assertEqual(self.client.patch(f'{url}{old.pk}/',{'first_name':'已有用户'},format='json').status_code,200)
        old.refresh_from_db();self.assertEqual(old.email,'')
    def test_ad_mail_mapping(self):
        DirectoryConfiguration.objects.create(email_attribute='customMail')
        entry=SimpleNamespace(entry_attributes_as_dict={'objectGUID':['guid'],'sAMAccountName':['aduser'],'customMail':['ad@example.test']},entry_raw_attributes={},entry_dn='CN=user')
        self.assertEqual(DirectoryClient.person(entry,'customMail').email,'ad@example.test')
        self.assertEqual(self.client.patch('/api/v1/integrations/directory/',{'email_attribute':'bad)(*'},format='json').status_code,400)
    def test_smtp_acceptance_over_real_local_socket(self):
        captured=[]
        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.wfile.write(b'220 local SMTP\r\n')
                while True:
                    line=self.rfile.readline()
                    if not line:return
                    verb=line.split(b' ',1)[0].strip().upper()
                    if verb==b'DATA':
                        self.wfile.write(b'354 send data\r\n');parts=[]
                        while True:
                            data=self.rfile.readline()
                            if data in [b'.\r\n',b'']:break
                            parts.append(data)
                        captured.append(b''.join(parts));self.wfile.write(b'250 accepted\r\n')
                    elif verb==b'QUIT':self.wfile.write(b'221 bye\r\n');return
                    else:self.wfile.write(b'250 OK\r\n')
        server=socketserver.TCPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            self.start();self.config.host='127.0.0.1';self.config.port=server.server_address[1]
            row=self.notice();smtp_send(self.config,row,'checker@example.test')
            from email import policy
            from email.parser import BytesParser
            message=BytesParser(policy=policy.default).parsebytes(captured[0])
            self.assertIn('待校核',message['Subject']);self.assertIn('MAIL-0001',message.get_content())
            self.assertEqual(message['To'],'checker@example.test');self.assertFalse(message.is_multipart())
        finally:server.shutdown();server.server_close();thread.join(timeout=2)

    def test_inactive_recipient_and_disabled_queue_skip(self):
        self.start();self.reviewer.is_active=False;self.reviewer.save()
        with patch('apps.system.mail.smtp_send') as sender: process_one();sender.assert_not_called()
        self.assertEqual(self.notice().status,'skipped')
        self.notice().delete();self.reviewer.is_active=True;self.reviewer.save()
        approval=self.doc.approvals.first();notify_transition(approval)
        self.config.enabled=False;self.config.save()
        with patch('apps.system.mail.smtp_send') as sender:process_one();sender.assert_not_called()
        self.assertEqual(self.notice().status,'skipped')
    def test_return_notice_targets_revision_submitter_not_owner(self):
        from apps.documents.models import DocumentGrant
        actor=get_user_model().objects.create_user('revision-author',email='revision@example.test')
        DocumentGrant.objects.create(document=self.doc,user=actor,permissions=['upgrade'])
        approval=submit(self.doc,actor,{'approver':self.approver.pk})
        decide(approval,self.approver,'rejected','退回修订人')
        self.assertEqual(self.notice().recipient,actor)
    def test_starttls_login_and_ambiguous_data(self):
        self.start();config=self.config;config.security='starttls';config.authentication=True
        config.username='test-service';config.password_encrypted=cipher().encrypt(b'smtp-password').decode()
        smtp=MagicMock();smtp.mail.return_value=(250,b'OK');smtp.rcpt.return_value=(250,b'OK');smtp.data.return_value=(250,b'OK')
        with patch('apps.system.mail.smtplib.SMTP',return_value=smtp):smtp_send(config,self.notice(),'test@example.test')
        smtp.starttls.assert_called_once();smtp.login.assert_called_once_with('test-service','smtp-password')
        smtp.data.side_effect=TimeoutError()
        with patch('apps.system.mail.smtplib.SMTP',return_value=smtp):
            with self.assertRaises(DeliveryUncertain):smtp_send(config,self.notice(),'test@example.test')
    def test_smtp_ssl_and_known_rejection(self):
        from .mail import PermanentFailure
        self.start();config=self.config;config.security='ssl'
        smtp=MagicMock();smtp.mail.return_value=(550,b'No');smtp.rcpt.return_value=(250,b'OK')
        with patch('apps.system.mail.smtplib.SMTP_SSL',return_value=smtp):
            with self.assertRaises(PermanentFailure):smtp_send(config,self.notice(),'test@example.test')
        smtp.rcpt.assert_not_called()

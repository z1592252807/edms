from django.core.files.uploadedfile import SimpleUploadedFile
from apps.documents.services import upload_version
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from apps.documents.models import Project, Document
from apps.workflows.services import submit,decide,cancel
from apps.workflows.dispatch import dispatch
from apps.workflows.models import WorkflowCommand
from apps.workflows.client import FlowableUnavailable
from rest_framework.exceptions import ValidationError

@override_settings(WORKFLOW_BACKEND='flowable')
class FlowableCommandTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user('owner')
        self.reviewer=get_user_model().objects.create_user('reviewer')
        self.doc=Document.objects.create(project=Project.objects.get_or_create(code='FLOW',defaults={'name':'流程测试'})[0],code='FLOW-001',title='测试流程',owner=self.owner)
        upload_version(self.doc,self.owner,SimpleUploadedFile('test.txt',b'Workflow test'))
    def start(self):
        approval=submit(self.doc,self.owner,[self.reviewer.pk]);command=approval.commands.get()
        with patch('apps.workflows.dispatch.FlowableClient.execute',return_value={'process_id':'engine-1','state':'pending'}):self.assertTrue(dispatch(command.pk))
        approval.refresh_from_db();return approval
    def test_start_is_durable_and_no_local_approval_before_engine_ack(self):
        approval=submit(self.doc,self.owner,[self.reviewer.pk]);self.assertEqual(approval.sync_status,'queued')
        self.doc.refresh_from_db();self.assertEqual(self.doc.status,'in_review');self.assertEqual(approval.commands.count(),1)
        with self.assertRaises(ValidationError):decide(approval,self.reviewer,'approved','ok')
    def test_start_retry_is_same_command_and_done_is_not_resent(self):
        approval=submit(self.doc,self.owner,[self.reviewer.pk]);command=approval.commands.get()
        with patch('apps.workflows.dispatch.FlowableClient.execute',side_effect=FlowableUnavailable()):self.assertFalse(dispatch(command.pk))
        command.refresh_from_db();self.assertEqual(command.status,'failed')
        with patch('apps.workflows.dispatch.FlowableClient.execute',return_value={'process_id':'engine-1','state':'pending'}) as execute:
            self.assertTrue(dispatch(command.pk));self.assertTrue(dispatch(command.pk));self.assertEqual(execute.call_count,1)
    def test_decision_waits_for_confirmation_and_cannot_duplicate(self):
        approval=self.start();decide(approval,self.reviewer,'approved','checked')
        task=approval.tasks.get();self.assertEqual(task.decision,'pending')
        with self.assertRaises(ValidationError):decide(approval,self.reviewer,'approved','again')
        command=approval.commands.exclude(status='done').get()
        with patch('apps.workflows.dispatch.FlowableClient.execute',return_value={'process_id':'engine-1','state':'approved'}):dispatch(command.pk)
        self.doc.refresh_from_db();self.assertEqual(self.doc.status,'approved');task.refresh_from_db();self.assertEqual(task.decision,'approved')
    def test_wrong_response_does_not_advance_state(self):
        approval=self.start();decide(approval,self.reviewer,'approved','checked');command=approval.commands.exclude(status='done').get()
        with patch('apps.workflows.dispatch.FlowableClient.execute',return_value={'process_id':'different-instance','state':'approved'}):self.assertFalse(dispatch(command.pk))
        self.doc.refresh_from_db();self.assertEqual(self.doc.status,'in_review');self.assertEqual(approval.tasks.get().decision,'pending')
    def test_rejection_is_applied_only_after_engine_ack(self):
        approval=self.start();decide(approval,self.reviewer,'rejected','需要修改');command=approval.commands.exclude(status='done').get()
        with patch('apps.workflows.dispatch.FlowableClient.execute',return_value={'process_id':'engine-1','state':'rejected'}):dispatch(command.pk)
        self.doc.refresh_from_db();self.assertEqual(self.doc.status,'draft');approval.refresh_from_db();self.assertEqual(approval.state,'rejected')
    def test_cancel_waits_for_remote_confirmation(self):
        approval=self.start();cancel(approval,self.owner);self.doc.refresh_from_db();self.assertEqual(self.doc.status,'in_review')
        command=approval.commands.exclude(status='done').get()
        with patch('apps.workflows.dispatch.FlowableClient.execute',return_value={'process_id':'engine-1','state':'cancelled'}):dispatch(command.pk)
        self.doc.refresh_from_db();self.assertEqual(self.doc.status,'draft')


    def test_submitter_can_withdraw_before_first_step_is_handled(self):
        approval=self.start()
        from apps.workflows.services import can_withdraw
        self.assertTrue(can_withdraw(approval,self.owner))
        self.assertFalse(can_withdraw(approval,self.reviewer))
        task=approval.tasks.first()
        task.decision='approved'
        task.save()
        self.assertFalse(can_withdraw(approval,self.owner))
        from rest_framework.exceptions import PermissionDenied
        with self.assertRaises(PermissionDenied):
            cancel(approval,self.owner)

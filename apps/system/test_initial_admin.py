from pathlib import Path
import importlib.util,os
from unittest.mock import patch
from django.test import TestCase
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

class InitialAdminTests(TestCase):
    def setUp(self):
        script=Path(settings.BASE_DIR)/'deploy/setup.py'
        if not script.exists():script=Path(settings.BASE_DIR)/'src/v2/deploy/setup.py'
        spec=importlib.util.spec_from_file_location('initial_admin_setup',script)
        self.setup=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.setup)
        self.env=patch.dict(os.environ,{'EDMS_ADMIN_USERNAME':'admin','EDMS_ADMIN_EMAIL':'admin@example.test','EDMS_ADMIN_PASSWORD':'SyntheticOnly!2026'})
        self.env.start()
    def tearDown(self):self.env.stop()
    def test_admin_created_with_email_and_hashed_password(self):
        self.setup.ensure_admin();user=get_user_model().objects.get(username='admin')
        self.assertTrue(user.is_staff and user.is_superuser and user.is_active)
        self.assertEqual(user.email,'admin@example.test');self.assertTrue(user.check_password('SyntheticOnly!2026'))
        self.assertNotEqual(user.password,'SyntheticOnly!2026')
    def test_restart_does_not_reset_existing_admin_password_or_email(self):
        user=get_user_model().objects.create_superuser('admin',email='previous@example.test',password='PreviousSecret!2026')
        self.setup.ensure_admin();user.refresh_from_db()
        self.assertTrue(user.check_password('PreviousSecret!2026'));self.assertEqual(user.email,'previous@example.test')
    def test_existing_normal_account_is_not_silently_promoted(self):
        user=get_user_model().objects.create_user('admin',password='PreviousSecret!2026')
        with self.assertRaises(RuntimeError):self.setup.ensure_admin()
        user.refresh_from_db();self.assertFalse(user.is_staff);self.assertTrue(user.check_password('PreviousSecret!2026'))
    def test_invalid_email_does_not_create_account(self):
        with patch.dict(os.environ,{'EDMS_ADMIN_EMAIL':'invalid'}):
            with self.assertRaises(ValidationError):self.setup.ensure_admin()
        self.assertFalse(get_user_model().objects.filter(username='admin').exists())

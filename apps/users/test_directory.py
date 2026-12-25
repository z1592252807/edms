from unittest.mock import patch,MagicMock
from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model,authenticate
from rest_framework.test import APIClient
from apps.system.models import DirectoryConfiguration
from apps.system.directory_config import cipher
from apps.users.directory import DirectoryPerson,DirectoryClient,DirectoryUnavailable
from apps.users.backends import sync_person
from apps.organizations.models import Department

class DirectoryTests(TestCase):
    def setUp(self):
        self.admin=get_user_model().objects.create_superuser('root',password='TestingPassword!234')
        self.client=APIClient();self.client.force_authenticate(self.admin)
        self.config=DirectoryConfiguration.objects.create(enabled=True,server_uri='ldaps://dc.corp.local',search_base='DC=corp,DC=local',bind_dn='reader@corp.local',password_encrypted=cipher().encrypt(b'testing-secret').decode())
        self.person=DirectoryPerson('stable-guid','engineer','engineer@corp.local','工程师','RD',True,'CN=engineer,DC=corp,DC=local')
    def test_password_is_encrypted_and_never_returned(self):
        response=self.client.patch('/api/v1/integrations/directory/',{'password':'NewTestingSecret!'},format='json')
        self.assertEqual(response.status_code,200,response.data);self.assertNotIn('password',response.data)
        self.config.refresh_from_db();self.assertNotIn('NewTestingSecret',self.config.password_encrypted)
        self.assertEqual(cipher().decrypt(self.config.password_encrypted.encode()),b'NewTestingSecret!')
    def test_normal_user_cannot_read_or_write_directory_configuration(self):
        user=get_user_model().objects.create_user('ordinary',password='TestingPassword!234');self.client.force_authenticate(user)
        self.assertEqual(self.client.get('/api/v1/integrations/directory/').status_code,403)
        self.assertEqual(self.client.patch('/api/v1/integrations/directory/',{},format='json').status_code,403)
    def test_plain_ldap_without_starttls_can_be_saved_and_used(self):
        response=self.client.patch('/api/v1/integrations/directory/',{'server_uri':'ldap://192.168.1.10:389','start_tls':False},format='json')
        self.assertEqual(response.status_code,200,response.data)
        # A leftover CA path from a former encrypted setup must not affect plain LDAP.
        self.config.refresh_from_db();self.config.ca_cert_file='/missing/old-ca.pem';self.config.save()
        with patch('apps.users.directory.Tls') as tls:
            client=DirectoryClient()
        tls.assert_not_called()
        self.assertFalse(client.server.ssl);self.assertEqual(client.server.port,389)
        connection=MagicMock();connection.open.return_value=True;connection.bind.return_value=True
        with patch('apps.users.directory.Connection',return_value=connection):
            self.assertIs(client.service(),connection)
        connection.start_tls.assert_not_called();connection.bind.assert_called_once()

    def test_starttls_connects_before_binding_and_checks_certificates(self):
        self.config.server_uri='ldap://dc.corp.local:389';self.config.start_tls=True;self.config.save()
        client=DirectoryClient()
        import ssl
        self.assertEqual(client.server.tls.validate,ssl.CERT_REQUIRED)
        connection=MagicMock();connection.open.return_value=True;connection.start_tls.return_value=True;connection.bind.return_value=True
        with patch('apps.users.directory.Connection',return_value=connection):
            self.assertIs(client.service(),connection)
        calls=[call[0] for call in connection.method_calls]
        self.assertLess(calls.index('start_tls'),calls.index('bind'))

    def test_failed_starttls_does_not_fallback_to_plain_bind(self):
        self.config.server_uri='ldap://dc.corp.local:389';self.config.start_tls=True;self.config.save()
        client=DirectoryClient();connection=MagicMock()
        connection.open.return_value=True;connection.start_tls.return_value=False
        with patch('apps.users.directory.Connection',return_value=connection):
            with self.assertRaises(DirectoryUnavailable):client.service()
        connection.bind.assert_not_called()
        connection.unbind.assert_called_once()

    def test_ldaps_keeps_tls_when_starttls_switch_is_off_or_on(self):
        import ssl
        for switch in [False,True]:
            with self.subTest(start_tls=switch):
                self.config.start_tls=switch;self.config.save()
                client=DirectoryClient()
                self.assertTrue(client.server.ssl);self.assertEqual(client.server.port,636)
                self.assertEqual(client.server.tls.validate,ssl.CERT_REQUIRED)
                connection=MagicMock();connection.open.return_value=True;connection.bind.return_value=True
                with patch('apps.users.directory.Connection',return_value=connection):
                    self.assertIs(client.service(),connection)
                connection.start_tls.assert_not_called()

    def test_plain_ldap_can_authenticate_a_directory_user(self):
        self.config.server_uri='ldap://192.168.1.10:389';self.config.start_tls=False;self.config.save()
        client=DirectoryClient();search=MagicMock();search.result={'result':0};entry=MagicMock();search.entries=[entry]
        with patch.object(client,'service',return_value=search),patch.object(client,'person',return_value=self.person),patch.object(client,'connection',return_value=MagicMock()) as bind:
            self.assertEqual(client.authenticate('engineer','user-secret'),self.person)
        bind.assert_called_once_with(self.person.dn,'user-secret')

    def test_plain_ldap_can_sync_directory_accounts(self):
        self.config.server_uri='ldap://192.168.1.10:389';self.config.start_tls=False;self.config.save()
        client=DirectoryClient();service=MagicMock();service.result={'result':0}
        service.extend.standard.paged_search.return_value=[{'type':'searchResEntry','dn':self.person.dn,'attributes':{'objectGUID':'stable-guid','sAMAccountName':'engineer','mail':'engineer@corp.local','displayName':'工程师','userAccountControl':0}}]
        with patch.object(client,'service',return_value=service):people=client.all_people()
        self.assertEqual(len(people),1);self.assertEqual(people[0].username,'engineer')
        service.unbind.assert_called_once()

    def test_explicit_local_login_survives_directory_outage(self):
        with patch('apps.users.backends.DirectoryClient',side_effect=DirectoryUnavailable()):
            user=authenticate(username='root',password='TestingPassword!234',auth_source='local')
        self.assertEqual(user,self.admin)
    def test_directory_identity_does_not_overwrite_same_named_local_account(self):
        local=get_user_model().objects.create_user('engineer',password='TestingPassword!234',is_staff=True)
        Department.objects.create(code='RD',name='研发')
        with patch('apps.users.backends.DirectoryClient.authenticate',return_value=self.person):
            user=authenticate(username='engineer',password='AD-secret',auth_source='ldap')
        self.assertEqual(user.username,'ad.engineer');self.assertFalse(user.is_staff);self.assertFalse(user.has_usable_password())
        self.assertEqual(user.department.code,'RD');local.refresh_from_db();self.assertTrue(local.check_password('TestingPassword!234'))
    def test_directory_password_cannot_be_set_or_reset_locally(self):
        user=sync_person(self.person);self.client.force_authenticate(user)
        self.assertEqual(self.client.post('/api/v1/auth/password/',{'old_password':'x','new_password':'TestingPassword!234'},format='json').status_code,400)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f'/api/v1/users/{user.pk}/reset_password/',{'password':'TestingPassword!234'},format='json').status_code,400)
    def test_disabled_directory_account_becomes_inactive(self):
        user=sync_person(self.person)
        from dataclasses import replace
        disabled=replace(self.person,enabled=False)
        with patch('apps.users.backends.DirectoryClient.authenticate',return_value=disabled):
            self.assertIsNone(authenticate(username='engineer',password='AD-secret',auth_source='ldap'))
        user.refresh_from_db();self.assertFalse(user.is_active)
    def test_guid_preserves_identity_on_directory_rename(self):
        from dataclasses import replace
        first=sync_person(self.person);second=sync_person(replace(self.person,username='renamed'))
        self.assertEqual(first.pk,second.pk);self.assertEqual(second.username,'ad.renamed')
    def test_filter_values_are_escaped(self):
        client=DirectoryClient();service=MagicMock();service.result={'result':0};service.entries=[]
        with patch.object(client,'service',return_value=service): client.authenticate('*)(objectClass=*)','secret')
        query=service.search.call_args.args[1]
        self.assertIn(chr(92)+'2a'+chr(92)+'29'+chr(92)+'28objectClass='+chr(92)+'2a'+chr(92)+'29',query)
    def test_disabled_integration_does_not_fallback_to_local_in_ldap_mode(self):
        self.config.enabled=False;self.config.save()
        self.assertIsNone(authenticate(username='root',password='TestingPassword!234',auth_source='ldap'))

    def test_local_login_remains_available_if_directory_secret_cannot_decrypt(self):
        self.config.password_encrypted='invalid-encrypted-value';self.config.save()
        client=APIClient()
        self.assertEqual(client.get('/api/v1/auth/csrf/').status_code,200)
        response=client.post('/api/v1/auth/login/',{'username':'root','password':'TestingPassword!234','auth_source':'local'},format='json')
        self.assertEqual(response.status_code,200)

    def test_directory_session_revoked_when_integration_disabled(self):
        from apps.users.backends import LDAPBackend
        user=sync_person(self.person);self.assertIsNotNone(LDAPBackend().get_user(user.pk))
        self.config.enabled=False;self.config.save();self.assertIsNone(LDAPBackend().get_user(user.pk))
    def test_directory_session_requires_reauthentication_after_config_change(self):
        from apps.users.backends import LDAPBackend
        user=sync_person(self.person);self.config.timeout=10;self.config.save()
        self.assertIsNone(LDAPBackend().get_user(user.pk))
    def test_stale_directory_result_cannot_overwrite_new_configuration(self):
        from datetime import timedelta
        with self.assertRaises(DirectoryUnavailable):sync_person(self.person,config_version=self.config.updated_at-timedelta(seconds=1))
        self.assertFalse(get_user_model().objects.filter(auth_source='ldap').exists())

    def test_ambiguous_department_name_does_not_grant_department_access(self):
        from dataclasses import replace
        Department.objects.create(code='D1',name='重复名称')
        Department.objects.create(code='D2',name='重复名称')
        user=sync_person(replace(self.person,department='重复名称'))
        self.assertIsNone(user.department)

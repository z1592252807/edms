from django.contrib.auth import get_user_model
from django.test import TestCase
from django.core.cache import cache
from rest_framework.test import APIClient
from apps.organizations.models import Department

class AuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user=get_user_model().objects.create_user('employee',password='StrongPassword!234')
    def test_login_enforces_csrf_even_for_anonymous_client(self):
        client=APIClient(enforce_csrf_checks=True)
        self.assertEqual(client.post('/api/v1/auth/login/',{'username':'employee','password':'StrongPassword!234'},format='json').status_code,403)
        token=client.get('/api/v1/auth/csrf/').json()['csrfToken']
        response=client.post('/api/v1/auth/login/',{'username':'employee','password':'StrongPassword!234'},format='json',HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code,200)
        self.assertEqual(client.get('/api/v1/auth/me/').data['username'],'employee')
        self.assertEqual(client.post('/api/v1/auth/logout/').status_code,403)
        token=client.get('/api/v1/auth/csrf/').json()['csrfToken']
        self.assertEqual(client.post('/api/v1/auth/logout/',HTTP_X_CSRFTOKEN=token).status_code,200)
    def test_login_rate_limit(self):
        client=APIClient()
        for _ in range(10): self.assertEqual(client.post('/api/v1/auth/login/',{'username':'employee','password':'bad'},format='json').status_code,401)
        self.assertEqual(client.post('/api/v1/auth/login/',{'username':'employee','password':'bad'},format='json').status_code,429)
    def test_disabled_user_denied(self):
        self.user.is_active=False; self.user.save()
        self.assertEqual(APIClient().post('/api/v1/auth/login/',{'username':'employee','password':'StrongPassword!234'},format='json').status_code,401)
    def test_normal_user_cannot_create_users_or_departments(self):
        client=APIClient(); client.force_authenticate(self.user)
        self.assertEqual(client.post('/api/v1/users/',{},format='json').status_code,403)
        self.assertEqual(client.post('/api/v1/departments/',{'name':'非法部门','code':'BAD'},format='json').status_code,403)
    def test_admin_cannot_create_weak_password(self):
        admin=get_user_model().objects.create_superuser('root',password='StrongPassword!234')
        client=APIClient(); client.force_authenticate(admin)
        response=client.post('/api/v1/users/',{'username':'new','password':'123'},format='json')
        self.assertEqual(response.status_code,400)
    def test_department_cycle_rejected(self):
        admin=get_user_model().objects.create_superuser('root',password='StrongPassword!234')
        a=Department.objects.create(name='上级',code='A'); b=Department.objects.create(name='下级',code='B',parent=a)
        client=APIClient(); client.force_authenticate(admin)
        self.assertEqual(client.patch(f'/api/v1/departments/{a.pk}/',{'parent':b.pk},format='json').status_code,400)
    def test_no_self_disable_or_staff_escalation(self):
        admin=get_user_model().objects.create_user('staff',password='StrongPassword!234',is_staff=True)
        client=APIClient(); client.force_authenticate(admin)
        self.assertEqual(client.patch(f'/api/v1/users/{admin.pk}/',{'is_active':False},format='json').status_code,400)
        self.assertEqual(client.patch(f'/api/v1/users/{self.user.pk}/',{'is_staff':True},format='json').status_code,400)

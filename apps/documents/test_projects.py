from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient
from .models import Document, Project


class ProjectArchiveTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('designer')
        self.other=get_user_model().objects.create_user('other')
        self.admin=get_user_model().objects.create_superuser('administrator',password='StrongPassword!2026')
        self.a=Project.objects.create(code='P-ALPHA',name='泵站研发')
        self.b=Project.objects.create(code='P-BETA',name='电机研发')
        self.client=APIClient();self.client.force_authenticate(self.user)
    def create(self,code,project):
        return self.client.post('/api/v1/documents/',{'title':'设计文件','project':project},format='json')
    def test_project_required_and_must_exist(self):
        for body in [{},{'project':None},{'project':999999}]:
            response=self.client.post('/api/v1/documents/',{'code':'X','title':'设计',**body},format='json')
            self.assertEqual(response.status_code,400)
        self.assertEqual(Document.objects.count(),0)
        with self.assertRaises(IntegrityError),transaction.atomic():
            Document.objects.create(code='DB',title='必填约束',owner=self.user)
    def test_search_and_filter_preserve_document_access(self):
        self.assertEqual(self.create('A',self.a.pk).status_code,201)
        self.assertEqual(self.create('B',self.b.pk).status_code,201)
        Document.objects.create(code='SECRET',title='隐藏草稿',project=self.a,owner=self.other)
        result=self.client.get('/api/v1/documents/',{'project':self.a.pk})
        self.assertEqual([d['code'] for d in result.data['results']],['P-ALPHA-0001'])
        self.assertEqual(result.data['results'][0]['project_name'],'泵站研发')
        self.assertEqual(self.client.get('/api/v1/documents/',{'q':'P-BETA'}).data['count'],1)
        self.assertEqual(self.client.get('/api/v1/documents/',{'project':'invalid'}).status_code,400)
    def test_existing_projects_search_and_admin_permissions(self):
        result=self.client.get('/api/v1/projects/',{'q':'泵站'})
        self.assertEqual([p['id'] for p in result.data['results']],[self.a.pk])
        self.assertEqual(self.client.post('/api/v1/projects/',{'code':'P-C','name':'新项目'}).status_code,201)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post('/api/v1/projects/',{'code':'P-D','name':'管理员项目'}).status_code,201)
    def test_project_in_use_cannot_be_deleted_or_reassigned(self):
        doc=self.create('A',self.a.pk).data
        response=self.client.patch('/api/v1/documents/'+doc['id']+'/',{'project':self.b.pk},format='json')
        self.assertEqual(response.status_code,400)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f'/api/v1/projects/{self.a.pk}/').status_code,409)
        self.assertEqual(self.client.delete(f'/api/v1/projects/{self.b.pk}/').status_code,204)
    def test_number_preview_is_not_reserved_and_auto_code_is_allocated(self):
        preview=self.client.get(f'/api/v1/projects/{self.a.pk}/next_code/').data['code']
        self.assertEqual(preview,'P-ALPHA-0001')
        one=self.create('manual-code',self.a.pk)
        two=self.create('manual-code',self.a.pk)
        self.assertEqual(one.data['code'],preview)
        self.assertEqual(two.data['code'],'P-ALPHA-0002')
        self.assertEqual(self.create('manual-code',self.b.pk).data['code'],'P-BETA-0001')
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.patch(f'/api/v1/projects/{self.a.pk}/',{'code':'NEW'},format='json').status_code,400)

from django.contrib import admin
from django.urls import include,path
from rest_framework.routers import DefaultRouter
from apps.users import views as auth
from apps.users.views import UserViewSet
from apps.organizations.api import DepartmentViewSet
from apps.catalogs.api import CatalogViewSet
from apps.tags.api import TagViewSet
from apps.documents.views import DocumentViewSet
from apps.documents.projects import ProjectViewSet
from apps.workflows.views import ApprovalViewSet
from apps.signatures.views import SealViewSet
from apps.audit.views import AuditViewSet
from apps.system.dashboard import dashboard
from apps.system.integrations import directory_configuration,directory_test,directory_ca,directory_sync
router=DefaultRouter()
for prefix,view,base in [('users',UserViewSet,'user'),('departments',DepartmentViewSet,'department'),
 ('projects',ProjectViewSet,'project'),('catalogs',CatalogViewSet,'catalog'),('tags',TagViewSet,'tag'),('documents',DocumentViewSet,'document'),
 ('approvals',ApprovalViewSet,'approval'),('seals',SealViewSet,'seal'),('audit',AuditViewSet,'audit')]:
    router.register(prefix,view,basename=base)
urlpatterns=[
 path('admin/',admin.site.urls),path('api/v1/system/',include('apps.system.urls')),
 path('api/v1/auth/csrf/',auth.csrf),path('api/v1/auth/login/',auth.sign_in),
 path('api/v1/auth/logout/',auth.sign_out),path('api/v1/auth/me/',auth.me),
 path('api/v1/auth/password/',auth.change_password),path('api/v1/directory/',auth.directory),
 path('api/v1/integrations/directory/',directory_configuration),
 path('api/v1/integrations/directory/test/',directory_test),
 path('api/v1/integrations/directory/ca/',directory_ca),
 path('api/v1/integrations/directory/sync/',directory_sync),
 path('api/v1/dashboard/',dashboard),path('api/v1/',include(router.urls)),
]

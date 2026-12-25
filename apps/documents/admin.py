from django.contrib import admin
from .models import Project, Document, DocumentVersion, DocumentGrant

class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

admin.site.register(Project)
admin.site.register(Document, ReadOnlyAdmin)
admin.site.register(DocumentVersion, ReadOnlyAdmin)
admin.site.register(DocumentGrant, ReadOnlyAdmin)

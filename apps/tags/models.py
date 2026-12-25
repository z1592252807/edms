from django.db import models
from django.conf import settings
class Tag(models.Model):
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='created_tags')
    name = models.CharField(max_length=50, unique=True)
    class Meta:
        ordering = ['name']
    def __str__(self): return self.name

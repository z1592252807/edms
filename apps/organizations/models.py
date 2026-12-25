from django.db import models
from django.core.exceptions import ValidationError

class Department(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=50, unique=True)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='children')
    class Meta:
        ordering = ['code']
    def clean(self):
        seen = {self.pk} if self.pk else set()
        node = self.parent
        while node:
            if node.pk in seen:
                raise ValidationError({'parent': '部门层级不能包含循环。'})
            seen.add(node.pk); node = node.parent
    def __str__(self):
        return self.name

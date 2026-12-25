from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User
from django import forms
from django.contrib.auth.forms import AdminUserCreationForm

class LocalUserCreationForm(AdminUserCreationForm):
    email=forms.EmailField(required=True,label="邮箱")
    class Meta(AdminUserCreationForm.Meta):
        model=User
        fields=("username","email")


@admin.register(User)
class EdmsUserAdmin(UserAdmin):
    add_form=LocalUserCreationForm
    fieldsets=UserAdmin.fieldsets+(("组织",{"fields":("department",)}),)
    add_fieldsets=UserAdmin.add_fieldsets+(("组织",{"fields":("email","department",)}),)
    list_display=(*UserAdmin.list_display,'department','auth_source')
    readonly_fields=('auth_source','external_id','directory_synced_at')
    fieldsets=UserAdmin.fieldsets+(("组织与认证",{"fields":("department","auth_source","external_id","directory_synced_at")}),)

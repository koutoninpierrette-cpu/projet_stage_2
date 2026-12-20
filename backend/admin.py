from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
       list_display = ("username", "get_full_name", "email", "role", "email_verified", "is_active")
       list_filter = ("role", "email_verified", "is_active")
       fieldsets = UserAdmin.fieldsets + (("Rôle", {"fields": ("role", "phone", "email_verified")}),)
       add_fieldsets = UserAdmin.add_fieldsets + (("Rôle", {"fields": ("role",)}),)

       def has_delete_permission(self, request, obj=None):
           # MODIFIÉ : la suppression passe par la page « Utilisateurs » de l'application,
           # qui gère les tickets du compte et garde une trace dans le journal.
           return False
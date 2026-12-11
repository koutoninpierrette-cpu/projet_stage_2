from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
       list_display = ("username", "get_full_name", "email", "role", "email_verified", "is_active")
       list_filter = ("role", "email_verified", "is_active")
       fieldsets = UserAdmin.fieldsets + (("Rôle", {"fields": ("role", "phone", "email_verified")}),)
       add_fieldsets = UserAdmin.add_fieldsets + (("Rôle", {"fields": ("role",)}),)

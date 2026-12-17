from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class StaffUserAdmin(UserAdmin):
    list_display = ("email", "username", "role", "is_active")
    list_filter = ("role", "is_active", "centers")
    filter_horizontal = ("groups", "user_permissions", "centers")
    fieldsets = UserAdmin.fieldsets + (("Platform", {"fields": ("role", "centers")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Platform", {"fields": ("email", "role", "centers")}),)

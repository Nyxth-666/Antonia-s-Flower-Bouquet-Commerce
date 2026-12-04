from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from unfold.admin import ModelAdmin
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from .models import Admin, Customer


class StyledUserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm


@admin.register(Customer)
class CustomerAdmin(StyledUserAdmin):
    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_staff=False)


@admin.register(Admin)
class AdminUserAdmin(StyledUserAdmin):
    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_staff=True)
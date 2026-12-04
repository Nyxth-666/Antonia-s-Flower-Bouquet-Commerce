from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline

from .models import (
    AddOn,
    BouquetSize,
    CustomBouquet,
    CustomBouquetAddOn,
    CustomBouquetFlower,
    FlowerOption,
    WrappingOption,
)


@admin.register(BouquetSize)
class BouquetSizeAdmin(ModelAdmin):
    list_display = ("name", "base_price", "is_active")
    list_editable = ("base_price", "is_active")
    search_fields = ("name",)


@admin.register(FlowerOption)
class FlowerOptionAdmin(ModelAdmin):
    list_display = ("flower_type", "price_per_stem", "available")
    list_editable = ("price_per_stem", "available")
    search_fields = ("flower_type__name",)
    autocomplete_fields = ("flower_type",)


@admin.register(WrappingOption)
class WrappingOptionAdmin(ModelAdmin):
    list_display = ("name", "price", "is_active")
    list_editable = ("price", "is_active")
    search_fields = ("name",)


@admin.register(AddOn)
class AddOnAdmin(ModelAdmin):
    list_display = ("name", "price", "is_active")
    list_editable = ("price", "is_active")
    search_fields = ("name",)


class FlowerInline(TabularInline):
    model = CustomBouquetFlower
    extra = 0
    readonly_fields = ("flower", "quantity", "price_per_stem")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class AddOnInline(TabularInline):
    model = CustomBouquetAddOn
    extra = 0
    readonly_fields = ("addon", "price")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(CustomBouquet)
class CustomBouquetAdmin(ModelAdmin):
    list_display = ("id", "name", "user", "size", "total_price", "created_at")
    list_filter = ("size", "created_at")
    search_fields = ("name", "user__email", "user__username")
    list_select_related = ("user", "size")
    inlines = [FlowerInline, AddOnInline]

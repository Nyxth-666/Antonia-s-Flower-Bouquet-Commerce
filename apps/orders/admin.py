from django.contrib import admin, messages
from unfold.admin import ModelAdmin, TabularInline

from .models import Cart, CartItem, CustomCartItem, Order, OrderItem


class OrderItemInline(TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    fields = ("name", "kind", "details", "unit_price", "quantity", "line_total")
    readonly_fields = ("name", "kind", "details", "unit_price", "quantity", "line_total")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(ModelAdmin):
    list_display = (
        "reference",
        "recipient_name",
        "status",
        "payment_status",
        "total",
        "delivery_date",
        "created_at",
    )
    list_filter = ("status", "payment_status", "payment_method", "delivery_date", "created_at")
    search_fields = ("reference", "recipient_name", "email", "phone", "user__email")
    date_hierarchy = "created_at"
    list_select_related = ("user",)
    inlines = [OrderItemInline]
    actions = [
        "mark_confirmed",
        "mark_preparing",
        "mark_out_for_delivery",
        "mark_delivered",
        "mark_paid",
        "cancel_orders",
    ]

    fieldsets = (
        ("Order", {"fields": ("reference", "user", "status", "created_at", "updated_at")}),
        ("Delivery", {"fields": ("recipient_name", "phone", "email", "address", "city", "delivery_date", "delivery_note")}),
        ("Payment", {"fields": ("payment_method", "payment_status", "subtotal", "delivery_fee", "total")}),
    )

    def get_readonly_fields(self, request, obj=None):
        fields = ["reference", "user", "subtotal", "delivery_fee", "total", "created_at", "updated_at"]
        if obj and obj.status == Order.Status.CANCELLED:
            fields.append("status")
        return fields

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.status == Order.Status.CANCELLED:
            obj.restock()

    def _set_status(self, request, queryset, status):
        updated = queryset.exclude(status=Order.Status.CANCELLED).update(status=status)
        self.message_user(request, f"{updated} order(s) updated.", messages.SUCCESS)

    @admin.action(description="Mark selected as confirmed")
    def mark_confirmed(self, request, queryset):
        self._set_status(request, queryset, Order.Status.CONFIRMED)

    @admin.action(description="Mark selected as preparing")
    def mark_preparing(self, request, queryset):
        self._set_status(request, queryset, Order.Status.PREPARING)

    @admin.action(description="Mark selected as out for delivery")
    def mark_out_for_delivery(self, request, queryset):
        self._set_status(request, queryset, Order.Status.OUT_FOR_DELIVERY)

    @admin.action(description="Mark selected as delivered")
    def mark_delivered(self, request, queryset):
        self._set_status(request, queryset, Order.Status.DELIVERED)

    @admin.action(description="Mark selected as paid")
    def mark_paid(self, request, queryset):
        updated = queryset.update(payment_status=Order.PaymentStatus.PAID)
        self.message_user(request, f"{updated} order(s) marked as paid.", messages.SUCCESS)

    @admin.action(description="Cancel selected orders and restock")
    def cancel_orders(self, request, queryset):
        count = 0
        for order in queryset.exclude(status__in=[Order.Status.CANCELLED, Order.Status.DELIVERED]):
            order.status = Order.Status.CANCELLED
            order.save(update_fields=["status", "updated_at"])
            order.restock()
            count += 1
        self.message_user(request, f"{count} order(s) cancelled.", messages.SUCCESS)


class CartItemInline(TabularInline):
    model = CartItem
    extra = 0
    fields = ("bouquet", "quantity", "price", "subtotal")
    readonly_fields = ("subtotal",)
    autocomplete_fields = ("bouquet",)


class CustomCartItemInline(TabularInline):
    model = CustomCartItem
    extra = 0
    fields = ("custom_bouquet", "quantity", "price", "subtotal")
    readonly_fields = ("subtotal",)
    autocomplete_fields = ("custom_bouquet",)


@admin.register(Cart)
class CartAdmin(ModelAdmin):
    list_display = ("id", "user", "item_count", "subtotal", "created_at", "updated_at")
    search_fields = ("user__email", "user__first_name", "user__last_name")
    list_filter = ("created_at", "updated_at")
    readonly_fields = ("created_at", "updated_at", "item_count", "subtotal")
    inlines = [CartItemInline, CustomCartItemInline]
    ordering = ("-updated_at",)


@admin.register(CartItem)
class CartItemAdmin(ModelAdmin):
    list_display = ("id", "cart", "bouquet", "quantity", "price", "subtotal")
    search_fields = ("bouquet__name", "cart__user__email")
    list_filter = ("cart__created_at",)
    readonly_fields = ("subtotal",)
    autocomplete_fields = ("cart", "bouquet")


@admin.register(CustomCartItem)
class CustomCartItemAdmin(ModelAdmin):
    list_display = ("id", "cart", "custom_bouquet", "quantity", "price", "subtotal")
    search_fields = ("custom_bouquet__name", "cart__user__email")
    list_filter = ("cart__created_at",)
    readonly_fields = ("subtotal",)
    autocomplete_fields = ("cart", "custom_bouquet")

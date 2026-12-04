from decimal import Decimal

from django.db import transaction
from django.db.models import F

from apps.accounts.models import CustomerProfile
from apps.catalog.models import Bouquet
from apps.core.models import StoreSettings

from .models import Cart, Order, OrderItem


class CheckoutError(Exception):
    pass


def get_cart(user):
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


def delivery_fee():
    return Decimal(StoreSettings.load().delivery_fee)


def parse_int(value, default, minimum=None, maximum=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    if minimum is not None:
        number = max(number, minimum)
    if maximum is not None:
        number = min(number, maximum)
    return number


def stock_problem(bouquet, quantity):
    if not bouquet.available or bouquet.quantity < 1:
        return f"{bouquet.name} is currently unavailable."
    if quantity > bouquet.quantity:
        return f"Only {bouquet.quantity} of {bouquet.name} left."
    return None


@transaction.atomic
def place_order(user, cleaned):
    cart = Cart.objects.select_for_update().filter(user=user).first()
    if cart is None:
        raise CheckoutError("Your cart is empty.")

    items = list(cart.items.select_related("bouquet"))
    custom_items = list(
        cart.custom_items.select_related(
            "custom_bouquet__size",
            "custom_bouquet__wrapping",
            "custom_bouquet__wrapping_color",
        ).prefetch_related(
            "custom_bouquet__flowers__flower__flower_type",
            "custom_bouquet__addons__addon",
        )
    )

    if not items and not custom_items:
        raise CheckoutError("Your cart is empty.")

    store = StoreSettings.load()
    if store.status != StoreSettings.Status.OPEN:
        raise CheckoutError("The shop is not accepting orders right now.")

    locked = {
        bouquet.pk: bouquet
        for bouquet in Bouquet.objects.select_for_update().filter(
            pk__in=[item.bouquet_id for item in items]
        )
    }

    lines = []
    subtotal = Decimal("0")

    for item in items:
        bouquet = locked.get(item.bouquet_id)
        if bouquet is None:
            raise CheckoutError("An item in your cart is no longer available.")
        problem = stock_problem(bouquet, item.quantity)
        if problem:
            raise CheckoutError(problem)
        lines.append(
            OrderItem(
                kind=OrderItem.Kind.BOUQUET,
                bouquet=bouquet,
                name=bouquet.name,
                details=bouquet.size,
                unit_price=bouquet.price,
                quantity=item.quantity,
            )
        )
        subtotal += bouquet.price * item.quantity

    for item in custom_items:
        custom = item.custom_bouquet
        lines.append(
            OrderItem(
                kind=OrderItem.Kind.CUSTOM,
                custom_bouquet=custom,
                name=custom.name or "Custom bouquet",
                details=custom.describe(),
                unit_price=item.price,
                quantity=item.quantity,
            )
        )
        subtotal += item.price * item.quantity

    minimum = Decimal(store.minimum_order)
    if subtotal < minimum:
        raise CheckoutError(f"The minimum order is ₱{minimum:,.2f}.")

    fee = Decimal(store.delivery_fee)

    order = Order.objects.create(
        user=user,
        subtotal=subtotal,
        delivery_fee=fee,
        total=subtotal + fee,
        **cleaned,
    )

    for line in lines:
        line.order = order
    OrderItem.objects.bulk_create(lines)

    for item in items:
        updated = Bouquet.objects.filter(
            pk=item.bouquet_id,
            quantity__gte=item.quantity,
        ).update(quantity=F("quantity") - item.quantity)
        if not updated:
            raise CheckoutError(f"{item.bouquet.name} just sold out.")

    cart.delete()

    profile, _ = CustomerProfile.objects.get_or_create(user=user)
    profile.phone = cleaned["phone"]
    profile.address = cleaned["address"]
    profile.city = cleaned["city"]
    profile.save()

    return order


@transaction.atomic
def cancel_order(order):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != Order.Status.PENDING:
        raise CheckoutError("Only pending orders can be cancelled.")
    order.status = Order.Status.CANCELLED
    order.save(update_fields=["status", "updated_at"])
    order.restock()
    return order

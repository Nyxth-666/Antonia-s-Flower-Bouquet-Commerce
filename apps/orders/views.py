from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.accounts.models import CustomerProfile
from apps.catalog.models import Bouquet
from apps.core.models import StoreSettings

from .forms import CheckoutForm
from .models import CartItem, CustomCartItem, Order
from .services import (
    CheckoutError,
    cancel_order,
    delivery_fee,
    get_cart,
    parse_int,
    place_order,
    stock_problem,
)

MAX_QUANTITY = 99


def _is_ajax(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


def _next_url(request, default):
    target = request.POST.get("next")
    if target and url_has_allowed_host_and_scheme(
        target,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return target
    return default


def _cart_update_response(cart, item=None):
    item_count = cart.item_count
    subtotal = cart.subtotal
    return JsonResponse({
        "success": True,
        "item_count": item_count,
        "subtotal": str(subtotal),
        "total": str(subtotal + delivery_fee()),
        "empty": item_count == 0,
        "deleted": item is None,
        "quantity": item.quantity if item is not None else None,
        "line_total": str(item.subtotal) if item is not None else "0.00",
    })


def _fail(request, message, fallback):
    if _is_ajax(request):
        return JsonResponse({"success": False, "message": message}, status=400)
    messages.error(request, message)
    return redirect(fallback)


@login_required
@require_POST
def add_to_cart(request, bouquet_id):
    bouquet = get_object_or_404(Bouquet, pk=bouquet_id)
    quantity = parse_int(request.POST.get("quantity"), 1, 1, MAX_QUANTITY)
    cart = get_cart(request.user)

    existing = CartItem.objects.filter(cart=cart, bouquet=bouquet).first()
    wanted = quantity + (existing.quantity if existing else 0)

    problem = stock_problem(bouquet, wanted)
    if problem:
        return _fail(request, problem, _next_url(request, "orders:cart"))

    if existing:
        existing.quantity = wanted
        existing.save()
    else:
        CartItem.objects.create(
            cart=cart,
            bouquet=bouquet,
            quantity=quantity,
            price=bouquet.price,
        )

    message = f"{bouquet.name} added to cart."
    if _is_ajax(request):
        return JsonResponse({
            "success": True,
            "message": message,
            "item_count": cart.item_count,
        })

    messages.success(request, message)
    return redirect(_next_url(request, "orders:cart"))


@login_required
def cart_page(request):
    cart = get_cart(request.user)
    store = StoreSettings.load()
    subtotal = cart.subtotal
    fee = Decimal(store.delivery_fee)
    minimum = Decimal(store.minimum_order)
    item_count = cart.item_count

    context = {
        "cart": cart,
        "items": cart.items.select_related("bouquet"),
        "custom_items": cart.custom_items.select_related(
            "custom_bouquet__size",
            "custom_bouquet__wrapping",
            "custom_bouquet__wrapping_color",
        ).prefetch_related(
            "custom_bouquet__flowers__flower__flower_type",
            "custom_bouquet__addons__addon",
        ),
        "item_count": item_count,
        "subtotal": subtotal,
        "delivery_fee": fee,
        "total": subtotal + fee,
        "minimum_order": minimum,
        "below_minimum": subtotal < minimum,
        "store_open": store.status == StoreSettings.Status.OPEN,
    }
    return render(request, "cart/cart.html", context)


def _get_item(request, kind, item_id):
    if kind not in ("bouquet", "custom"):
        raise Http404
    model = CustomCartItem if kind == "custom" else CartItem
    return get_object_or_404(model, pk=item_id, cart__user=request.user)


@login_required
@require_POST
def update_item(request, kind, item_id):
    item = _get_item(request, kind, item_id)
    cart = item.cart
    quantity = parse_int(request.POST.get("quantity"), item.quantity, None, MAX_QUANTITY)

    if quantity < 1:
        item.delete()
        item = None
    else:
        if kind == "bouquet":
            problem = stock_problem(item.bouquet, quantity)
            if problem:
                return _fail(request, problem, "orders:cart")
        item.quantity = quantity
        item.save()

    if _is_ajax(request):
        return _cart_update_response(cart, item)
    return redirect("orders:cart")


@login_required
@require_POST
def remove_item(request, kind, item_id):
    item = _get_item(request, kind, item_id)
    cart = item.cart
    item.delete()
    if _is_ajax(request):
        return _cart_update_response(cart)
    return redirect("orders:cart")


@login_required
@require_POST
def clear_cart(request):
    cart = get_cart(request.user)
    cart.clear()
    if _is_ajax(request):
        return _cart_update_response(cart)
    return redirect("orders:cart")


@login_required
def checkout(request):
    cart = get_cart(request.user)
    items = list(cart.items.select_related("bouquet"))
    custom_items = list(
        cart.custom_items.select_related("custom_bouquet__size").prefetch_related(
            "custom_bouquet__flowers__flower__flower_type",
            "custom_bouquet__addons__addon",
        )
    )

    if not items and not custom_items:
        messages.error(request, "Your cart is empty.")
        return redirect("orders:cart")

    store = StoreSettings.load()
    subtotal = cart.subtotal
    fee = Decimal(store.delivery_fee)

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                order = place_order(request.user, form.cleaned_data)
            except CheckoutError as error:
                messages.error(request, str(error))
            else:
                messages.success(request, f"Order {order.reference} placed. Thank you!")
                return redirect("orders:order_detail", reference=order.reference)
    else:
        profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
        form = CheckoutForm(initial={
            "recipient_name": request.user.get_full_name(),
            "email": request.user.email,
            "phone": profile.phone,
            "address": profile.address,
            "city": profile.city,
        })

    for item in items:
        item.problem = stock_problem(item.bouquet, item.quantity)

    return render(request, "orders/checkout.html", {
        "form": form,
        "items": items,
        "custom_items": custom_items,
        "subtotal": subtotal,
        "delivery_fee": fee,
        "total": subtotal + fee,
        "minimum_order": Decimal(store.minimum_order),
        "below_minimum": subtotal < Decimal(store.minimum_order),
        "store_open": store.status == StoreSettings.Status.OPEN,
        "payment_methods": Order.PaymentMethod.choices,
    })


@login_required
def order_detail(request, reference):
    order = get_object_or_404(
        Order.objects.prefetch_related("items"),
        reference=reference,
        user=request.user,
    )
    return render(request, "orders/order_detail.html", {
        "order": order,
        "steps": [label for _, label in Order.STEPS],
    })


@login_required
@require_POST
def cancel_order_view(request, reference):
    order = get_object_or_404(Order, reference=reference, user=request.user)
    try:
        cancel_order(order)
    except CheckoutError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"Order {order.reference} was cancelled.")
    return redirect("orders:order_detail", reference=order.reference)

from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.contrib import messages
from django.contrib.auth.models import User
from django.contrib.auth.forms import PasswordChangeForm
from .models import CustomerProfile
from .passwords import password_error_messages
from .forms import RegisterForm

from django.contrib.auth.views import LoginView, PasswordResetConfirmView
from django.urls import reverse, reverse_lazy
from django.utils import timezone

from apps.orders.models import Order

PROFILE_TABS = [
    {"page": "profile",  "label": "Profile",   "template": "components/ui/cards/change-profile-card.html"},
    {"page": "orders",   "label": "My Orders", "template": "components/ui/cards/my-orders-card.html"},
    {"page": "settings", "label": "Settings",  "template": "components/ui/cards/profile-settings-card.html"},
]

ORDER_STEPS = [label for _, label in Order.STEPS]
STATUS_STEPS = {status.value: index for index, (status, _) in enumerate(Order.STEPS)}


def build_order_rows(user):
    rows = []
    orders = Order.objects.filter(user=user).prefetch_related("items")[:50]
    for order in orders:
        items = list(order.items.all())
        first = items[0].name if items else "Order"
        extra = len(items) - 1
        units = sum(item.quantity for item in items)
        rows.append({
            "order_id": order.reference,
            "order_date": timezone.localtime(order.created_at).strftime("%b %d, %Y"),
            "status": order.get_status_display(),
            "status_key": order.status,
            "item": first if extra <= 0 else f"{first} + {extra} more",
            "price": f"₱{order.total:,.2f}",
            "item_count": f"{units} item{'' if units == 1 else 's'}",
            "step": STATUS_STEPS.get(order.status, -1),
            "url": reverse("orders:order_detail", args=[order.reference]),
        })
    return rows


@login_required
def accounts_page(request):
    profile, _ = CustomerProfile.objects.get_or_create(user=request.user)

    errors = {}
    values = {
        "full_name": request.user.get_full_name(),
        "email": request.user.email,
        "phone": profile.phone,
    }

    if request.method == "POST" and "full_name" in request.POST:
        full_name = request.POST.get("full_name", "").strip()
        email = request.POST.get("email", "").strip().lower()
        phone = request.POST.get("phone", "").strip()
        values = {"full_name": full_name, "email": email, "phone": phone}

        if not email:
            errors["email"] = "Email is required."
        elif User.objects.filter(email__iexact=email).exclude(pk=request.user.pk).exists():
            errors["email"] = "That email is already used by another account."
        elif phone and not phone.replace("+", "").replace(" ", "").replace("-", "").isdigit():
            errors["phone"] = "Enter a valid phone number."
        else:
            first_name, _, last_name = full_name.partition(" ")
            request.user.first_name = first_name
            request.user.last_name = last_name
            request.user.email = email
            request.user.save()
            profile.phone = phone
            profile.save()
            messages.success(request, "Your profile was updated.")
            return redirect("accounts:accounts")

    password_form = PasswordChangeForm(request.user)
    password_errors = {}

    if request.method == "POST" and "old_password" in request.POST:
        password_form = PasswordChangeForm(request.user, request.POST)
        if password_form.is_valid():
            user = password_form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Your password was updated.")
            return redirect("accounts:accounts")
        password_errors = password_error_messages(password_form)
        
    return render(request, "accounts/accounts.html", {
        "profile_tabs": PROFILE_TABS,
        "orders": build_order_rows(request.user),
        "steps": ORDER_STEPS,
        "profile_errors": errors,
        "password_form": password_form,
        "profile_values": values,
        "password_errors": password_errors,
    })

class CustomLoginView(LoginView):
    template_name = "accounts/login/login.html"
    redirect_authenticated_user = True

def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:accounts")

    form_errors = {}

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            CustomerProfile.objects.create(user=user)
            login(request, user)
            return redirect("accounts:accounts")
        form_errors = password_error_messages(form, "password1")
    else:
        form = RegisterForm()

    return render(request, "accounts/register/register.html", {
        "form": form,
        "form_errors": form_errors,
    })

class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = context.get("form")
        if form is not None and form.is_bound:
            context["form_errors"] = password_error_messages(form, "new_password1")
        return context
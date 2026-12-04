from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.shortcuts import redirect, render

from apps.catalog.models import Color
from apps.orders.models import CustomCartItem
from apps.orders.services import get_cart

from .models import AddOn, BouquetSize, FlowerOption, WrappingOption
from .services import CustomizationError, create_custom_bouquet


def customization_page(request):
    if request.method == "POST":
        if not request.user.is_authenticated:
            messages.error(request, "Please log in to add your bouquet to the cart.")
            return redirect_to_login(request.get_full_path())

        try:
            with transaction.atomic():
                bouquet = create_custom_bouquet(
                    request.user,
                    request.POST.get("config"),
                    request.POST.get("message"),
                    request.POST.get("design_name"),
                )
                CustomCartItem.objects.create(
                    cart=get_cart(request.user),
                    custom_bouquet=bouquet,
                    quantity=1,
                    price=bouquet.total_price,
                )
        except CustomizationError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "Your custom bouquet was added to the cart.")
            return redirect("orders:cart")

    context = {
        "sizes": BouquetSize.objects.filter(is_active=True),
        "flowers": FlowerOption.objects.filter(
            available=True,
            flower_type__is_active=True,
        ).select_related("flower_type"),
        "colors": Color.objects.all(),
        "wrapping_options": WrappingOption.objects.filter(is_active=True),
        "addons": AddOn.objects.filter(is_active=True),
    }

    return render(request, "customization/customization.html", context)

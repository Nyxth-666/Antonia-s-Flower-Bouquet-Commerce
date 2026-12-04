import json
from decimal import Decimal

from django.db import transaction

from apps.catalog.models import Color

from .models import (
    AddOn,
    BouquetSize,
    CustomBouquet,
    CustomBouquetAddOn,
    CustomBouquetFlower,
    FlowerOption,
    WrappingOption,
)

MAX_STEMS_PER_FLOWER = 99
MAX_TOTAL_STEMS = 200
MAX_MESSAGE_LENGTH = 140
MAX_NAME_LENGTH = 150


class CustomizationError(Exception):
    pass


def _as_int(value):
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_config(raw):
    try:
        data = json.loads(raw or "")
    except (TypeError, ValueError):
        raise CustomizationError("Something went wrong with your bouquet. Please try again.")
    if not isinstance(data, dict):
        raise CustomizationError("Something went wrong with your bouquet. Please try again.")
    return data


def _optional_id(config, key):
    value = config.get(key)
    if value in (None, ""):
        return None
    number = _as_int(value)
    if number is None:
        raise CustomizationError("One of your selections is not valid.")
    return number


@transaction.atomic
def create_custom_bouquet(user, raw_config, message="", name=""):
    config = _parse_config(raw_config)
    message = (message or "").strip()
    name = (name or "").strip()

    if len(message) > MAX_MESSAGE_LENGTH:
        raise CustomizationError(f"The card message can be at most {MAX_MESSAGE_LENGTH} characters.")
    if len(name) > MAX_NAME_LENGTH:
        raise CustomizationError(f"The design name can be at most {MAX_NAME_LENGTH} characters.")

    size_id = _as_int(config.get("size_id"))
    size = BouquetSize.objects.filter(pk=size_id, is_active=True).first() if size_id else None
    if size is None:
        raise CustomizationError("Please choose a bouquet size.")

    entries = config.get("flowers")
    if not isinstance(entries, list):
        entries = []

    selections = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        flower_id = _as_int(entry.get("flower_option_id"))
        quantity = _as_int(entry.get("quantity"))
        if flower_id is None or quantity is None or quantity < 1:
            continue
        selections[flower_id] = min(selections.get(flower_id, 0) + quantity, MAX_STEMS_PER_FLOWER)

    if not selections:
        raise CustomizationError("Please choose at least one flower.")
    if sum(selections.values()) > MAX_TOTAL_STEMS:
        raise CustomizationError(f"A bouquet can have at most {MAX_TOTAL_STEMS} stems.")

    flowers = {
        flower.pk: flower
        for flower in FlowerOption.objects.filter(
            pk__in=selections,
            available=True,
            flower_type__is_active=True,
        ).select_related("flower_type")
    }
    if len(flowers) != len(selections):
        raise CustomizationError("One of the selected flowers is no longer available.")

    color = None
    color_id = _optional_id(config, "color_id")
    if color_id is not None:
        color = Color.objects.filter(pk=color_id).first()
        if color is None:
            raise CustomizationError("The selected wrapping color is not available.")

    wrapping = None
    wrapping_id = _optional_id(config, "wrapping_id")
    if wrapping_id is not None:
        wrapping = WrappingOption.objects.filter(pk=wrapping_id, is_active=True).first()
        if wrapping is None:
            raise CustomizationError("The selected wrapping is no longer available.")

    raw_addons = config.get("addon_ids")
    if not isinstance(raw_addons, list):
        raw_addons = []
    addon_ids = set()
    for value in raw_addons:
        number = _as_int(value)
        if number is None:
            raise CustomizationError("One of your add-ons is not valid.")
        addon_ids.add(number)
    addons = list(AddOn.objects.filter(pk__in=addon_ids, is_active=True))
    if len(addons) != len(addon_ids):
        raise CustomizationError("One of the selected add-ons is no longer available.")

    base_price = size.base_price
    flowers_total = sum(
        (flowers[pk].price_per_stem * quantity for pk, quantity in selections.items()),
        Decimal("0"),
    )
    wrapping_total = wrapping.price if wrapping else Decimal("0")
    addons_total = sum((addon.price for addon in addons), Decimal("0"))

    bouquet = CustomBouquet.objects.create(
        user=user,
        name=name,
        size=size,
        wrapping=wrapping,
        wrapping_color=color,
        message=message,
        base_price=base_price,
        flowers_total=flowers_total,
        wrapping_total=wrapping_total,
        addons_total=addons_total,
        total_price=base_price + flowers_total + wrapping_total + addons_total,
    )

    CustomBouquetFlower.objects.bulk_create([
        CustomBouquetFlower(
            custom_bouquet=bouquet,
            flower=flowers[pk],
            quantity=quantity,
            price_per_stem=flowers[pk].price_per_stem,
        )
        for pk, quantity in selections.items()
    ])

    CustomBouquetAddOn.objects.bulk_create([
        CustomBouquetAddOn(custom_bouquet=bouquet, addon=addon, price=addon.price)
        for addon in addons
    ])

    return bouquet

from django.db.models import Q
from .models import Bouquet


def _ids(request, name):
    return [int(value) for value in request.GET.getlist(name) if value.isdigit()]


def filter_bouquets(request):
    bouquets = Bouquet.objects.all()

    search_query = request.GET.get("q", "").strip()[:100]

    if search_query:
        bouquets = bouquets.filter(
            Q(name__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(arrangement_type__name__icontains=search_query)
            | Q(flower_type__name__icontains=search_query)
            | Q(occasions__name__icontains=search_query)
            | Q(color__name__icontains=search_query)
        )

    occasion_ids = _ids(request, "occasion")
    if occasion_ids:
        bouquets = bouquets.filter(
            occasions__id__in=occasion_ids
        )

    color_ids = _ids(request, "color")
    if color_ids:
        bouquets = bouquets.filter(
            color__id__in=color_ids
        )

    flower_type_ids = _ids(request, "flower_type")
    if flower_type_ids:
        bouquets = bouquets.filter(
            flower_type__id__in=flower_type_ids
        )

    arrangement_type_ids = _ids(request, "product_type")
    if arrangement_type_ids:
        bouquets = bouquets.filter(
            arrangement_type__id__in=arrangement_type_ids
        )

    price_range = request.GET.get("price")

    if price_range == "budget":
        bouquets = bouquets.filter(price__lt=1000)

    elif price_range == "mid":
        bouquets = bouquets.filter(
            price__gte=1000,
            price__lt=3000,
        )

    elif price_range == "premium":
        bouquets = bouquets.filter(price__gte=3000)

    availability = request.GET.get("availability")

    if availability == "available":
        bouquets = bouquets.filter(
            available=True,
            quantity__gt=0,
        )

    elif availability == "unavailable":
        bouquets = bouquets.filter(
            Q(available=False) | Q(quantity=0)
        )

    return (
        bouquets
        .select_related("arrangement_type")
        .prefetch_related(
            "flower_type",
            "occasions",
            "color",
        )
        .distinct()
    )
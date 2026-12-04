from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from .models import ArrangementType, Bouquet, Occasion


class CatalogFilterTests(TestCase):
    def setUp(self):
        arrangement = ArrangementType.objects.create(name="Hand bouquet")
        self.occasion = Occasion.objects.create(name="Birthday")
        self.roses = Bouquet.objects.create(
            name="Red Roses",
            description="Classic roses.",
            price=Decimal("900.00"),
            size="Small",
            arrangement_type=arrangement,
            quantity=3,
        )
        self.roses.occasions.add(self.occasion)
        self.lilies = Bouquet.objects.create(
            name="White Lilies",
            description="Calm lilies.",
            price=Decimal("1500.00"),
            size="Large",
            arrangement_type=arrangement,
            quantity=0,
        )
        self.url = reverse("catalog:catalog")

    def names(self, response):
        return {bouquet.name for bouquet in response.context["bouquets"]}

    def test_lists_all(self):
        response = self.client.get(self.url)
        self.assertEqual(self.names(response), {"Red Roses", "White Lilies"})

    def test_search(self):
        response = self.client.get(self.url, {"q": "lil"})
        self.assertEqual(self.names(response), {"White Lilies"})

    def test_occasion_filter(self):
        response = self.client.get(self.url, {"occasion": self.occasion.pk})
        self.assertEqual(self.names(response), {"Red Roses"})

    def test_non_numeric_ids_do_not_crash(self):
        for name in ("occasion", "color", "flower_type", "product_type"):
            response = self.client.get(self.url, {name: "abc"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(self.names(response), {"Red Roses", "White Lilies"})

    def test_availability_filter(self):
        response = self.client.get(self.url, {"availability": "available"})
        self.assertEqual(self.names(response), {"Red Roses"})

    def test_price_filter(self):
        response = self.client.get(self.url, {"price": "mid"})
        self.assertEqual(self.names(response), {"White Lilies"})

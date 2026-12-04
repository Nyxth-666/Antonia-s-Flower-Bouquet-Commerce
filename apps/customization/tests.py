import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import Color, FlowerType
from apps.orders.models import CustomCartItem

from .models import (
    AddOn,
    BouquetSize,
    CustomBouquet,
    FlowerOption,
    WrappingOption,
)


class BuilderTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="builder",
            password="test-password",
        )
        self.size = BouquetSize.objects.create(name="Medium", base_price=Decimal("650.00"))
        self.rose = FlowerOption.objects.create(
            flower_type=FlowerType.objects.create(name="Rose"),
            price_per_stem=Decimal("40.00"),
        )
        self.anthurium = FlowerOption.objects.create(
            flower_type=FlowerType.objects.create(name="Anthurium"),
            price_per_stem=Decimal("55.00"),
        )
        self.wrapping = WrappingOption.objects.create(name="Kraft", price=Decimal("30.00"))
        self.addon = AddOn.objects.create(name="Chocolates", price=Decimal("120.00"))
        self.color = Color.objects.create(name="Blush", hex_code="#FFC0CB")
        self.url = reverse("customization:customization")

    def config(self, **overrides):
        data = {
            "size_id": str(self.size.pk),
            "flowers": [
                {"flower_option_id": self.rose.pk, "quantity": 3},
                {"flower_option_id": self.anthurium.pk, "quantity": 2},
            ],
            "color_id": str(self.color.pk),
            "wrapping_id": str(self.wrapping.pk),
            "addon_ids": [self.addon.pk],
        }
        data.update(overrides)
        return json.dumps(data)

    def post(self, config=None, **extra):
        payload = {"config": config if config is not None else self.config()}
        payload.update(extra)
        return self.client.post(self.url, payload)

    def test_page_renders(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Rose")

    def test_anonymous_post_redirects_to_login(self):
        response = self.post()
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)
        self.assertFalse(CustomBouquet.objects.exists())

    def test_valid_build_creates_bouquet_and_cart_item(self):
        self.client.force_login(self.user)

        response = self.post(message="Happy birthday", design_name="Birthday mix")

        self.assertRedirects(response, reverse("orders:cart"))
        bouquet = CustomBouquet.objects.get()
        self.assertEqual(bouquet.user, self.user)
        self.assertEqual(bouquet.name, "Birthday mix")
        self.assertEqual(bouquet.message, "Happy birthday")
        self.assertEqual(bouquet.base_price, Decimal("650.00"))
        self.assertEqual(bouquet.flowers_total, Decimal("230.00"))
        self.assertEqual(bouquet.wrapping_total, Decimal("30.00"))
        self.assertEqual(bouquet.addons_total, Decimal("120.00"))
        self.assertEqual(bouquet.total_price, Decimal("1030.00"))
        self.assertEqual(bouquet.flowers.count(), 2)
        self.assertEqual(bouquet.addons.count(), 1)

        item = CustomCartItem.objects.get()
        self.assertEqual(item.custom_bouquet, bouquet)
        self.assertEqual(item.price, Decimal("1030.00"))
        self.assertEqual(item.cart.user, self.user)

    def test_price_comes_from_database_not_client(self):
        self.client.force_login(self.user)
        tampered = json.loads(self.config())
        tampered["total_price"] = "1.00"
        tampered["base_price"] = "1.00"
        self.post(config=json.dumps(tampered))
        self.assertEqual(CustomBouquet.objects.get().total_price, Decimal("1030.00"))

    def test_requires_size(self):
        self.client.force_login(self.user)
        self.post(config=self.config(size_id=None))
        self.assertFalse(CustomBouquet.objects.exists())

    def test_requires_a_flower(self):
        self.client.force_login(self.user)
        self.post(config=self.config(flowers=[]))
        self.assertFalse(CustomBouquet.objects.exists())

    def test_rejects_unavailable_flower(self):
        self.client.force_login(self.user)
        FlowerOption.objects.filter(pk=self.rose.pk).update(available=False)
        self.post()
        self.assertFalse(CustomBouquet.objects.exists())
        self.assertFalse(CustomCartItem.objects.exists())

    def test_rejects_inactive_addon(self):
        self.client.force_login(self.user)
        AddOn.objects.filter(pk=self.addon.pk).update(is_active=False)
        self.post()
        self.assertFalse(CustomBouquet.objects.exists())

    def test_rejects_garbage_config(self):
        self.client.force_login(self.user)
        for raw in ["", "not json", "[]", "null", '{"size_id": "abc"}']:
            self.post(config=raw)
        self.assertFalse(CustomBouquet.objects.exists())

    def test_rejects_long_message(self):
        self.client.force_login(self.user)
        self.post(message="x" * 141)
        self.assertFalse(CustomBouquet.objects.exists())

    def test_duplicate_flower_entries_are_merged(self):
        self.client.force_login(self.user)
        config = self.config(flowers=[
            {"flower_option_id": self.rose.pk, "quantity": 1},
            {"flower_option_id": self.rose.pk, "quantity": 2},
        ])
        self.post(config=config)
        bouquet = CustomBouquet.objects.get()
        self.assertEqual(bouquet.flowers.get().quantity, 3)
        self.assertEqual(bouquet.flowers_total, Decimal("120.00"))

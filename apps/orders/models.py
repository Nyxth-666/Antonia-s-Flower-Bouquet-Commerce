import secrets
from decimal import Decimal

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.utils import timezone

phone_validator = RegexValidator(r"^\+?[\d\s-]{7,20}$", "Enter a valid phone number.")

LINE_TOTAL = ExpressionWrapper(
    F("price") * F("quantity"),
    output_field=DecimalField(max_digits=14, decimal_places=2),
)


class Cart(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cart",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def item_count(self):
        standard = self.items.aggregate(total=Sum("quantity"))["total"] or 0
        custom = self.custom_items.aggregate(total=Sum("quantity"))["total"] or 0
        return standard + custom

    @property
    def subtotal(self):
        standard = self.items.aggregate(
            total=Sum(LINE_TOTAL)
        )["total"] or Decimal("0")
        custom = self.custom_items.aggregate(
            total=Sum(LINE_TOTAL)
        )["total"] or Decimal("0")
        return standard + custom

    def clear(self):
        self.items.all().delete()
        self.custom_items.all().delete()

    def __str__(self):
        return f"Cart - {self.user}"


class CartItem(models.Model):
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="items",
    )

    bouquet = models.ForeignKey(
        "catalog.Bouquet",
        on_delete=models.CASCADE,
        related_name="cart_items",
    )

    quantity = models.PositiveIntegerField(default=1)

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )

    @property
    def subtotal(self):
        return self.price * self.quantity

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "bouquet"],
                name="unique_bouquet_per_cart",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="cart_item_quantity_at_least_one",
            ),
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="cart_item_price_non_negative",
            ),
        ]

    def __str__(self):
        return f"{self.bouquet.name} ({self.quantity})"


class CustomCartItem(models.Model):
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="custom_items",
    )

    custom_bouquet = models.ForeignKey(
        "customization.CustomBouquet",
        on_delete=models.CASCADE,
        related_name="cart_items",
    )

    quantity = models.PositiveIntegerField(default=1)

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )

    @property
    def subtotal(self):
        return self.price * self.quantity

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "custom_bouquet"],
                name="unique_custom_bouquet_per_cart",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="custom_cart_quantity_at_least_one",
            ),
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="custom_cart_price_non_negative",
            ),
        ]

    def __str__(self):
        return f"Custom Bouquet ({self.quantity})"


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        PREPARING = "preparing", "Preparing"
        OUT_FOR_DELIVERY = "out_for_delivery", "Out for delivery"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentMethod(models.TextChoices):
        COD = "cod", "Cash on delivery"
        GCASH = "gcash", "GCash (manual)"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PAID = "paid", "Paid"

    STEPS = [
        (Status.CONFIRMED, "Confirmed"),
        (Status.PREPARING, "Preparing"),
        (Status.OUT_FOR_DELIVERY, "Out for delivery"),
        (Status.DELIVERED, "Delivered"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )

    reference = models.CharField(max_length=20, unique=True, editable=False)

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )

    recipient_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, validators=[phone_validator])
    email = models.EmailField()
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    delivery_date = models.DateField()
    delivery_note = models.CharField(max_length=300, blank=True)

    payment_method = models.CharField(
        max_length=10,
        choices=PaymentMethod.choices,
        default=PaymentMethod.COD,
    )
    payment_status = models.CharField(
        max_length=10,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
    )

    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2)

    restocked = models.BooleanField(default=False, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    subtotal__gte=0,
                    delivery_fee__gte=0,
                    total__gte=0,
                ),
                name="order_amounts_non_negative",
            ),
        ]

    @classmethod
    def new_reference(cls):
        while True:
            reference = f"AF-{timezone.localdate():%y%m%d}-{secrets.token_hex(2).upper()}"
            if not cls.objects.filter(reference=reference).exists():
                return reference

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = self.new_reference()
        super().save(*args, **kwargs)

    @property
    def can_cancel(self):
        return self.status == self.Status.PENDING

    @property
    def step_index(self):
        for index, (status, _) in enumerate(self.STEPS):
            if status == self.status:
                return index
        return -1

    def restock(self):
        if self.restocked:
            return
        from apps.catalog.models import Bouquet

        for item in self.items.filter(kind=OrderItem.Kind.BOUQUET, bouquet__isnull=False):
            Bouquet.objects.filter(pk=item.bouquet_id).update(
                quantity=F("quantity") + item.quantity
            )
        self.restocked = True
        self.save(update_fields=["restocked", "updated_at"])

    def __str__(self):
        return self.reference


class OrderItem(models.Model):
    class Kind(models.TextChoices):
        BOUQUET = "bouquet", "Bouquet"
        CUSTOM = "custom", "Custom bouquet"

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )

    kind = models.CharField(max_length=10, choices=Kind.choices)

    bouquet = models.ForeignKey(
        "catalog.Bouquet",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )

    custom_bouquet = models.ForeignKey(
        "customization.CustomBouquet",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )

    name = models.CharField(max_length=150)
    details = models.TextField(blank=True)

    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="order_item_quantity_at_least_one",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0),
                name="order_item_price_non_negative",
            ),
        ]

    def __str__(self):
        return f"{self.name} x {self.quantity}"

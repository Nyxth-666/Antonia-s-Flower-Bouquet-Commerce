from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

hex_color_validator = RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Enter a HEX color such as #FFC0CB.")


class Occasion(models.Model):
    name = models.CharField(max_length=100, unique=True)
    icon = models.CharField(
        max_length=20,
        blank=True,
        help_text="Enter an emoji, e.g. 🎂 or 💐",
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

class FlowerType(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(
        upload_to="flower_types/",
        blank=True,
        null=True,
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

class ArrangementType(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(
        upload_to="arrangement_types/",
        blank=True,
        null=True,
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Arrangement Types"

    def __str__(self):
        return self.name
class Color(models.Model):
    name = models.CharField(max_length=100, unique=True)
    hex_code = models.CharField(
        max_length=7,
        validators=[hex_color_validator],
        help_text="Enter a HEX color code, e.g. #FFC0CB",
    )

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Colors"

    def __str__(self):
        return self.name
    
class Bouquet(models.Model):
    name = models.CharField(max_length=150)
    description = models.TextField()

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    size = models.CharField(max_length=100)

    flower_type = models.ManyToManyField(
        FlowerType,
        blank=True,
        related_name="bouquets",
    )

    arrangement_type = models.ForeignKey(
        ArrangementType,
        on_delete=models.PROTECT,
        related_name="bouquets",
    )

    color = models.ManyToManyField(
        Color,
        blank=True,
        related_name="bouquets",
    )

    occasions = models.ManyToManyField(
        Occasion,
        blank=True,
        related_name="bouquets",
    )

    image = models.ImageField(
        upload_to="bouquets/",
        blank=True,
    )

    rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(5)],
    )

    rating_count = models.PositiveIntegerField(default=0)

    quantity = models.PositiveIntegerField(default=0)

    available = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="bouquet_price_non_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(rating__gte=0, rating__lte=5),
                name="bouquet_rating_between_0_and_5",
            ),
        ]

    @property
    def in_stock(self):
        return self.available and self.quantity > 0

    def __str__(self):
        return self.name


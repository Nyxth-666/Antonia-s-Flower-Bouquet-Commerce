from datetime import timedelta

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Order


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = [
            "recipient_name",
            "phone",
            "email",
            "address",
            "city",
            "delivery_date",
            "delivery_note",
            "payment_method",
        ]

    def clean_recipient_name(self):
        return self.cleaned_data["recipient_name"].strip()

    def clean_address(self):
        return self.cleaned_data["address"].strip()

    def clean_email(self):
        return self.cleaned_data["email"].lower()

    def clean_delivery_date(self):
        delivery_date = self.cleaned_data["delivery_date"]
        today = timezone.localdate()
        if delivery_date < today:
            raise ValidationError("Delivery date cannot be in the past.")
        if delivery_date > today + timedelta(days=60):
            raise ValidationError("Please choose a date within the next 60 days.")
        return delivery_date

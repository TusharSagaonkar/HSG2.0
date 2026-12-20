import re

from django.core.exceptions import ValidationError
from django.db import models

from societies.models import Society


def validate_gstin(value):
    value = (value or "").upper()
    if value and not re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", value):
        raise ValidationError("Enter a valid 15-character GSTIN.")


class Vendor(models.Model):
    society = models.ForeignKey(Society, on_delete=models.CASCADE, related_name="vendors")
    name = models.CharField(max_length=200)
    legal_name = models.CharField(max_length=250, blank=True)
    gstin = models.CharField(max_length=15, blank=True, validators=[validate_gstin])
    trade_name = models.CharField(max_length=250, blank=True)
    registration_date = models.DateField(null=True, blank=True)
    constitution = models.CharField(max_length=100, blank=True)
    gst_status = models.CharField(max_length=50, blank=True)
    principal_place = models.TextField(blank=True)
    state_jurisdiction = models.CharField(max_length=200, blank=True)
    central_jurisdiction = models.CharField(max_length=200, blank=True)
    nature_of_business = models.TextField(blank=True)
    cancellation_date = models.DateField(null=True, blank=True)
    contact_person = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["society", "gstin"], condition=~models.Q(gstin=""), name="vendor_unique_gstin_per_society"),
        ]

    def clean(self):
        super().clean()
        if self.gstin:
            self.gstin = self.gstin.upper().strip()

    def __str__(self):
        return self.name

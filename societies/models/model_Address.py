from django.db import models


class Address(models.Model):
    """Reusable structured postal address for society-owned records."""

    class AddressType(models.TextChoices):
        RESIDENTIAL = "RESIDENTIAL", "Residential"
        CORRESPONDENCE = "CORRESPONDENCE", "Correspondence"
        PERMANENT = "PERMANENT", "Permanent"
        REGISTERED = "REGISTERED", "Registered"

    society = models.ForeignKey(
        "housing.Society", on_delete=models.CASCADE, related_name="addresses"
    )
    address_type = models.CharField(
        max_length=20, choices=AddressType.choices, default=AddressType.RESIDENTIAL
    )
    unit_number = models.CharField(max_length=100, blank=True)
    building_name = models.CharField(max_length=200, blank=True)
    street_area = models.CharField(max_length=255, blank=True)
    landmark = models.CharField(max_length=255, blank=True)
    post_office = models.CharField(max_length=150, blank=True)
    city = models.CharField(max_length=150, blank=True)
    district = models.CharField(max_length=150, blank=True)
    state = models.CharField(max_length=150, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=100, default="India")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "societies"
        ordering = ("id",)

    def __str__(self):
        return ", ".join(part for part in (self.unit_number, self.street_area, self.city, self.postal_code) if part)


class PostalCodeLookup(models.Model):
    """Cached provider response; key is the Indian six-digit PIN code."""

    pin_code = models.CharField(max_length=6, unique=True)
    post_offices = models.JSONField(default=list)
    district = models.CharField(max_length=150, blank=True)
    state = models.CharField(max_length=150, blank=True)
    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "societies"

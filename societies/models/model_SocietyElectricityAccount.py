from django.core.validators import MinValueValidator
from django.db import models


class SocietyElectricityAccount(models.Model):
    class ConnectionUse(models.TextChoices):
        COMMON_AREA = "COMMON_AREA", "Common area"
        LIFT = "LIFT", "Lift"
        WATER_PUMP = "WATER_PUMP", "Water pump"
        OFFICE = "OFFICE", "Society office"
        OTHER = "OTHER", "Other"

    society = models.ForeignKey(
        "housing.Society", on_delete=models.CASCADE,
        related_name="electricity_accounts",
    )
    member = models.ForeignKey(
        "housing.Member", on_delete=models.CASCADE, null=True, blank=True,
        related_name="electricity_accounts",
    )
    provider_name = models.CharField(max_length=200)
    consumer_number = models.CharField(max_length=100)
    account_holder_name = models.CharField(max_length=200, blank=True)
    meter_number = models.CharField(max_length=100, blank=True)
    connection_use = models.CharField(
        max_length=20, choices=ConnectionUse.choices, default=ConnectionUse.COMMON_AREA
    )
    tariff_category = models.CharField(max_length=100, blank=True)
    sanctioned_load_kw = models.DecimalField(
        max_digits=10, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    service_address = models.TextField(blank=True)
    registered_phone = models.CharField(max_length=30, blank=True)
    registered_email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("provider_name", "consumer_number", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("society", "provider_name", "consumer_number"),
                condition=models.Q(member__isnull=True),
                name="unique_society_electricity_consumer",
            ),
            models.UniqueConstraint(
                fields=("society", "member", "provider_name", "consumer_number"),
                condition=models.Q(member__isnull=False),
                name="unique_member_electricity_consumer",
            ),
        ]

    def clean(self):
        super().clean()
        if self.member_id and self.member.society_id != self.society_id:
            from django.core.exceptions import ValidationError
            raise ValidationError({"member": "Member must belong to the selected society."})

    def __str__(self):
        return f"{self.provider_name} — {self.consumer_number}"

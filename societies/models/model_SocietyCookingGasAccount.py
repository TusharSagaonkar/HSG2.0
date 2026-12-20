from django.core.validators import MinValueValidator
from django.db import models


class SocietyCookingGasAccount(models.Model):
    class GasType(models.TextChoices):
        PNG = "PNG", "Piped natural gas"
        LPG = "LPG", "LPG cylinder"
        OTHER = "OTHER", "Other"

    society = models.ForeignKey(
        "housing.Society", on_delete=models.CASCADE,
        related_name="cooking_gas_accounts",
    )
    member = models.ForeignKey(
        "housing.Member", on_delete=models.CASCADE, null=True, blank=True,
        related_name="cooking_gas_accounts",
    )
    gas_type = models.CharField(max_length=10, choices=GasType.choices, default=GasType.PNG)
    provider_name = models.CharField(max_length=200)
    consumer_number = models.CharField(max_length=100)
    connection_number = models.CharField(max_length=100, blank=True)
    account_holder_name = models.CharField(max_length=200, blank=True)
    meter_or_cylinder_number = models.CharField(max_length=100, blank=True)
    service_address = models.TextField(blank=True)
    registered_phone = models.CharField(max_length=30, blank=True)
    registered_email = models.EmailField(blank=True)
    security_deposit = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    connection_date = models.DateField(null=True, blank=True)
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
                name="unique_society_cooking_gas_consumer",
            ),
            models.UniqueConstraint(
                fields=("society", "member", "provider_name", "consumer_number"),
                condition=models.Q(member__isnull=False),
                name="unique_member_cooking_gas_consumer",
            ),
        ]

    def clean(self):
        super().clean()
        if self.member_id and self.member.society_id != self.society_id:
            from django.core.exceptions import ValidationError
            raise ValidationError({"member": "Member must belong to the selected society."})

    def __str__(self):
        return f"{self.provider_name} — {self.consumer_number}"

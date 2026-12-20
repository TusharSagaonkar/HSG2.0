from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models


class UniversalBankAccount(models.Model):
    """Bank account details reusable across society-owned records."""

    class AccountType(models.TextChoices):
        SAVINGS = "SAVINGS", "Savings"
        CURRENT = "CURRENT", "Current"
        CASH_CREDIT = "CASH_CREDIT", "Cash credit"
        OVERDRAFT = "OVERDRAFT", "Overdraft"
        OTHER = "OTHER", "Other"

    society = models.ForeignKey(
        "housing.Society", on_delete=models.CASCADE,
        related_name="universal_bank_accounts",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="recorded_bank_accounts",
    )
    account_holder_name = models.CharField(max_length=200)
    bank_name = models.CharField(max_length=200)
    account_number = models.CharField(max_length=100)
    ifsc_directory = models.ForeignKey(
        "societies.BankIfscDirectory", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="accounts",
    )
    ifsc_verified = models.BooleanField(default=False)
    account_type = models.CharField(
        max_length=20, choices=AccountType.choices, default=AccountType.SAVINGS
    )
    branch_name = models.CharField(max_length=200, blank=True)
    ifsc_code = models.CharField(max_length=20, blank=True)
    swift_bic = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=100, default="India")
    currency = models.CharField(max_length=3, default="INR")
    is_primary = models.BooleanField(default=False)
    content_type = models.ForeignKey(ContentType, on_delete=models.PROTECT)
    object_id = models.CharField(max_length=64)
    content_object = GenericForeignKey("content_type", "object_id")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-is_primary", "bank_name", "id")
        indexes = [models.Index(fields=("society", "content_type", "object_id"))]

    def clean(self):
        super().clean()
        target = self.content_object
        if target is None:
            return
        target_society_id = getattr(target, "society_id", None)
        if target_society_id is None and target._meta.label_lower == "housing.society":
            target_society_id = target.pk
        if target_society_id and self.society_id and target_society_id != self.society_id:
            raise ValidationError({"society": "Bank account and linked record must belong to the same society."})

    @property
    def masked_account_number(self):
        value = self.account_number or ""
        return f"••••{value[-4:]}" if value else ""

    def __str__(self):
        return f"{self.bank_name} — {self.masked_account_number}"

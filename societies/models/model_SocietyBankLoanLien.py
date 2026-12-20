from django.core.validators import MinValueValidator
from django.db import models


class SocietyBankLoanLien(models.Model):
    class RecordType(models.TextChoices):
        BANK_LOAN = "BANK_LOAN", "Bank loan"
        LIEN = "LIEN", "Lien"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        CLOSED = "CLOSED", "Closed"
        RELEASED = "RELEASED", "Released"
        PENDING = "PENDING", "Pending"

    society = models.ForeignKey(
        "housing.Society", on_delete=models.CASCADE,
        related_name="bank_loans_and_liens",
    )
    member = models.ForeignKey(
        "housing.Member", on_delete=models.CASCADE, null=True, blank=True,
        related_name="bank_loans_and_liens",
    )
    record_type = models.CharField(max_length=20, choices=RecordType.choices)
    institution_name = models.CharField(max_length=200)
    reference_number = models.CharField(max_length=100, blank=True)
    loan_account_number = models.CharField(max_length=100, blank=True)
    principal_amount = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    outstanding_amount = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    lien_amount = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    interest_rate_percent = models.DecimalField(
        max_digits=7, decimal_places=4, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    sanction_date = models.DateField(null=True, blank=True)
    maturity_date = models.DateField(null=True, blank=True)
    lien_holder = models.CharField(max_length=200, blank=True)
    lien_start_date = models.DateField(null=True, blank=True)
    lien_release_date = models.DateField(null=True, blank=True)
    security_description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=("society", "record_type", "status"))]

    def clean(self):
        super().clean()
        if self.member_id and self.member.society_id != self.society_id:
            from django.core.exceptions import ValidationError
            raise ValidationError({"member": "Member must belong to the selected society."})

    @property
    def masked_loan_account_number(self):
        return f"••••{self.loan_account_number[-4:]}" if self.loan_account_number else ""

    def __str__(self):
        return f"{self.get_record_type_display()} — {self.institution_name}"

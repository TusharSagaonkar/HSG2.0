from django.db import models


class BankIfscDirectory(models.Model):
    """Cached bank and branch metadata returned by the Razorpay IFSC API."""

    ifsc_code = models.CharField(max_length=20, unique=True)
    bank_name = models.CharField(max_length=200)
    bank_code = models.CharField(max_length=20, blank=True)
    branch_name = models.CharField(max_length=200, blank=True)
    address = models.TextField(blank=True)
    centre = models.CharField(max_length=150, blank=True)
    city = models.CharField(max_length=150, blank=True)
    district = models.CharField(max_length=150, blank=True)
    state = models.CharField(max_length=150, blank=True)
    country_code = models.CharField(max_length=10, blank=True)
    micr_code = models.CharField(max_length=20, blank=True)
    swift_bic = models.CharField(max_length=20, blank=True)
    contact = models.CharField(max_length=100, blank=True)
    supports_neft = models.BooleanField(null=True, blank=True)
    supports_rtgs = models.BooleanField(null=True, blank=True)
    supports_imps = models.BooleanField(null=True, blank=True)
    supports_upi = models.BooleanField(null=True, blank=True)
    provider_payload = models.JSONField(default=dict, blank=True)
    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("bank_name", "branch_name", "ifsc_code")

    def __str__(self):
        return f"{self.bank_name} — {self.branch_name} ({self.ifsc_code})"

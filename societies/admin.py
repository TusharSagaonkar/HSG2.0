from django.contrib import admin
from django.contrib import messages
from django.utils.translation import gettext_lazy as _

from .models.model_SocietyConfig import SocietyConfig
from .models.model_UniversalDocument import UniversalDocument
from .models.model_SocietyDocumentType import SocietyDocumentType
from .models.model_UniversalBankAccount import UniversalBankAccount
from .models.model_BankIfscDirectory import BankIfscDirectory
from .models.model_SocietyRegistrationDetails import SocietyRegistrationDetails
from .models.model_SocietyBankLoanLien import SocietyBankLoanLien
from .models.model_SocietyElectricityAccount import SocietyElectricityAccount
from .models.model_SocietyCookingGasAccount import SocietyCookingGasAccount


@admin.register(UniversalDocument)
class UniversalDocumentAdmin(admin.ModelAdmin):
    list_display = (
        "document_name", "original_filename", "society", "uploaded_by",
        "content_mime_type", "file_size", "uploaded_at",
    )
    list_filter = ("society", "content_mime_type", "uploaded_at")
    search_fields = ("document_name", "original_filename", "uploaded_by__email", "society__name")
    readonly_fields = ("file_size", "uploaded_at")


@admin.register(SocietyDocumentType)
class SocietyDocumentTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "society", "form_key", "is_active", "created_by", "created_at")
    list_filter = ("society", "form_key", "is_active")
    search_fields = ("name", "society__name", "created_by__email")


@admin.register(UniversalBankAccount)
class UniversalBankAccountAdmin(admin.ModelAdmin):
    list_display = (
        "bank_name", "account_holder_name", "masked_account_number",
        "account_type", "society", "is_primary", "updated_at",
    )
    list_filter = ("society", "account_type", "is_primary", "country")
    search_fields = ("bank_name", "account_holder_name", "ifsc_code", "society__name")
    readonly_fields = ("uploaded_by", "created_at", "updated_at")


@admin.register(BankIfscDirectory)
class BankIfscDirectoryAdmin(admin.ModelAdmin):
    list_display = (
        "bank_name", "branch_name", "ifsc_code", "micr_code",
        "city", "district", "state", "fetched_at",
    )
    list_filter = ("bank_name", "state", "supports_neft", "supports_rtgs")
    search_fields = ("bank_name", "branch_name", "ifsc_code", "micr_code", "city", "district")
    readonly_fields = ("provider_payload", "fetched_at")


@admin.register(SocietyRegistrationDetails)
class SocietyRegistrationDetailsAdmin(admin.ModelAdmin):
    list_display = ("society", "registered_name", "registration_number", "registration_type", "registration_date")
    search_fields = ("society__name", "registered_name", "registration_number", "certificate_number")
    list_filter = ("registration_type", "registered_state")


@admin.register(SocietyBankLoanLien)
class SocietyBankLoanLienAdmin(admin.ModelAdmin):
    list_display = (
        "society", "record_type", "institution_name", "masked_loan_account_number",
        "principal_amount", "outstanding_amount", "lien_amount", "status",
    )
    list_filter = ("society", "record_type", "status")
    search_fields = ("society__name", "institution_name", "reference_number")


@admin.register(SocietyElectricityAccount)
class SocietyElectricityAccountAdmin(admin.ModelAdmin):
    list_display = ("society", "provider_name", "consumer_number", "connection_use", "is_active")
    list_filter = ("society", "connection_use", "is_active")
    search_fields = ("society__name", "provider_name", "consumer_number", "meter_number")


@admin.register(SocietyCookingGasAccount)
class SocietyCookingGasAccountAdmin(admin.ModelAdmin):
    list_display = ("society", "gas_type", "provider_name", "consumer_number", "is_active")
    list_filter = ("society", "gas_type", "is_active")
    search_fields = ("society__name", "provider_name", "consumer_number", "connection_number")


# Inline for Society admin (will be added to housing/admin.py)
class SocietyConfigInline(admin.StackedInline):
    model = SocietyConfig
    can_delete = False
    fieldsets = (
        (None, {
            "fields": (
                "share_value",
                "default_share_count",
            )
        }),
        ("Fees", {
            "fields": (
                "entrance_fee",
                "transfer_fee",
                "premium_amount",
            ),
            "classes": ("collapse",),
        }),
        ("Settings", {
            "fields": (
                "allow_multiple_nominees",
                "require_approval",
                "auto_generate_vouchers",
            ),
            "classes": ("collapse",),
        }),
    )
    extra = 0
    max_num = 1
    verbose_name = "Share Configuration"
    verbose_name_plural = "Share Configuration"


@admin.register(SocietyConfig)
class SocietyConfigAdmin(admin.ModelAdmin):
    """
    Admin for SocietyConfig (per-society share management configuration).
    """
    list_display = (
        "society",
        "share_value",
        "default_share_count",
        "entrance_fee",
        "transfer_fee",
        "premium_amount",
        "allow_multiple_nominees",
        "require_approval",
        "auto_generate_vouchers",
        "updated_at",
    )
    list_filter = (
        "allow_multiple_nominees",
        "require_approval",
        "auto_generate_vouchers",
    )
    search_fields = (
        "society__name",
        "society__registration_number",
    )
    readonly_fields = (
        "created_at",
        "updated_at",
    )
    ordering = ("society__name",)
    raw_id_fields = ("society",)

    fieldsets = (
        (None, {
            "fields": (
                "society",
            )
        }),
        ("Share Configuration", {
            "fields": (
                "share_value",
                "default_share_count",
            )
        }),
        ("Fee Configuration", {
            "fields": (
                "entrance_fee",
                "transfer_fee",
                "premium_amount",
            )
        }),
        ("Nominee & Approval", {
            "fields": (
                "allow_multiple_nominees",
                "require_approval",
            )
        }),
        ("Voucher Generation", {
            "fields": (
                "auto_generate_vouchers",
            )
        }),
        ("Audit", {
            "fields": (
                "created_at",
                "updated_at",
            ),
            "classes": ("collapse",),
        }),
    )

    # Custom actions
    @admin.action(description="Reset selected configurations to defaults")
    def reset_to_defaults(self, request, queryset):
        defaults = {
            "share_value": 100.00,
            "default_share_count": 1,
            "entrance_fee": 0,
            "transfer_fee": 0,
            "premium_amount": 0,
            "allow_multiple_nominees": False,
            "require_approval": True,
            "auto_generate_vouchers": True,
        }
        updated = queryset.update(**defaults)
        self.message_user(
            request,
            f"{updated} configurations reset to defaults.",
            level=messages.SUCCESS,
        )

    actions = [reset_to_defaults]

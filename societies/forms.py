import os

from django import forms
from django.forms import BaseModelFormSet
from django.forms import modelformset_factory
from societies.models import SocietyDocumentType
from societies.models import UniversalBankAccount
from societies.models import SocietyRegistrationDetails, SocietyBankLoanLien, SocietyElectricityAccount, SocietyCookingGasAccount
from societies.ifsc_service import IFSCNotFound, IFSCServiceUnavailable, lookup_ifsc
from societies.models.model_UniversalDocument import DOCUMENT_EXTENSIONS


DEFAULT_DOCUMENT_TYPES = {
    SocietyDocumentType.FormKey.MEMBER: (
        "Aadhaar Card", "PAN Card", "Passport", "Voter ID", "Address Proof",
        "Ownership Proof", "Sale Deed", "Share Certificate", "Tenancy Agreement",
        "Nomination Form", "Photograph", "Other",
    ),
    SocietyDocumentType.FormKey.SOCIETY: (
        "Registration Certificate", "Society By-laws", "PAN Card", "GST Certificate",
        "Bank Document", "Insurance Document", "Meeting Minutes", "Audit Report", "Other",
    ),
}


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        if not data:
            return []
        clean_one = super().clean
        if isinstance(data, (list, tuple)):
            return [clean_one(item, initial) for item in data]
        return [clean_one(data, initial)]


class DocumentUploadForm(forms.Form):
    document_type = forms.ChoiceField(required=False, label="Document name")
    new_document_type = forms.CharField(
        max_length=100, required=False, label="Add a document name to this society's list"
    )
    files = MultipleFileField(required=False, label="Files")

    def __init__(self, *args, society=None, form_key=SocietyDocumentType.FormKey.MEMBER, **kwargs):
        super().__init__(*args, **kwargs)
        self.society = society
        self.form_key = form_key
        choices = [("", "Choose a document name")]
        choices.extend((name, name) for name in DEFAULT_DOCUMENT_TYPES.get(form_key, ()))
        if society:
            for item in SocietyDocumentType.objects.filter(
                society=society, form_key=form_key, is_active=True
            ):
                if item.name not in {value for value, _label in choices}:
                    choices.append((item.name, item.name))
        choices.append(("__custom__", "Add a new document name…"))
        self.fields["document_type"].choices = choices
        self.fields["document_type"].widget.attrs["class"] = "form-select"
        self.fields["document_type"].widget.attrs["data-document-type-select"] = "true"
        self.fields["new_document_type"].widget.attrs["class"] = "form-control"
        self.fields["files"].widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned = super().clean()
        files = cleaned.get("files", [])
        new_name = cleaned.get("new_document_type", "").strip()
        selected_name = cleaned.get("document_type", "")
        resolved_name = new_name or ("" if selected_name == "__custom__" else selected_name)
        cleaned["resolved_document_name"] = resolved_name
        if files and not resolved_name:
            self.add_error("document_type", "Choose or add a document name for these files.")
        if files:
            for uploaded_file in files:
                extension = os.path.splitext(uploaded_file.name)[1].lower().lstrip(".")
                if extension not in DOCUMENT_EXTENSIONS:
                    self.add_error(
                        "files",
                        "Unsupported file type. Use PDF, image, ZIP, TXT, Office, CSV, JSON, or XML files.",
                    )
                    break
        return cleaned


class UniversalBankAccountForm(forms.ModelForm):
    class Meta:
        model = UniversalBankAccount
        fields = [
            "ifsc_code", "bank_name", "branch_name", "swift_bic", "country",
            "account_holder_name", "account_number", "account_type", "currency",
            "is_primary",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            else:
                field.widget.attrs["class"] = "form-control"
        self.fields["is_primary"].widget.attrs["class"] = "form-check-input"
        self.fields["account_number"].widget.attrs["autocomplete"] = "off"
        if self.instance and self.instance.pk and self.instance.ifsc_verified:
            for field_name in ("bank_name", "branch_name", "swift_bic", "country"):
                self.fields[field_name].widget.attrs["readonly"] = "readonly"

    def clean(self):
        cleaned = super().clean()
        ifsc = (cleaned.get("ifsc_code") or "").strip().upper()
        self.ifsc_lookup_warning = ""
        self.ifsc_directory_entry = None
        self.ifsc_verified = False
        if not ifsc:
            return cleaned
        try:
            result = lookup_ifsc(ifsc)
        except IFSCNotFound as error:
            self.add_error("ifsc_code", str(error))
            return cleaned
        except IFSCServiceUnavailable:
            self.ifsc_lookup_warning = "IFSC could not be verified right now. The details will be saved as unverified."
            cleaned["ifsc_code"] = ifsc
            return cleaned

        cleaned["ifsc_code"] = result["ifsc_code"]
        cleaned["bank_name"] = result["bank_name"] or cleaned.get("bank_name")
        cleaned["branch_name"] = result["branch_name"] or cleaned.get("branch_name")
        cleaned["swift_bic"] = result["swift_bic"] or cleaned.get("swift_bic")
        cleaned["country"] = "India" if result.get("country_code", "").startswith("IN") else cleaned.get("country")
        if result.get("country_code", "").startswith("IN") and not cleaned.get("currency"):
            cleaned["currency"] = "INR"
        self.ifsc_directory_entry = result.get("directory_entry")
        self.ifsc_verified = True
        return cleaned

    def save(self, commit=True):
        account = super().save(commit=False)
        account.ifsc_directory = self.ifsc_directory_entry
        account.ifsc_verified = self.ifsc_verified
        if commit:
            account.save()
        return account


class BaseUniversalBankAccountFormSet(BaseModelFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        primary_count = sum(
            1
            for form in self.forms
            if form.cleaned_data
            and not form.cleaned_data.get("DELETE")
            and form.cleaned_data.get("is_primary")
        )
        if primary_count > 1:
            raise forms.ValidationError("Choose only one primary bank account.")


UniversalBankAccountFormSet = modelformset_factory(
    UniversalBankAccount,
    form=UniversalBankAccountForm,
    formset=BaseUniversalBankAccountFormSet,
    extra=1,
    can_delete=False,
    max_num=10,
    validate_max=True,
)


class MemberRecordForm(forms.ModelForm):
    """Shared styling for records attached to a member and their society."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class", "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )


class MemberRegistrationDetailsForm(MemberRecordForm):
    class Meta:
        model = SocietyRegistrationDetails
        exclude = ("society", "member", "created_at", "updated_at")


class MemberBankLoanLienForm(MemberRecordForm):
    class Meta:
        model = SocietyBankLoanLien
        exclude = ("society", "member", "created_at", "updated_at")
        widgets = {name: forms.DateInput(attrs={"type": "date"}) for name in (
            "sanction_date", "maturity_date", "lien_start_date", "lien_release_date"
        )}


class MemberElectricityAccountForm(MemberRecordForm):
    class Meta:
        model = SocietyElectricityAccount
        exclude = ("society", "member", "created_at", "updated_at")


class MemberCookingGasAccountForm(MemberRecordForm):
    class Meta:
        model = SocietyCookingGasAccount
        exclude = ("society", "member", "created_at", "updated_at")
        widgets = {"connection_date": forms.DateInput(attrs={"type": "date"})}


MemberRegistrationDetailsFormSet = modelformset_factory(
    SocietyRegistrationDetails, form=MemberRegistrationDetailsForm, extra=1,
    can_delete=False, max_num=1, validate_max=True,
)
MemberBankLoanLienFormSet = modelformset_factory(
    SocietyBankLoanLien, form=MemberBankLoanLienForm, extra=1,
    can_delete=False, max_num=20, validate_max=True,
)
MemberElectricityAccountFormSet = modelformset_factory(
    SocietyElectricityAccount, form=MemberElectricityAccountForm, extra=1,
    can_delete=False, max_num=20, validate_max=True,
)
MemberCookingGasAccountFormSet = modelformset_factory(
    SocietyCookingGasAccount, form=MemberCookingGasAccountForm, extra=1,
    can_delete=False, max_num=20, validate_max=True,
)

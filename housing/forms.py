import json
from decimal import Decimal
from decimal import InvalidOperation
from django.utils import timezone

from django import forms
from django.forms import inlineformset_factory
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from societies.models import Society
from societies.models import SocietyConfig
from members.models import Member
from members.forms import AddressFieldsMixin
from societies.models import Address
from members.models import Structure
from members.models import Unit
from members.models import UnitOccupancy
from members.models import UnitOwnership
from billing.models import Bill
from billing.models import ChargeTemplate
from accounting.models import Account
from accounting.models import VoucherTemplate
from accounting.models import VoucherTemplateRow
from notifications.models import SocietyEmailSettings


class BootstrapModelForm(forms.ModelForm):
    """Apply bootstrap-friendly widgets for all model forms."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            css_class = "form-control"
            if isinstance(widget, forms.CheckboxInput):
                css_class = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                css_class = "form-select"
            existing = widget.attrs.get("class", "")
            widget.attrs["class"] = f"{existing} {css_class}".strip()


class BootstrapForm(forms.Form):
    """Apply bootstrap-friendly widgets for standard forms."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            css_class = "form-control"
            if isinstance(widget, forms.CheckboxInput):
                css_class = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                css_class = "form-select"
            existing = widget.attrs.get("class", "")
            widget.attrs["class"] = f"{existing} {css_class}".strip()


class SocietyForm(BootstrapModelForm):
    class Meta:
        model = Society
        fields = ["name", "registration_number", "address"]
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
        }


class SocietyEmailSettingsForm(BootstrapModelForm):
    smtp_password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password"},
            render_value=False,
        ),
        help_text=_("Leave blank to keep the currently stored password."),
        label=_("SMTP password"),
    )

    class Meta:
        model = SocietyEmailSettings
        fields = [
            "is_active",
            "provider_type",
            "smtp_host",
            "smtp_port",
            "smtp_username",
            "smtp_password",
            "use_tls",
            "use_ssl",
            "default_from_email",
            "default_reply_to",
            "daily_limit",
        ]

    override_fields = (
        "smtp_host",
        "smtp_port",
        "smtp_username",
        "smtp_password",
        "default_from_email",
        "default_reply_to",
        "daily_limit",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["provider_type"].initial = "SMTP"
        for field_name in ("smtp_host", "default_from_email"):
            self.fields[field_name].required = False
        self.fields["provider_type"].help_text = _(
            "SMTP is supported now. Other providers are reserved for later expansion."
        )

    def has_override_data(self):
        cleaned_data = getattr(self, "cleaned_data", {})
        for field_name in self.override_fields:
            value = cleaned_data.get(field_name)
            if value not in (None, "", []):
                return True
        return False

    def clean(self):
        cleaned_data = super().clean()
        override_enabled = cleaned_data.get("is_active")
        has_override_data = self.has_override_data()

        if override_enabled or has_override_data:
            if not cleaned_data.get("smtp_host"):
                self.add_error("smtp_host", _("SMTP host is required when override is enabled."))
            if not cleaned_data.get("default_from_email"):
                self.add_error(
                    "default_from_email",
                    _("From email is required when override is enabled."),
                )
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        smtp_password = self.cleaned_data.get("smtp_password")
        if smtp_password:
            instance.set_smtp_password(smtp_password)
        if commit:
            instance.save()
        return instance


class VoucherTemplateForm(BootstrapModelForm):
    class Meta:
        model = VoucherTemplate
        fields = [
            "voucher_type",
            "name",
            "narration",
            "payment_mode",
            "reference_number_pattern",
            "is_active",
            "is_pinned",
            "sort_order",
        ]
        widgets = {
            "narration": forms.Textarea(attrs={"rows": 3}),
            "sort_order": forms.NumberInput(attrs={"min": 0}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].help_text = _("A short label users can scan quickly.")
        self.fields["is_pinned"].help_text = _("Pinned templates appear first in quick actions.")


class VoucherTemplateRowForm(BootstrapModelForm):
    class Meta:
        model = VoucherTemplateRow
        fields = ["account", "unit", "side", "default_amount", "order"]
        widgets = {
            "default_amount": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "order": forms.NumberInput(attrs={"min": 0}),
        }

    def __init__(self, *args, **kwargs):
        society = kwargs.pop("society", None)
        self.society = society
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = (
            Account.objects.filter(society=society).order_by("name") if society else Account.objects.none()
        )
        self.fields["unit"].queryset = (
            Unit.objects.filter(structure__society=society)
            .select_related("structure__society")
            .order_by("identifier")
            if society
            else Unit.objects.none()
        )
        self.fields["side"].help_text = _("Choose whether this row should prefill on the debit or credit side.")
        for field in self.fields.values():
            widget = field.widget
            css_class = "form-control"
            if isinstance(widget, (forms.Select, forms.SelectMultiple)):
                css_class = "form-select"
            existing = widget.attrs.get("class", "")
            widget.attrs["class"] = f"{existing} {css_class}".strip()

    def clean(self):
        cleaned = super().clean()
        account = cleaned.get("account")
        unit = cleaned.get("unit")

        if account and not account.is_active:
            raise forms.ValidationError(_("Selected account is inactive."))

        if self.society and account and account.society_id != self.society.id:
            raise forms.ValidationError(_("Account must belong to the selected society."))

        if self.society and unit and unit.structure.society_id != self.society.id:
            raise forms.ValidationError(_("Unit must belong to the selected society."))

        return cleaned


VoucherTemplateRowFormSet = inlineformset_factory(
    VoucherTemplate,
    VoucherTemplateRow,
    form=VoucherTemplateRowForm,
    extra=2,
    can_delete=True,
)


class StructureForm(BootstrapModelForm):
    society_display = forms.CharField(
        label=_("Society"),
        required=False,
        disabled=True,
        widget=forms.TextInput(attrs={"readonly": "readonly"}),
        help_text=_("The society is automatically determined based on your current context."),
    )

    class Meta:
        model = Structure
        fields = ["society", "parent", "structure_type", "name", "display_order"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        society_id = self.initial.get("society")
        
        # Hide the actual society field
        if "society" in self.fields:
            self.fields["society"].widget = forms.HiddenInput()
        
        if society_id:
            # Get the society name for display
            try:
                society = Society.objects.get(id=society_id)
                self.fields["society_display"].initial = society.name
            except Society.DoesNotExist:
                self.fields["society_display"].initial = ""
            
            self.fields["society"].queryset = Society.objects.filter(id=society_id)
            self.fields["parent"].queryset = Structure.objects.filter(
                society_id=society_id
            )
        else:
            self.fields["society_display"].initial = ""
    
    def clean(self):
        cleaned_data = super().clean()
        # Remove society_display from cleaned data as it's not a model field
        cleaned_data.pop("society_display", None)
        return cleaned_data


class UnitForm(BootstrapModelForm):
    class Meta:
        model = Unit
        fields = [
            "structure",
            "unit_type",
            "identifier",
            "area_sqft",
            "chargeable_area_sqft",
            "is_active",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        society_id = self.initial.get("society")
        if society_id:
            self.fields["structure"].queryset = Structure.objects.filter(
                society_id=society_id
            )
        self.fields["area_sqft"].help_text = _("Can be greater than 300 sq ft.")
        self.fields["chargeable_area_sqft"].help_text = _(
            "Authoritative area used for per-sqft charges."
        )


class BulkUnitCreateForm(BootstrapForm):
    class NumberingStyle:
        CONTINUOUS = "continuous"
        FLOOR_BASED = "floor_based"
        choices = (
            (CONTINUOUS, _("Continuous")),
            (FLOOR_BASED, _("Floor based")),
        )

    structure = forms.ModelChoiceField(
        queryset=Structure.objects.none(),
        label=_("Structure"),
    )
    floors = forms.IntegerField(min_value=1, max_value=100, initial=10)
    units_per_floor = forms.IntegerField(min_value=1, max_value=100, initial=12)
    starting_floor = forms.IntegerField(
        min_value=0,
        max_value=999,
        initial=1,
        help_text=_("Grid starts from this floor number."),
    )
    starting_number = forms.IntegerField(
        min_value=1,
        max_value=999999,
        initial=1,
        help_text=_("First generated unit number."),
    )
    numbering_style = forms.ChoiceField(
        choices=NumberingStyle.choices,
        initial=NumberingStyle.CONTINUOUS,
    )
    default_unit_type = forms.ChoiceField(
        choices=Unit.UnitType.choices,
        initial=Unit.UnitType.FLAT,
        label=_("Default unit type"),
    )
    default_area_sqft = forms.DecimalField(
        required=False,
        min_value=Decimal("0"),
        decimal_places=2,
        max_digits=8,
        label=_("Default area (sq ft)"),
    )
    default_chargeable_area_sqft = forms.DecimalField(
        required=False,
        min_value=Decimal("0"),
        decimal_places=2,
        max_digits=8,
        label=_("Default chargeable area (sq ft)"),
    )
    units_json = forms.CharField(widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        society_id = self.initial.get("society")
        queryset = Structure.objects.select_related("society").order_by("name")
        if society_id:
            queryset = queryset.filter(society_id=society_id)
        self.fields["structure"].queryset = queryset

    def _clean_decimal_value(self, value, field_name):
        if value in (None, ""):
            return None
        try:
            decimal_value = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError):
            raise forms.ValidationError(
                _("Enter a valid number for %(field)s."),
                params={"field": self.fields[field_name].label},
            ) from None
        if decimal_value < 0:
            raise forms.ValidationError(
                _("%(field)s cannot be negative."),
                params={"field": self.fields[field_name].label},
            )
        return decimal_value.quantize(Decimal("0.01"))

    def clean(self):
        cleaned_data = super().clean()
        payload = cleaned_data.get("units_json")
        structure = cleaned_data.get("structure")

        if not payload:
            self.add_error("units_json", _("Generate a grid before saving."))
            return cleaned_data

        try:
            rows = json.loads(payload)
        except json.JSONDecodeError:
            self.add_error("units_json", _("Grid data is invalid. Please regenerate it."))
            return cleaned_data

        if not isinstance(rows, list) or not rows:
            self.add_error("units_json", _("Add at least one unit to save."))
            return cleaned_data

        normalized_units = []
        seen_identifiers = set()

        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                self.add_error("units_json", _("Grid row %(row)s is invalid.") % {"row": index})
                continue

            identifier = str(row.get("identifier", "")).strip()
            if not identifier:
                self.add_error(
                    "units_json",
                    _("Unit %(row)s is missing an identifier.") % {"row": index},
                )
                continue

            if identifier in seen_identifiers:
                self.add_error(
                    "units_json",
                    _("Duplicate identifier %(identifier)s in the grid.")
                    % {"identifier": identifier},
                )
                continue

            unit_type = row.get("unit_type") or cleaned_data.get("default_unit_type")
            valid_unit_types = {choice[0] for choice in Unit.UnitType.choices}
            if unit_type not in valid_unit_types:
                self.add_error(
                    "units_json",
                    _("Unit %(identifier)s has an invalid type.") % {"identifier": identifier},
                )
                continue

            try:
                floor_number = int(row.get("floor"))
            except (TypeError, ValueError):
                self.add_error(
                    "units_json",
                    _("Unit %(identifier)s is missing a valid floor.")
                    % {"identifier": identifier},
                )
                continue

            try:
                column_number = int(row.get("column"))
            except (TypeError, ValueError):
                column_number = index

            try:
                area_sqft = self._clean_decimal_value(row.get("area_sqft"), "default_area_sqft")
                chargeable_area_sqft = self._clean_decimal_value(
                    row.get("chargeable_area_sqft"),
                    "default_chargeable_area_sqft",
                )
            except forms.ValidationError as error:
                self.add_error(
                    "units_json",
                    _("Unit %(identifier)s: %(message)s")
                    % {"identifier": identifier, "message": error.messages[0]},
                )
                continue

            normalized_units.append(
                {
                    "identifier": identifier,
                    "unit_type": unit_type,
                    "floor": floor_number,
                    "column": column_number,
                    "area_sqft": area_sqft,
                    "chargeable_area_sqft": chargeable_area_sqft,
                    "is_active": bool(row.get("is_active", True)),
                }
            )
            seen_identifiers.add(identifier)

        if self.errors:
            return cleaned_data

        if structure:
            existing_identifiers = set(
                Unit.objects.filter(
                    structure=structure,
                    identifier__in=seen_identifiers,
                ).values_list("identifier", flat=True)
            )
            if existing_identifiers:
                duplicates = ", ".join(sorted(existing_identifiers))
                self.add_error(
                    "units_json",
                    _("These unit identifiers already exist in this structure: %(identifiers)s")
                    % {"identifiers": duplicates},
                )

        cleaned_data["grid_units"] = normalized_units
        return cleaned_data


class UnitOwnershipForm(BootstrapModelForm):
    class Meta:
        model = UnitOwnership
        fields = ["unit", "owner", "role", "start_date", "end_date"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        society_id = self.initial.get("society")
        if society_id:
            self.fields["unit"].queryset = Unit.objects.filter(
                structure__society_id=society_id
            )


class UnitOccupancyForm(BootstrapModelForm):
    class Meta:
        model = UnitOccupancy
        fields = ["unit", "occupant", "occupancy_type", "start_date", "end_date"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        society_id = self.initial.get("society")
        if society_id:
            self.fields["unit"].queryset = Unit.objects.filter(
                structure__society_id=society_id
            )


class MemberForm(AddressFieldsMixin, BootstrapModelForm):
    unit_number = forms.CharField(max_length=100, required=False, label=_("House / Flat / Unit No."))
    building_name = forms.CharField(max_length=200, required=False, label=_("Building / Society Name"))
    street_area = forms.CharField(max_length=255, required=False, label=_("Street / Road / Area"))
    landmark = forms.CharField(max_length=255, required=False)
    postal_code = forms.CharField(max_length=20, required=False, label=_("PIN / Postal Code"))
    post_office = forms.CharField(max_length=150, required=False)
    city = forms.CharField(max_length=150, required=False)
    district = forms.CharField(max_length=150, required=False)
    state = forms.CharField(max_length=150, required=False)
    country = forms.CharField(max_length=100, required=False, initial="India")
    address_type = forms.ChoiceField(choices=Address.AddressType.choices, required=False, initial=Address.AddressType.RESIDENTIAL)
    unit_search = forms.CharField(
        required=False,
        label=_("Unit Search"),
        help_text=_("Type to search units and select one result."),
    )

    class Meta:
        model = Member
        fields = [
            "society",
            "unit",
            "user",
            "full_name",
            "email",
            "phone",
            "unit_number", "building_name", "street_area", "landmark", "postal_code",
            "post_office", "city", "district", "state", "country",
            "address_type",
            "role",
            "status",
            "receivable_account",
            "start_date",
            "end_date",
        ]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, society=None, current_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        selected_society = society or self.initial.get("society")
        selected_society_id = getattr(selected_society, "pk", selected_society)
        self.selected_society_id = selected_society_id
        self.selected_role = (
            self.data.get("role")
            or self.initial.get("role")
            or getattr(self.instance, "role", "")
        )
        self.fields["unit"].widget = forms.HiddenInput()
        self.fields["status"].initial = Member.MemberStatus.ACTIVE
        self.fields["start_date"].initial = self.initial.get("start_date") or timezone.localdate()
        self.fields["start_date"].required = False
        if selected_society_id:
            self.fields["society"].queryset = Society.objects.filter(pk=selected_society_id)
            self.fields["society"].initial = selected_society_id
            self.fields["society"].disabled = True
            self.fields["unit"].queryset = Unit.objects.filter(structure__society_id=selected_society_id).only("id")
            self._configure_receivable_field(selected_society_id)
        else:
            self.fields["society"].queryset = Society.objects.only("id", "name").order_by("name")
            self.fields["receivable_account"].queryset = Account.objects.none()
            self.fields["receivable_account"].required = False
            self.fields["receivable_account"].widget.attrs["disabled"] = True

        # Keep the optional user field lightweight on initial render.
        from housing_accounting.users.models import User
        self.fields["user"].queryset = (
            User.objects.filter(is_active=True)
            .only("id", "name", "email", "is_active")
            .order_by("name", "email")
        )
        self.fields["user"].required = False
        if current_user is not None and not getattr(current_user, "is_superuser", False):
            self.fields["user"].help_text = _("Select a user if this member should be linked to an existing account.")

        if self.instance and self.instance.pk and self.instance.unit_id:
            self.fields["unit_search"].initial = self.instance.unit.identifier
        self._init_address_fields(self.instance.address if self.instance and self.instance.pk else None)
        if self.instance and self.instance.pk and self.instance.address_id:
            self.fields["address_type"].initial = self.instance.address.address_type

        self.fields["full_name"].widget.attrs.setdefault("placeholder", _("Enter member name"))
        self.fields["email"].widget.attrs.setdefault("placeholder", _("name@example.com"))
        self.fields["phone"].widget.attrs.setdefault("placeholder", _("Optional phone number"))
        self.fields["receivable_account"].empty_label = _("Choose receivable account")

    def save(self, commit=True):
        member = super().save(commit=False)
        if commit:
            member.save()
            if any(self.cleaned_data.get(field) for field in self.address_fields if field != "country"):
                address = self._save_address(
                    member.society, member.address_id,
                    self.cleaned_data.get("address_type") or Address.AddressType.RESIDENTIAL,
                )
                member.address = address
                member.save(update_fields=["address"])
                if address:
                    member.addresses.add(address)
            self.save_m2m()
        return member

    def _configure_receivable_field(self, selected_society_id):
        receivable_queryset = Account.objects.filter(
            society_id=selected_society_id,
            account_type=Account.AccountType.ASSET,
            is_active=True,
        ).only("id", "name", "society_id", "code", "sub_type", "is_member_related")
        if str(self.selected_role) == Member.MemberRole.OWNER:
            self.fields["receivable_account"].queryset = receivable_queryset.order_by("name")
            if not self.initial.get("receivable_account") and not self.data.get("receivable_account"):
                preferred_account = receivable_queryset.filter(code="1.5.1").order_by("name").first()
                if preferred_account is None:
                    preferred_account = (
                        receivable_queryset.filter(
                            Q(name__icontains="member receivable")
                            | Q(name__icontains="maintenance due")
                            | Q(name__icontains="receivable")
                            | Q(sub_type=Account.SubType.MEMBER)
                            | Q(is_member_related=True)
                        )
                        .order_by("-is_member_related", "name")
                        .first()
                    )
                if preferred_account is None:
                    preferred_account = receivable_queryset.order_by("name").first()
                if preferred_account is not None:
                    self.fields["receivable_account"].initial = preferred_account.pk
            self.fields["receivable_account"].required = False
            self.fields["receivable_account"].widget.attrs.pop("disabled", None)
        else:
            self.fields["receivable_account"].queryset = receivable_queryset.order_by("name")
            self.fields["receivable_account"].required = False
            self.fields["receivable_account"].widget.attrs["disabled"] = True
            self.fields["receivable_account"].initial = None

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get("status"):
            cleaned_data["status"] = Member.MemberStatus.ACTIVE
        if not cleaned_data.get("start_date"):
            cleaned_data["start_date"] = timezone.localdate()
        role = cleaned_data.get("role") or self.selected_role
        if role != Member.MemberRole.OWNER:
            cleaned_data["receivable_account"] = None
        elif not cleaned_data.get("receivable_account") and self.selected_society_id:
            receivable_queryset = Account.objects.filter(
                society_id=self.selected_society_id,
                account_type=Account.AccountType.ASSET,
                is_active=True,
            )
            cleaned_data["receivable_account"] = (
                receivable_queryset.filter(code="1.5.1").order_by("name").first()
                or receivable_queryset.filter(
                    Q(name__icontains="member receivable")
                    | Q(name__icontains="maintenance due")
                    | Q(name__icontains="receivable")
                    | Q(sub_type=Account.SubType.MEMBER)
                    | Q(is_member_related=True)
                )
                .order_by("-is_member_related", "name")
                .first()
                or receivable_queryset.order_by("name").first()
            )
        return cleaned_data


class ChargeTemplateForm(BootstrapModelForm):
    class Meta:
        model = ChargeTemplate
        fields = [
            "society",
            "name",
            "description",
            "charge_type",
            "rate",
            "frequency",
            "due_days",
            "late_fee_percent",
            "effective_from",
            "effective_to",
            "income_account",
            "receivable_account",
            "is_active",
        ]
        widgets = {
            "effective_from": forms.DateInput(attrs={"type": "date"}),
            "effective_to": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        society_id = self.initial.get("society")
        if society_id:
            self.fields["income_account"].queryset = Account.objects.filter(
                society_id=society_id,
                category__account_type="INCOME",
            ).order_by("name")
            self.fields["receivable_account"].queryset = Account.objects.filter(
                society_id=society_id,
                category__account_type="ASSET",
            ).order_by("name")
        self.fields["rate"].help_text = _("Use flat rate or per-sqft rate based on charge type.")


class BillingGenerationForm(BootstrapForm):
    society = forms.ModelChoiceField(queryset=Society.objects.all())
    period_start = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    period_end = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    bill_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        cleaned = super().clean()
        period_start = cleaned.get("period_start")
        period_end = cleaned.get("period_end")
        bill_date = cleaned.get("bill_date")
        if period_start and period_end and period_end < period_start:
            raise forms.ValidationError("Period end date cannot be before period start date.")
        if period_start and bill_date and bill_date < period_start:
            raise forms.ValidationError("Bill date cannot be before period start date.")
        return cleaned


class MemberAddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = [
            "address_type", "street_area",
            "landmark", "postal_code", "post_office", "city", "district",
            "state", "country",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
        self.fields["country"].initial = self.fields["country"].initial or "India"


MemberAddressFormSet = forms.modelformset_factory(
    Address,
    form=MemberAddressForm,
    extra=1,
    can_delete=True,
    max_num=20,
    validate_max=True,
)


class ReceiptPostingForm(BootstrapForm):
    society = forms.ModelChoiceField(queryset=Society.objects.all())
    member = forms.ModelChoiceField(queryset=Member.objects.none())
    bill = forms.ModelChoiceField(queryset=Bill.objects.none())
    receipt_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    payment_mode = forms.ChoiceField(
        choices=(
            ("CASH", "Cash"),
            ("BANK_TRANSFER", "Bank Transfer"),
            ("CHEQUE", "Cheque"),
            ("UPI", "UPI"),
            ("CARD", "Card"),
            ("OTHER", "Other"),
        )
    )
    reference_number = forms.CharField(required=False)
    deposited_account = forms.ModelChoiceField(queryset=Account.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        society = None
        if self.is_bound:
            society_id = self.data.get("society")
            if society_id:
                society = Society.objects.filter(pk=society_id).first()
        else:
            society = self.initial.get("society")
        if society:
            self.fields["member"].queryset = Member.objects.filter(
                society=society,
                status=Member.MemberStatus.ACTIVE,
            ).order_by("full_name")
            self.fields["bill"].queryset = Bill.objects.filter(
                society=society,
                status__in=(Bill.BillStatus.OPEN, Bill.BillStatus.PARTIAL, Bill.BillStatus.OVERDUE),
            ).order_by("-due_date", "-id")
            self.fields["deposited_account"].queryset = Account.objects.filter(
                society=society,
                category__account_type="ASSET",
            ).order_by("name")

    def clean(self):
        cleaned = super().clean()
        payment_mode = cleaned.get("payment_mode")
        reference = (cleaned.get("reference_number") or "").strip()
        amount = cleaned.get("amount") or Decimal("0.00")
        bill = cleaned.get("bill")
        member = cleaned.get("member")
        if payment_mode != "CASH" and not reference:
            raise forms.ValidationError("Reference number is required for non-cash receipts.")
        if bill and member and bill.member_id != member.id:
            raise forms.ValidationError("Bill must belong to selected member.")
        if bill and amount > bill.outstanding_amount:
            raise forms.ValidationError("Receipt amount cannot exceed bill outstanding amount.")
        return cleaned


class SocietyUserCreationForm(BootstrapForm):
    """Form for creating a new user and granting them access to a society."""
    
    email = forms.EmailField(
        label=_("Email"),
        help_text=_("Email address for the new user."),
    )
    password = forms.CharField(
        label=_("Password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=_("Initial password for the user."),
    )
    password_confirm = forms.CharField(
        label=_("Confirm Password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    role = forms.ChoiceField(
        label=_("Role"),
        choices=[
            ("viewer", _("Viewer - Read-only access")),
            ("member", _("Member - Participate with limited change access")),
            ("accountant", _("Accountant - Handle accounting and billing")),
            ("admin", _("Admin - Manage society users and operations")),
            ("owner", _("Owner - Full control and governance")),
        ],
        help_text=_("Assign the user's initial role in this society."),
    )
    first_name = forms.CharField(
        label=_("First Name"),
        required=False,
        help_text=_("Optional: User's first name."),
    )
    last_name = forms.CharField(
        label=_("Last Name"),
        required=False,
        help_text=_("Optional: User's last name."),
    )
    
    def __init__(self, *args, society=None, current_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.society = society
        self.current_user = current_user
    
    def clean_email(self):
        email = self.cleaned_data.get("email", "").lower().strip()
        from housing_accounting.users.models import User
        
        # Check if user already exists
        existing_user = User.objects.filter(email=email).first()
        
        if existing_user and self.society:
            # Check if user already has membership in this society
            from societies.models import Membership
            existing_membership = Membership.objects.filter(
                user=existing_user,
                society=self.society,
            ).exists()
            if existing_membership:
                raise forms.ValidationError(
                    _("This user already has access to this society.")
                )
        
        return email
    
    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        password_confirm = cleaned_data.get("password_confirm")
        
        if password and password_confirm and password != password_confirm:
            self.add_error("password_confirm", _("Passwords do not match."))
        
        if password and len(password) < 8:
            self.add_error("password", _("Password must be at least 8 characters."))
        
        return cleaned_data


class UpdateMembershipForm(BootstrapForm):
    """Form for updating membership role and status."""
    
    role = forms.ChoiceField(
        label=_("Role"),
        choices=[
            ("viewer", _("Viewer - Read-only access")),
            ("member", _("Member - Participate with limited change access")),
            ("accountant", _("Accountant - Handle accounting and billing")),
            ("admin", _("Admin - Manage society users and operations")),
            ("owner", _("Owner - Full control and governance")),
        ],
        help_text=_("Update user's role in this society."),
    )
    is_active = forms.BooleanField(
        label=_("Active"),
        required=False,
        help_text=_("Uncheck to deactivate the user's access."),
    )
    
    def __init__(self, *args, society=None, current_user=None, membership=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.society = society
        self.current_user = current_user
        self.membership = membership


class SocietyConfigForm(BootstrapModelForm):
    """ModelForm for editing a society's share/fee/preference configuration."""

    class Meta:
        model = SocietyConfig
        fields = [
            "share_value",
            "default_share_count",
            "entrance_fee",
            "transfer_fee",
            "premium_amount",
            "allow_multiple_nominees",
            "require_approval",
            "auto_generate_vouchers",
        ]
        widgets = {
            "share_value": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "default_share_count": forms.NumberInput(attrs={"min": 0}),
            "entrance_fee": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "transfer_fee": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "premium_amount": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "allow_multiple_nominees": forms.CheckboxInput(),
            "require_approval": forms.CheckboxInput(),
            "auto_generate_vouchers": forms.CheckboxInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Enforce non-negative bounds at the form layer as a defense-in-depth
        # measure (the model also validates this in clean()).
        self.fields["share_value"].min_value = Decimal("0")
        self.fields["entrance_fee"].min_value = Decimal("0")
        self.fields["transfer_fee"].min_value = Decimal("0")
        self.fields["premium_amount"].min_value = Decimal("0")
        self.fields["default_share_count"].min_value = 0


class SocietyProfileForm(BootstrapForm):
    """Plain (non-model) form for editing society profile fields.

    Uses a regular Form rather than a ModelForm so that only the explicitly
    whitelisted fields can ever be written back to the Society instance.
    """

    name = forms.CharField(
        max_length=200,
        label=_("Society Name"),
        help_text=_("Official name of the housing society."),
    )
    registration_number = forms.CharField(
        required=False,
        max_length=100,
        label=_("Registration Number"),
        help_text=_("Official society registration number, if available."),
    )
    address = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        label=_("Address"),
        help_text=_("Postal address of the society."),
    )

"""
Forms for nominee management.
"""
from django import forms
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError

from members.models.model_Nominee import Nominee
from societies.models import Address


class NomineeForm(forms.ModelForm):
    """Form for creating/updating nominees."""
    
    class Meta:
        model = Nominee
        fields = ['name', 'relationship', 'percentage', 'priority_order', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'relationship': forms.TextInput(attrs={'class': 'form-control'}),
            'percentage': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'max': '100'
            }),
            'priority_order': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '1'
            }),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        help_texts = {
            'percentage': _("Percentage of shares (0-100)"),
            'priority_order': _("Priority order (1 = highest)"),
            'is_active': _("Uncheck to deactivate nominee"),
        }
    
    def __init__(self, *args, **kwargs):
        self.member = kwargs.pop('member', None)
        super().__init__(*args, **kwargs)
        
        if self.instance.pk:
            # Editing existing nominee
            self.member = self.instance.member
    
    def clean(self):
        cleaned_data = super().clean()
        percentage = cleaned_data.get('percentage')
        priority_order = cleaned_data.get('priority_order')
        is_active = cleaned_data.get('is_active', True)
        
        if self.member and is_active:
            # Check total percentage of active nominees
            active_nominees = Nominee.objects.filter(
                member=self.member,
                is_active=True
            ).exclude(pk=self.instance.pk if self.instance.pk else None)
            
            total_percentage = sum(n.percentage for n in active_nominees)
            if percentage and total_percentage + percentage > 100:
                raise ValidationError(
                    _("Total nominee percentage cannot exceed 100%. "
                      "Current total: %(current)s%, adding: %(adding)s%") % {
                        'current': total_percentage,
                        'adding': percentage
                    }
                )
            
            # Check priority order uniqueness
            if priority_order:
                conflicting = Nominee.objects.filter(
                    member=self.member,
                    is_active=True,
                    priority_order=priority_order
                ).exclude(pk=self.instance.pk if self.instance.pk else None)
                
                if conflicting.exists():
                    raise ValidationError(
                        _("Priority order %(order)s is already in use by another active nominee.") % {
                            'order': priority_order
                        }
                    )
        
        return cleaned_data
    
    def save(self, commit=True):
        if self.member and not self.instance.pk:
            self.instance.member = self.member
        
        return super().save(commit)


class AddressFieldsMixin:
    """Shared address inputs used by society and member forms."""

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

    address_fields = ("unit_number", "building_name", "street_area", "landmark", "postal_code", "post_office", "city", "district", "state", "country")

    def _init_address_fields(self, address):
        if not address:
            return
        for field in self.address_fields:
            self.fields[field].initial = getattr(address, field, "")

    def _save_address(self, society, address_id, address_type):
        values = {field: self.cleaned_data.get(field, "") for field in self.address_fields}
        if not any(value for field, value in values.items() if field != "country"):
            return None
        if address_id:
            address = Address.objects.get(pk=address_id, society=society)
            for field, value in values.items():
                setattr(address, field, value)
            address.address_type = address_type
            address.save()
            return address
        return Address.objects.create(society=society, address_type=address_type, **values)

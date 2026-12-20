from django import forms

from .models import Vendor


class VendorForm(forms.ModelForm):
    class Meta:
        model = Vendor
        exclude = ["society", "created_at", "updated_at"]
        widgets = {
            "registration_date": forms.DateInput(attrs={"type": "date"}),
            "cancellation_date": forms.DateInput(attrs={"type": "date"}),
            "principal_place": forms.Textarea(attrs={"rows": 3}),
            "nature_of_business": forms.Textarea(attrs={"rows": 2}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(field.widget, forms.Select):
                css = "form-select"
            else:
                css = "form-control"
            field.widget.attrs["class"] = (field.widget.attrs.get("class", "") + " " + css).strip()
        self.fields["gstin"].widget.attrs.update({"maxlength": "15", "style": "text-transform: uppercase"})

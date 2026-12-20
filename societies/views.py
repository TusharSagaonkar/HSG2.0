from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse, FileResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from django.db.models import Q, Count
from django.db.utils import DatabaseError
from django.forms import ModelForm
from django import forms
from django.views.decorators.http import require_GET
import json
import re
from datetime import timedelta
from urllib.error import URLError
from urllib.request import Request, urlopen
from django.utils import timezone

from societies.models import Society
from housing_accounting.selection import get_selected_scope
from societies.services import get_accessible_societies_qs
from societies.models import (
    Address, PostalCodeLookup, SocietyRegistrationDetails,
    UniversalBankAccount, UniversalDocument,
)
from societies.forms import DocumentUploadForm, UniversalBankAccountFormSet
from societies.document_service import save_uploaded_documents
from societies.services import save_universal_bank_account_formset
from societies.ifsc_service import IFSCNotFound, IFSCServiceUnavailable, lookup_ifsc


class SocietyForm(ModelForm):
    """Form for creating and updating societies."""
    
    class Meta:
        model = Society
        fields = [
            'name', 'registration_number', 'address', 'unit_number', 'building_name',
            'street_area', 'landmark', 'postal_code', 'post_office', 'city',
            'district', 'state', 'country',
        ]
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter society name',
            }),
            'registration_number': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter registration number',
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Enter complete address',
            }),
        }

    unit_number = forms.CharField(max_length=100, required=False, label="House / Flat / Unit No.")
    building_name = forms.CharField(max_length=200, required=False, label="Building / Society Name")
    street_area = forms.CharField(max_length=255, required=False, label="Street / Road / Area")
    landmark = forms.CharField(max_length=255, required=False)
    postal_code = forms.CharField(max_length=20, required=False, label="PIN / Postal Code")
    post_office = forms.CharField(max_length=150, required=False)
    city = forms.CharField(max_length=150, required=False)
    district = forms.CharField(max_length=150, required=False)
    state = forms.CharField(max_length=150, required=False)
    country = forms.CharField(max_length=100, required=False, initial="India")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in ("unit_number", "building_name", "street_area", "landmark", "postal_code", "post_office", "city", "district", "state", "country"):
            self.fields[field_name].widget.attrs["class"] = "form-control"
        address = getattr(self.instance, "structured_address", None)
        if address:
            for field in ("unit_number", "building_name", "street_area", "landmark", "postal_code", "post_office", "city", "district", "state", "country"):
                self.fields[field].initial = getattr(address, field)

    def save(self, commit=True):
        society = super().save(commit=commit)
        if commit:
            existing_address = getattr(society, "structured_address", None)
            fields = ("unit_number", "building_name", "street_area", "landmark", "postal_code", "post_office", "city", "district", "state", "country")
            values = {
                field: (
                    self.cleaned_data.get(field, "")
                    if field in self.data or not existing_address
                    else getattr(existing_address, field)
                )
                for field in fields
            }
            if any(value for field, value in values.items() if field != "country"):
                address = Address.objects.filter(
                    pk=society.structured_address_id, society=society
                ).first()
                if address:
                    for field, value in values.items():
                        setattr(address, field, value)
                    address.save()
                else:
                    address = Address.objects.create(
                        **values, society=society,
                        address_type=Address.AddressType.REGISTERED,
                    )
                society.structured_address = address
                society.save(update_fields=["structured_address"])
            elif society.structured_address_id:
                society.structured_address = None
                society.save(update_fields=["structured_address"])
            details, _ = SocietyRegistrationDetails.objects.get_or_create(society=society, member=None)
            details.registered_name = society.name
            details.registration_number = society.registration_number or ""
            details.save(update_fields=["registered_name", "registration_number", "updated_at"])
        return society


@login_required
@require_GET
def pincode_lookup(request, pin_code):
    if not re.fullmatch(r"\d{6}", pin_code):
        return JsonResponse({"error": "Enter a valid six-digit Indian PIN code."}, status=400)
    try:
        cached = PostalCodeLookup.objects.filter(pin_code=pin_code).first()
    except DatabaseError:
        # Keep lookup usable while a deployment has not applied the cache migration.
        cached = None
    if cached and cached.post_offices and cached.fetched_at >= timezone.now() - timedelta(days=365):
        return JsonResponse({"pin_code": pin_code, "district": cached.district, "state": cached.state, "post_offices": cached.post_offices, "cached": True})

    try:
        request_obj = Request(
            f"https://api.postalpincode.in/pincode/{pin_code}",
            headers={"User-Agent": "Housynk/1.0 address lookup"},
        )
        with urlopen(request_obj, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
        result = payload[0] if isinstance(payload, list) and payload else {}
        if result.get("Status") != "Success" or not result.get("PostOffice"):
            return JsonResponse({"error": "No post offices were found for this PIN code."}, status=404)
        offices = [
            {"name": item.get("Name", ""), "district": item.get("District", ""), "state": item.get("State", ""), "block": item.get("Block", "")}
            for item in result["PostOffice"]
        ]
        first = offices[0]
        try:
            cache, _ = PostalCodeLookup.objects.update_or_create(
                pin_code=pin_code,
                defaults={"post_offices": offices, "district": first["district"], "state": first["state"]},
            )
            district, state = cache.district, cache.state
        except DatabaseError:
            # Return live provider data even when the optional cache table is unavailable.
            district, state = first["district"], first["state"]
        return JsonResponse({"pin_code": pin_code, "district": district, "state": state, "post_offices": offices, "cached": False})
    except (URLError, TimeoutError, OSError, ValueError, IndexError, TypeError):
        if cached and cached.post_offices:
            return JsonResponse({"pin_code": pin_code, "district": cached.district, "state": cached.state, "post_offices": cached.post_offices, "cached": True, "stale": True})
        return JsonResponse({"error": "PIN lookup is temporarily unavailable. You can enter the address manually."}, status=503)


@login_required
@require_GET
def ifsc_lookup_view(request, ifsc_code):
    try:
        data = lookup_ifsc(ifsc_code)
    except IFSCNotFound as error:
        return JsonResponse({"error": str(error)}, status=404)
    except IFSCServiceUnavailable as error:
        return JsonResponse({"error": str(error)}, status=503)
    return JsonResponse({key: value for key, value in data.items() if key != "directory_entry"})


@login_required
@require_GET
def document_download(request, pk):
    selected_society, _ = get_selected_scope(request)
    if not selected_society:
        return HttpResponse(status=404)
    accessible = get_accessible_societies_qs(request.user).filter(pk=selected_society.pk)
    document = get_object_or_404(
        UniversalDocument.objects.filter(society__in=accessible), pk=pk
    )
    return FileResponse(
        document.file.open("rb"),
        as_attachment=True,
        filename=document.original_filename,
        content_type="application/octet-stream",
    )


@login_required
@require_http_methods(["POST"])
def bank_account_delete(request, pk):
    selected_society, _ = get_selected_scope(request)
    if not selected_society:
        return HttpResponse(status=404)
    accessible = get_accessible_societies_qs(request.user).filter(pk=selected_society.pk)
    account = get_object_or_404(
        UniversalBankAccount.objects.filter(society__in=accessible), pk=pk
    )
    account.delete()
    return HttpResponse(status=204)


def _society_bank_formset(request, society=None):
    return UniversalBankAccountFormSet(
        data=(
            request.POST
            if request.method == "POST" and "bank_accounts-TOTAL_FORMS" in request.POST
            else None
        ),
        queryset=(society.bank_accounts.all() if society else UniversalBankAccount.objects.none()),
        prefix="bank_accounts",
    )


@login_required
@require_http_methods(["GET"])
def society_list(request):
    """List all societies with search and filter capabilities."""
    search_query = request.GET.get('search', '').strip()
    
    selected_society, _ = get_selected_scope(request)
    societies = get_accessible_societies_qs(request.user).select_related('created_by')
    societies = societies.filter(pk=selected_society.pk) if selected_society else societies.none()
    
    if search_query:
        societies = societies.filter(
            Q(name__icontains=search_query) |
            Q(registration_number__icontains=search_query) |
            Q(address__icontains=search_query)
        )
    
    societies = societies.order_by('-created_at')
    
    # If HTMX request, return only the table partial
    if request.headers.get('HX-Request'):
        return render(request, 'societies/_society_table.html', {
            'societies': societies,
        })
    
    return render(request, 'societies/society_list.html', {
        'societies': societies,
    })


@login_required
@require_http_methods(["GET"])
def society_detail(request, pk):
    """Display detailed information about a society."""
    selected_society, _ = get_selected_scope(request)
    society = get_object_or_404(
        get_accessible_societies_qs(request.user).filter(pk=selected_society.pk)
        if selected_society
        else Society.objects.none(),
        pk=pk,
    )
    
    # If HTMX request, return only the detail content
    if request.headers.get('HX-Request'):
        return render(request, 'societies/_society_detail_partial.html', {
            'society': society,
        })
    
    return render(request, 'societies/society_detail.html', {
        'society': society,
    })


@login_required
@require_http_methods(["GET", "POST"])
def society_create(request):
    """Create a new society."""
    document_form = DocumentUploadForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        prefix="documents",
        form_key="SOCIETY",
    )
    bank_formset = _society_bank_formset(request)
    if request.method == 'POST':
        form = SocietyForm(request.POST)
        if form.is_valid() and document_form.is_valid() and (
            not bank_formset.is_bound or bank_formset.is_valid()
        ):
            society = form.save(commit=False)
            society.created_by = request.user
            society.save()
            form.save(commit=True)
            save_uploaded_documents(document_form, society, request.user, society=society)
            save_universal_bank_account_formset(bank_formset, society, request.user)
            messages.success(request, f'Society "{society.name}" created successfully!')
            if request.POST.get("bank_action") == "save_add_another":
                destination = f"{reverse('societies:society-update', kwargs={'pk': society.pk})}#society-bank-accounts"
                if request.headers.get("HX-Request"):
                    response = HttpResponse(status=204)
                    response["HX-Redirect"] = destination
                    return response
                return redirect(destination)
            
            # For HTMX requests, return success response
            if request.headers.get('HX-Request'):
                response = HttpResponse(status=204)
                response['HX-Redirect'] = f'/societies/'
                return response
            
            return redirect('societies:society-list')
        else:
            # For HTMX requests, return form with errors
            if request.headers.get('HX-Request'):
                return render(request, 'societies/society_form.html', {
                    'form': form,
                    'document_upload_form': document_form,
                    'society_documents': [],
                    'bank_account_formset': bank_formset,
                }, status=400)
    else:
        form = SocietyForm()
    
    return render(request, 'societies/society_form.html', {
        'form': form,
        'document_upload_form': document_form,
        'society_documents': [],
        'bank_account_formset': bank_formset,
    })


@login_required
@require_http_methods(["GET", "POST"])
def society_update(request, pk):
    """Update an existing society."""
    society = get_object_or_404(Society, pk=pk)
    document_form = DocumentUploadForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        prefix="documents",
        society=society,
        form_key="SOCIETY",
    )
    bank_formset = _society_bank_formset(request, society)
    
    if request.method == 'POST':
        form = SocietyForm(request.POST, instance=society)
        if form.is_valid() and document_form.is_valid() and (
            not bank_formset.is_bound or bank_formset.is_valid()
        ):
            form.save()
            save_uploaded_documents(document_form, society, request.user, society=society)
            save_universal_bank_account_formset(bank_formset, society, request.user)
            messages.success(request, f'Society "{society.name}" updated successfully!')
            if request.POST.get("bank_action") == "save_add_another":
                destination = f"{reverse('societies:society-update', kwargs={'pk': society.pk})}#society-bank-accounts"
                if request.headers.get("HX-Request"):
                    response = HttpResponse(status=204)
                    response["HX-Redirect"] = destination
                    return response
                return redirect(destination)
            
            # For HTMX requests, return success response
            if request.headers.get('HX-Request'):
                response = HttpResponse(status=204)
                response['HX-Redirect'] = f'/societies/{society.pk}/'
                return response
            
            return redirect('societies:society-detail', pk=society.pk)
        else:
            # For HTMX requests, return form with errors
            if request.headers.get('HX-Request'):
                return render(request, 'societies/society_form.html', {
                    'form': form,
                    'document_upload_form': document_form,
                    'society_documents': society.universal_documents.all(),
                    'bank_account_formset': bank_formset,
                    'society': society,
                }, status=400)
    else:
        form = SocietyForm(instance=society)
    
    return render(request, 'societies/society_form.html', {
        'form': form,
        'document_upload_form': document_form,
        'society_documents': society.universal_documents.all(),
        'bank_account_formset': bank_formset,
        'society': society,
    })


@login_required
@require_http_methods(["DELETE"])
def society_delete(request, pk):
    """Delete a society."""
    society = get_object_or_404(Society, pk=pk)
    society_name = society.name
    
    try:
        society.delete()
        messages.success(request, f'Society "{society_name}" deleted successfully!')
        
        # For HTMX requests
        if request.headers.get('HX-Request'):
            response = HttpResponse(status=204)
            response['HX-Redirect'] = '/societies/'
            return response
        
        return redirect('societies:society-list')
    except Exception as e:
        messages.error(request, f'Error deleting society: {str(e)}')
        return JsonResponse({'error': str(e)}, status=400)


@login_required
@require_http_methods(["POST"])
def validate_field(request):
    """AJAX endpoint for real-time field validation."""
    field_name = request.POST.get('field')
    field_value = request.POST.get(field_name, '').strip()
    
    errors = []
    
    if field_name == 'name':
        if not field_value:
            errors.append('Society name is required.')
        elif len(field_value) < 3:
            errors.append('Society name must be at least 3 characters long.')
        elif Society.objects.filter(name__iexact=field_value).exists():
            errors.append('A society with this name already exists.')
    
    elif field_name == 'registration_number':
        if field_value and Society.objects.filter(registration_number=field_value).exists():
            errors.append('This registration number is already in use.')
    
    if errors:
        return HttpResponse(
            '<div class="invalid-feedback d-block">' + '<br>'.join(errors) + '</div>',
            status=400
        )
    
    return HttpResponse(
        '<div class="valid-feedback d-block"><i class="fas fa-check"></i> Looks good!</div>',
        status=200
    )


@login_required
@require_http_methods(["GET"])
def society_config(request, pk):
    """Return society configuration partial for HTMX."""
    society = get_object_or_404(Society, pk=pk)
    
    return render(request, 'societies/_society_config.html', {
        'society': society,
    })


@login_required
@require_http_methods(["GET"])
def society_stats(request, pk):
    """Return statistics for a society."""
    society = get_object_or_404(Society, pk=pk)
    stat_type = request.GET.get('stat', 'members')
    
    # Placeholder stats - replace with actual queries
    stats = {
        'members': 0,  # society.members.count() if the relation exists
        'units': 0,    # society.units.count() if the relation exists
        'shares': 0,   # society.shares.count() if the relation exists
    }
    
    return HttpResponse(str(stats.get(stat_type, 0)))


@login_required
@require_http_methods(["GET"])
def society_activity(request, pk):
    """Return recent activity for a society."""
    society = get_object_or_404(Society, pk=pk)
    
    # Placeholder activity - replace with actual activity log
    activities = [
        {
            'icon': 'fa-user-plus',
            'text': 'Society created',
            'time': society.created_at,
            'color': 'primary'
        }
    ]
    
    if not activities:
        return HttpResponse(
            '<div class="text-center text-muted py-3">'
            '<i class="fas fa-inbox fa-2x mb-2"></i>'
            '<p>No recent activity</p>'
            '</div>'
        )
    
    html = '<div class="timeline">'
    for activity in activities:
        html += f'''
        <div class="timeline-item">
            <div class="timeline-marker bg-{activity['color']}">
                <i class="fas {activity['icon']}"></i>
            </div>
            <div class="timeline-content">
                <p class="mb-1">{activity['text']}</p>
                <small class="text-muted">{activity['time'].strftime('%b %d, %Y - %I:%M %p')}</small>
            </div>
        </div>
        '''
    html += '</div>'
    
    return HttpResponse(html)

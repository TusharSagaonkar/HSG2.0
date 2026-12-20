import json
import time

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import VendorForm
from .models import Vendor
from .services.gst_portal import GSTPortalClient, GSTPortalUnavailable


@login_required
def vendor_list(request):
    society = getattr(request, "current_society", None)
    vendors = Vendor.objects.filter(society=society) if society else Vendor.objects.none()
    query = request.GET.get("q", "").strip()
    if query:
        vendors = vendors.filter(name__icontains=query) | vendors.filter(gstin__icontains=query)
    return render(request, "vendors/vendor_list.html", {"vendors": vendors, "query": query})


@login_required
def vendor_form(request, pk=None):
    society = getattr(request, "current_society", None)
    if society is None:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied("Select a society before managing vendors.")
    vendor = get_object_or_404(Vendor, pk=pk, society=society) if pk else None
    form = VendorForm(request.POST or None, instance=vendor)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.society = society
        saved.save()
        messages.success(request, "Vendor saved.")
        return redirect("vendors:list")
    return render(request, "vendors/vendor_form.html", {"form": form, "vendor": vendor})


@login_required
def gst_captcha(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    try:
        image, cookies = GSTPortalClient().fetch_captcha()
    except GSTPortalUnavailable as exc:
        return JsonResponse({"error": str(exc)}, status=502)
    request.session["vendor_gst_cookies"] = cookies
    request.session["vendor_gst_captcha_at"] = time.time()
    request.session.set_expiry(300)
    return JsonResponse({"image": image})


@login_required
def gst_verify(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    try:
        data = json.loads(request.body or b"{}")
        gstin, captcha = data.get("gstin", "").upper().strip(), data.get("captcha", "").strip()
        cookies = request.session.get("vendor_gst_cookies")
        created = request.session.get("vendor_gst_captcha_at", 0)
        if not cookies or time.time() - created > 300:
            return JsonResponse({"error": "CAPTCHA session expired. Refresh and try again."}, status=400)
        from .models import validate_gstin
        try:
            validate_gstin(gstin)
        except Exception as exc:
            return JsonResponse({"error": str(exc)}, status=400)
        if not captcha:
            return JsonResponse({"error": "Enter the CAPTCHA."}, status=400)
        result = GSTPortalClient().verify(gstin=gstin, captcha=captcha, cookies=cookies)
    except (ValueError, TypeError) as exc:
        return JsonResponse({"error": str(exc) or "Invalid request."}, status=400)
    except GSTPortalUnavailable as exc:
        return JsonResponse({"error": str(exc)}, status=502)
    request.session.pop("vendor_gst_cookies", None)
    result = {
        "gstin": result.get("gstin", gstin),
        "legal_name": result.get("lgnm", ""),
        "trade_name": result.get("tradeNam", ""),
        "registration_date": result.get("rgdt", ""),
        "constitution": result.get("ctb", ""),
        "gst_status": result.get("sts", ""),
        "principal_place": (result.get("pradr") or {}).get("adr", ""),
        "state_jurisdiction": result.get("stj", ""),
        "central_jurisdiction": result.get("ctj", ""),
        "nature_of_business": ", ".join(result.get("nba", [])) if isinstance(result.get("nba"), list) else result.get("nba", ""),
        "cancellation_date": result.get("cxdt", ""),
    }
    return JsonResponse({"details": result})

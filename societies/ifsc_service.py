import json
import re
from datetime import timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.db.utils import DatabaseError
from django.utils import timezone

from societies.models import BankIfscDirectory


class IFSCNotFound(Exception):
    """The supplied IFSC is invalid or was not found by the provider."""


class IFSCServiceUnavailable(Exception):
    """The provider could not be reached and no cached result was available."""


def _normalize_payload(payload):
    return {
        "ifsc_code": str(payload.get("IFSC", "")).upper(),
        "bank_name": str(payload.get("BANK", "")),
        "bank_code": str(payload.get("BANKCODE", "")),
        "branch_name": str(payload.get("BRANCH", "")),
        "address": str(payload.get("ADDRESS", "")),
        "centre": str(payload.get("CENTRE", "")),
        "city": str(payload.get("CITY", "")),
        "district": str(payload.get("DISTRICT", "")),
        "state": str(payload.get("STATE", "")),
        "country_code": str(payload.get("ISO3166", "IN")),
        "micr_code": str(payload.get("MICR", "")),
        "swift_bic": str(payload.get("SWIFT", "")),
        "contact": str(payload.get("CONTACT", "")),
        "supports_neft": payload.get("NEFT"),
        "supports_rtgs": payload.get("RTGS"),
        "supports_imps": payload.get("IMPS"),
        "supports_upi": payload.get("UPI"),
        "provider_payload": payload,
    }


def _directory_response(entry, cached):
    return {
        "ifsc_code": entry.ifsc_code,
        "bank_name": entry.bank_name,
        "bank_code": entry.bank_code,
        "branch_name": entry.branch_name,
        "address": entry.address,
        "centre": entry.centre,
        "city": entry.city,
        "district": entry.district,
        "state": entry.state,
        "country_code": entry.country_code,
        "micr_code": entry.micr_code,
        "swift_bic": entry.swift_bic,
        "contact": entry.contact,
        "neft": entry.supports_neft,
        "rtgs": entry.supports_rtgs,
        "imps": entry.supports_imps,
        "upi": entry.supports_upi,
        "cached": cached,
        "directory_entry": entry,
    }


def lookup_ifsc(ifsc_code):
    ifsc_code = (ifsc_code or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc_code):
        raise IFSCNotFound("Enter a valid 11-character IFSC code.")

    try:
        cached = BankIfscDirectory.objects.filter(ifsc_code=ifsc_code).first()
    except DatabaseError:
        cached = None
    if cached and cached.fetched_at >= timezone.now() - timedelta(days=180):
        return _directory_response(cached, cached=True)

    request = Request(
        f"https://ifsc.razorpay.com/{ifsc_code}",
        headers={"Accept": "application/json", "User-Agent": "Housynk/1.0 IFSC lookup"},
    )
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code == 404:
            raise IFSCNotFound("This IFSC code was not found.") from error
        if cached:
            return _directory_response(cached, cached=True)
        raise IFSCServiceUnavailable("Bank lookup is temporarily unavailable.") from error
    except (URLError, TimeoutError, OSError, ValueError, TypeError) as error:
        if cached:
            return _directory_response(cached, cached=True)
        raise IFSCServiceUnavailable("Bank lookup is temporarily unavailable.") from error

    if not isinstance(payload, dict) or str(payload.get("IFSC", "")).upper() != ifsc_code:
        raise IFSCNotFound("This IFSC code was not found.")

    values = _normalize_payload(payload)
    try:
        entry, _ = BankIfscDirectory.objects.update_or_create(
            ifsc_code=ifsc_code,
            defaults={key: value for key, value in values.items() if key != "ifsc_code"},
        )
    except DatabaseError:
        entry = None

    return {
        **values,
        "neft": values["supports_neft"],
        "rtgs": values["supports_rtgs"],
        "imps": values["supports_imps"],
        "upi": values["supports_upi"],
        "cached": False,
        "directory_entry": entry,
    }

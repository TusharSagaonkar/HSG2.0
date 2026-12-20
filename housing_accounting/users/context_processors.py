from django.conf import settings

from accounting.models import AccountingPeriod
from accounting.models import FinancialYear
from housing_accounting.selection import get_selected_scope
from societies.models import Society
from societies.services import get_accessible_societies_qs
from django.urls import reverse, NoReverseMatch
from datetime import timedelta


# Central route registry for the portal's secondary navigation. It deliberately
# points only at pages that exist in this project.
PORTAL_MENU_SPECS = {
    "Dashboard": [("Overview", "home")],
    "Members": [("Members", "housing:member-list"), ("Add Member", "housing:member-add"), ("Structure & Units", "housing:structure-unit-dashboard"), ("Add Structure", "housing:structure-add"), ("Add Unit", "housing:unit-add"), ("Bulk Units", "housing:unit-bulk-add"), ("Ownership", "housing:ownership-add"), ("Occupancy", "housing:occupancy-add")],
    "Maintenance": [("Generate Bills", "housing:billing-generate"), ("Bills", "billing:bill-list"), ("Charge Templates", "billing:charge-template-list"), ("Add Charge Template", "housing:charge-template-add"), ("Payments", "housing:finance-dashboard"), ("Defaulters", "housing:outstanding-dashboard"), ("Receipts", "receipts:receipt-list"), ("Post Receipt", "housing:receipt-post")],
    "Vendors": [("Contractor Dashboard", "gateops:contractor-dashboard"), ("Vendors", "gateops:contractor-list"), ("New Vendor", "gateops:contractor-create"), ("Contracts", "gateops:contract-list"), ("New Contract", "gateops:contract-create"), ("Workers", "gateops:worker-list"), ("Register Worker", "gateops:worker-register"), ("Work Permits", "gateops:work-permit-list"), ("Issue Permit", "gateops:work-permit-issue")],
    "Income": [("Receipts", "receipts:receipt-list"), ("Finance", "housing:finance-dashboard")],
    "Expenses": [("Voucher Entry", "accounting:voucher-entry"), ("Voucher Posting", "accounting:voucher-posting"), ("Voucher Templates", "accounting:voucher-template-list"), ("New Template", "accounting:voucher-template-add")],
    "Ledger": [("Accounting Overview", "accounting:dashboard"), ("Accounts", "accounting:account-list"), ("Account Tree", "accounting:account-tree"), ("Trial Balance", "accounting:trial-balance"), ("Vouchers", "accounting:voucher-list")],
    "Reports": [("Reports", "reports:index"), ("Trial Balance", "reports:trial-balance"), ("Profit & Loss", "reports:profit-and-loss"), ("Balance Sheet", "reports:balance-sheet"), ("Cash Flow", "reports:cash-flow-statement"), ("Receivables Aging", "reports:accounts-receivable-aging"), ("Payables Aging", "reports:accounts-payable-aging"), ("Bank Reconciliation", "reports:bank-reconciliation-statement"), ("GST Reports", "reports:gst-reports")],
    "Settings": [("Societies", "housing:society-list"), ("Society Settings", "housing:society-admin-redirect"), ("Email Settings", "housing:society-email-settings"), ("Accounting", "accounting:dashboard")],
}


def _portal_route_items():
    items = {}
    for menu, specs in PORTAL_MENU_SPECS.items():
        resolved = []
        for label, route_name in specs:
            try:
                resolved.append({"label": label, "url": reverse(route_name), "route": route_name})
            except NoReverseMatch:
                continue
        items[menu] = resolved
    return items


def society_portal_shell(request):
    """Supply shared portal navigation and compact, tenant-scoped panel data."""
    if not request.user.is_authenticated:
        return {"portal_menu_items": {}, "portal_menu_links": [], "portal_menu": None, "portal_panel": None}

    match = getattr(request, "resolver_match", None)
    namespace = getattr(match, "namespace", "") or ""
    url_name = getattr(match, "url_name", "") or ""
    if namespace == "vendors":
        return {"portal_menu_items": {}, "portal_menu_links": [], "portal_menu": None, "portal_panel": None}
    if namespace == "reports":
        menu = "Reports"
    elif namespace == "receipts":
        menu = "Income" if url_name == "receipt-list" else "Maintenance"
    elif namespace == "billing" or (namespace == "housing" and url_name in {"finance-dashboard", "outstanding-dashboard", "billing-generate", "receipt-post", "charge-template-add"}):
        menu = "Maintenance"
    elif namespace == "accounting":
        menu = "Ledger" if url_name in {"dashboard", "account-list", "account-tree", "account-ledger", "trial-balance", "voucher-list", "voucher-detail"} else "Expenses"
    elif namespace == "gateops" and url_name in {"contractor-dashboard", "contractor-list", "contractor-detail", "contractor-create", "contractor-edit", "contract-list", "contract-detail", "contract-create", "contract-edit", "contract-deactivate", "contractor-deactivate", "worker-list", "worker-detail", "worker-register", "worker-edit", "work-permit-list", "work-permit-detail", "work-permit-issue", "work-permit-edit"}:
        menu = "Vendors"
    elif namespace == "members" or (namespace == "housing" and (url_name.startswith("member") or url_name in {"structure-unit-dashboard", "structure-add", "unit-add", "unit-bulk-add", "ownership-add", "occupancy-add", "unit-detail"})):
        menu = "Members"
    elif namespace == "housing" and ("admin" in url_name or "settings" in url_name or url_name in {"society-list", "society-detail", "society-add"}):
        menu = "Settings"
    else:
        menu = "Dashboard"

    rows = []
    context_card = {"title": "Recent activity", "rows": []}
    approvals = []
    collection_wings = []
    society, _selected_year = get_selected_scope(request)
    if society:
        from django.db.models import Sum
        from django.utils import timezone
        from members.models import Unit
        from members.models import Structure
        from members.models import UnitOccupancy
        from billing.models import Bill
        from receipts.models import PaymentReceipt
        from accounting.models import Voucher, LedgerEntry
        from gateops.models import Contractor, Contract

        today = timezone.localdate()
        month_start = today.replace(day=1)
        units = Unit.objects.filter(structure__society=society)
        active_occupancies = UnitOccupancy.objects.filter(unit__structure__society=society, end_date__isnull=True)
        occupied_count = active_occupancies.exclude(occupancy_type=UnitOccupancy.OccupancyType.VACANT).values("unit_id").distinct().count()
        vacant_count = max(0, units.count() - occupied_count)
        bills = Bill.objects.filter(society=society)
        receipts = PaymentReceipt.objects.filter(society=society, status=PaymentReceipt.ReceiptStatus.POSTED)
        vouchers = Voucher.objects.filter(society=society)
        received_mtd = receipts.filter(receipt_date__gte=month_start, receipt_date__lte=today).aggregate(total=Sum("amount"))["total"] or 0
        due_total = bills.exclude(status=Bill.BillStatus.PAID).aggregate(total=Sum("total_amount"))["total"] or 0
        glance_by_menu = {
            "Dashboard": [("Total Units", units.count()), ("Receipts (MTD)", received_mtd), ("Open Bills", bills.exclude(status=Bill.BillStatus.PAID).count()), ("Vouchers", vouchers.count())],
            "Members": [("Total Flats", units.count()), ("Owners", active_occupancies.filter(occupancy_type=UnitOccupancy.OccupancyType.OWNER).count()), ("Tenants", active_occupancies.filter(occupancy_type=UnitOccupancy.OccupancyType.TENANT).count()), ("Vacant", vacant_count)],
            "Maintenance": [("Bills Generated", bills.count()), ("Collected", receipts.aggregate(total=Sum("amount"))["total"] or 0), ("Defaulters", bills.exclude(status=Bill.BillStatus.PAID).count()), ("Avg. Days to Pay", "—")],
            "Vendors": [("Active Vendors", Contractor.objects.filter(society=society, is_active=True).count()), ("Active Contracts", Contract.objects.filter(society=society, is_active=True).count()), ("Contracts Ending Soon", Contract.objects.filter(society=society, is_active=True, end_date__gte=today, end_date__lte=today + timedelta(days=30)).count()), ("GST Registered", Contractor.objects.filter(society=society, is_active=True).exclude(gst_number="").count())],
            "Income": [("Non-Maint Income", "—"), ("Interest Earned", "—"), ("Donations", "—"), ("Sinking Fund", "—")],
            "Expenses": [("Total (MTD)", "—"), ("Repairs", "—"), ("Utilities", "—"), ("Salaries", "—")],
            "Ledger": [("Cash in Hand", "—"), ("Bank Balance", "—"), ("Receivables", due_total), ("Payables", "—")],
            "Reports": [("Reserves", "—"), ("Sinking Fund", "—"), ("Repair Fund", "—"), ("FY Net Surplus", "—")],
            "Settings": [("Total Users", "—"), ("Active Roles", "—"), ("Last Backup", "—"), ("Audit Logs (30d)", "—")],
        }
        rows = [{"label": label, "value": value} for label, value in glance_by_menu[menu]]
        if menu == "Dashboard":
            approvals = [{"label": v.display_number, "value": (v.entries.aggregate(total=Sum("debit"))["total"] or 0), "tone": "warning"} for v in vouchers.filter(posted_at__isnull=True).order_by("-voucher_date", "-pk")[:3]]
            for wing in Structure.objects.filter(society=society, structure_type=Structure.StructureType.WING).order_by("display_order", "name"):
                wing_bills = bills.filter(unit__structure=wing)
                billed = wing_bills.aggregate(total=Sum("total_amount"))["total"] or 0
                allocated = wing_bills.aggregate(total=Sum("receipt_allocations__amount"))["total"] or 0
                percent = min(100, round(float(allocated / billed * 100), 1)) if billed else 0
                collection_wings.append({"label": wing.name, "percent": percent, "defaulters": wing_bills.exclude(status=Bill.BillStatus.PAID).count()})
        if menu in {"Maintenance", "Income", "Dashboard"}:
            latest = receipts.select_related("unit").order_by("-receipt_date", "-pk")[:3]
            context_card = {"title": "Latest receipts", "rows": [{"label": f"Receipt {r.pk}", "value": r.amount, "tone": "success"} for r in latest]}
        if menu == "Maintenance" and url_name == "outstanding-dashboard":
            open_bills = bills.exclude(status=Bill.BillStatus.PAID).select_related("unit", "member").order_by("-due_date", "-pk")[:5]
            context_card = {"title": "Top defaulters", "rows": [{"label": f"{bill.unit.identifier} · {bill.member.full_name}", "value": bill.outstanding_amount, "tone": "danger"} for bill in open_bills]}
        elif menu == "Maintenance" and namespace == "receipts":
            latest = receipts.order_by("-receipt_date", "-pk")[:3]
            context_card = {"title": "Latest receipts", "rows": [{"label": f"Receipt {r.pk}", "value": r.amount, "tone": "success"} for r in latest]}
        elif menu == "Ledger":
            entries = LedgerEntry.objects.filter(voucher__society=society).select_related("voucher", "account").order_by("-voucher__voucher_date", "-pk")[:3]
            context_card = {"title": "Recent ledger entries", "rows": [{"label": e.account.name, "value": e.debit or e.credit} for e in entries]}
        elif menu == "Expenses":
            drafts = vouchers.filter(posted_at__isnull=True).order_by("-voucher_date", "-pk")[:3]
            context_card = {"title": "Pending vouchers", "rows": [{"label": v.display_number, "value": (v.entries.aggregate(total=Sum("debit"))["total"] or 0), "tone": "warning"} for v in drafts]}
        elif menu == "Members":
            context_card = {"title": "Occupancy", "rows": [{"label": "Occupied", "value": occupied_count, "tone": "success"}, {"label": "Vacant", "value": vacant_count}]}
        elif menu == "Reports":
            context_card = {"title": "Fund position", "rows": [{"label": "Sinking Fund", "value": "—"}, {"label": "Repair Fund", "value": "—"}]}
        elif menu == "Settings":
            context_card = {"title": "Recent logins", "rows": []}
        elif menu == "Vendors":
            if url_name in {"contract-list", "contract-detail", "contract-create", "contract-edit"}:
                ending_soon = Contract.objects.filter(society=society, is_active=True, end_date__gte=today, end_date__lte=today + timedelta(days=30)).select_related("contractor").order_by("end_date")[:5]
                context_card = {"title": "Contracts ending soon", "rows": [{"label": contract.contractor.company_name, "value": contract.end_date, "tone": "warning"} for contract in ending_soon]}
            else:
                contractors = Contractor.objects.filter(society=society, is_active=True).order_by("company_name")[:5]
                context_card = {"title": "Active vendors", "rows": [{"label": contractor.company_name, "value": "GST on file" if contractor.gst_number else "GST missing", "tone": "success" if contractor.gst_number else "warning"} for contractor in contractors]}

    panel = {"glance": rows, "context": context_card, "approvals": approvals, "wings": collection_wings, "is_dashboard": menu == "Dashboard"}
    all_items = _portal_route_items()
    return {"portal_menu_items": all_items, "portal_menu_links": all_items.get(menu, []), "portal_menu": menu, "portal_panel": panel}


def allauth_settings(request):
    """Expose some settings from django-allauth in templates."""
    return {
        "ACCOUNT_ALLOW_REGISTRATION": settings.ACCOUNT_ALLOW_REGISTRATION,
    }


def global_selection(request):
    if not request.user.is_authenticated:
        return {
            "selection_societies": Society.objects.none(),
            "selection_financial_years": FinancialYear.objects.none(),
            "selection_accounting_periods": AccountingPeriod.objects.none(),
            "selected_society": None,
            "selected_financial_year": None,
        }

    selected_society, selected_financial_year = get_selected_scope(request, persist=True)
    financial_years = (
        FinancialYear.objects.filter(society=selected_society).order_by("-start_date")
        if selected_society
        else FinancialYear.objects.none()
    )
    accounting_periods = (
        AccountingPeriod.objects.filter(
            society=selected_society,
            financial_year=selected_financial_year,
        )
        .select_related("financial_year")
        .order_by("start_date")
        if selected_society and selected_financial_year
        else AccountingPeriod.objects.none()
    )
    return {
        "selection_societies": get_accessible_societies_qs(request.user),
        "selection_financial_years": financial_years,
        "selection_accounting_periods": accounting_periods,
        "selected_society": selected_society,
        "selected_financial_year": selected_financial_year,
        "current_membership": getattr(request, "current_membership", None),
    }

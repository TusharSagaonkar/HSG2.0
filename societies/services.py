from django.core.exceptions import PermissionDenied
from django.db import transaction

from housing_accounting.users.models import User
from societies.models import Membership
from societies.models import Society
from societies.permissions import can_assign_role
from societies.roles import ROLE_OWNER


def get_accessible_societies_qs(user):
    queryset = Society.objects.order_by("name")
    if not getattr(user, "is_authenticated", False):
        return queryset.none()
    if getattr(user, "is_super_admin", False) or getattr(user, "is_superuser", False):
        return queryset
    return queryset.filter(
        memberships__user=user,
        memberships__is_active=True,
    ).distinct()


def user_has_society_access(user, society):
    if not getattr(user, "is_authenticated", False) or society is None:
        return False
    if getattr(user, "is_super_admin", False) or getattr(user, "is_superuser", False):
        return True
    return Membership.objects.filter(
        user=user,
        society=society,
        is_active=True,
    ).exists()


@transaction.atomic
def create_society(*, user, name, registration_number="", address=""):
    society = Society.objects.create(
        name=name,
        registration_number=registration_number,
        address=address,
        created_by=user,
    )
    Membership.objects.create(
        user=user,
        society=society,
        role=ROLE_OWNER,
        invited_by=user,
        is_active=True,
    )
    return society


@transaction.atomic
def create_user_by_admin(*, admin_user, society, email, password, role, **extra_fields):
    from societies.utils import get_user_role

    assigner_role = get_user_role(admin_user, society)
    if not (
        getattr(admin_user, "is_super_admin", False)
        or getattr(admin_user, "is_superuser", False)
    ) and not can_assign_role(
        assigner_role,
        role,
    ):
        raise PermissionDenied("Cannot assign this role.")

    user = User.objects.create_user(email=email, password=password, **extra_fields)
    Membership.objects.create(
        user=user,
        society=society,
        role=role,
        invited_by=admin_user,
        is_active=True,
    )
    return user


@transaction.atomic
def transfer_ownership(*, current_owner, new_owner, society):
    from societies.utils import is_owner

    if not is_owner(current_owner, society):
        raise PermissionDenied("Only owner can transfer ownership.")

    old_membership = Membership.objects.get(user=current_owner, society=society)
    new_membership = Membership.objects.get(
        user=new_owner,
        society=society,
        is_active=True,
    )

    old_membership.role = Membership.Role.ADMIN
    new_membership.role = Membership.Role.OWNER
    old_membership.save(update_fields=["role"])
    new_membership.save(update_fields=["role"])


@transaction.atomic
def start_impersonation(*, impersonator, society, reason, duration_minutes=60):
    """Start a super-admin impersonation session.

    Args:
        impersonator: The super-admin user initiating impersonation.
        society: The target society to impersonate into.
        reason: Required reason for impersonation.
        duration_minutes: Session timeout (default 60 minutes).

    Returns:
        ImpersonationSession instance.

    Raises:
        PermissionDenied: If the impersonator is not a super-admin.
    """
    from django.utils import timezone

    from societies.models import ImpersonationSession

    if not (
        getattr(impersonator, "is_super_admin", False)
        or getattr(impersonator, "is_superuser", False)
    ):
        raise PermissionDenied("Only super-admins can impersonate.")

    if not reason or not reason.strip():
        raise PermissionDenied("A reason is required for impersonation.")

    # End any existing active sessions for this impersonator
    ImpersonationSession.objects.filter(
        impersonator=impersonator,
        status=ImpersonationSession.Status.ACTIVE,
    ).update(
        status=ImpersonationSession.Status.EXPIRED,
        ended_at=timezone.now(),
    )

    session = ImpersonationSession.objects.create(
        impersonator=impersonator,
        target_society=society,
        reason=reason.strip(),
        expires_at=timezone.now() + timezone.timedelta(minutes=duration_minutes),
    )

    return session


def end_impersonation(*, session):
    """End an active impersonation session."""
    session.end()


def save_universal_bank_account_formset(formset, target, user):
    """Persist a bank account formset for any society-owned model record."""
    if not formset.is_bound:
        return
    society = getattr(target, "society", None)
    if society is None and target._meta.label_lower == "housing.society":
        society = target
    saved = formset.save(commit=False)
    for account in saved:
        account.society = society
        account.content_object = target
        if not account.pk:
            account.uploaded_by = user
        account.full_clean()
        account.save()


def get_active_impersonation(user):
    """Get the active impersonation session for a user, if any."""
    from django.utils import timezone

    from societies.models import ImpersonationSession

    return (
        ImpersonationSession.objects.filter(
            impersonator=user,
            status=ImpersonationSession.Status.ACTIVE,
            expires_at__gt=timezone.now(),
        )
        .select_related("target_society")
        .first()
    )

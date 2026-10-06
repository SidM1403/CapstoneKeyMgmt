"""Shared infrastructure services: audit logging and notification dispatch."""

import logging
import uuid
from collections.abc import Iterable
from typing import Any

from django.conf import settings
from django.core.mail import send_mail

from apps.common.models import AuditLog, Institution, Notification

logger = logging.getLogger(__name__)


def get_client_ip(request) -> str | None:
    """Extracts client IP safely from request headers."""
    if request is None:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def create_audit_log(
    *,
    institution: Institution,
    actor=None,
    action: str,
    target: Any = None,
    target_type: str | None = None,
    target_id: uuid.UUID | None = None,
    before: dict | None = None,
    after: dict | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Creates an immutable AuditLog entry for a privileged action."""
    resolved_type = target_type or (target.__class__.__name__ if target is not None else "Unknown")
    resolved_id = target_id or getattr(target, "pk", None)
    actor_label = ""
    if actor is not None:
        actor_label = f"user:{getattr(actor, 'pk', 'unknown')}"

    return AuditLog.objects.create(
        institution=institution,
        actor=actor if getattr(actor, "is_authenticated", True) else None,
        actor_label=actor_label,
        action=action,
        target_type=resolved_type,
        target_id=resolved_id,
        before=before,
        after=after,
        ip_address=ip_address,
    )


def send_notification(
    *,
    event: str,
    recipients: Iterable[Any],
    title: str,
    message: str,
    context: dict | None = None,
    send_email: bool = False,
) -> list[Notification]:
    """Persists in-app notifications and optionally dispatches email."""
    created: list[Notification] = []
    ctx = context or {}

    for user in recipients:
        if (
            not user
            or not getattr(user, "is_active", False)
            or not getattr(user, "institution_id", None)
        ):
            continue
        notif = Notification.objects.create(
            institution_id=user.institution_id,
            recipient=user,
            event=event,
            title=title,
            message=message,
            context=ctx,
        )
        created.append(notif)

        if send_email and getattr(user, "email", ""):
            try:
                send_mail(
                    subject=title,
                    message=message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                    fail_silently=True,
                )
            except Exception:
                logger.warning(
                    "Email notification dispatch failed for event=%s", event, exc_info=True
                )

    return created

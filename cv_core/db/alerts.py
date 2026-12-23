"""
The alert sender (cv_core.notifications) on the shared tables: `TableAlertStore` is what it reads and
writes in usr.notification_preferences, usr.notification_team_preferences and usr.push_subscriptions.

A service makes its sender of `AlertSender` and its settings (its `services/notification_service.py`).
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Optional

from cv_core.db import database
from cv_core.db.models.notifications import NotificationPreference, NotificationTeamPreference, PushSubscription
from cv_core.notifications import NotificationService


@contextmanager
def connection():
    """A connection for the sender's queries: the caller's when it holds one on this thread (a
    data-platform pipeline), else one from the pool for just these queries (the backend sends from
    a worker thread)."""
    opened = database.is_closed()
    if opened:
        database.connect()
    try:
        yield
    finally:
        if opened:
            database.close()


class TableAlertStore:
    """The sender's view of the database (cv_core.notifications.AlertStore)."""

    def picks(self, user_id: int, team_id: Optional[int]) -> tuple[Any, Any, Optional[str]]:
        with connection():
            prefs = NotificationPreference.get_or_none(NotificationPreference.user == user_id)
            team = None
            if team_id is not None:
                team = NotificationTeamPreference.get_or_none(
                    (NotificationTeamPreference.user == user_id) & (NotificationTeamPreference.team_id == team_id)
                )
        return getattr(team, "channels", None), getattr(prefs, "channels", None), getattr(prefs, "delivery", None)

    def devices(self, user_id: int) -> list:
        with connection():
            return list(PushSubscription.select().where(PushSubscription.user == user_id).order_by(PushSubscription.id))

    def record_pushes(self, devices: list, outcomes: list) -> None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with connection():
            for device, outcome in zip(devices, outcomes):
                # The row as it was sent to: one re-subscribed since (new keys) or taken over by
                # another account is a new enrollment this answer says nothing about
                sent_to = ((PushSubscription.id == device.id) & (PushSubscription.user == device.user_id)
                           & (PushSubscription.p256dh == device.p256dh))
                if outcome.gone:
                    PushSubscription.delete().where(sent_to).execute()
                elif outcome.ok:
                    PushSubscription.update(last_sent_at=now, failures=0, last_error=None).where(sent_to).execute()
                else:
                    PushSubscription.update(
                        failures=PushSubscription.failures + 1,
                        last_error=(outcome.error or f"HTTP {outcome.status}")[:500],
                    ).where(sent_to).execute()


class AlertSender(NotificationService):
    """The sender on the shared tables, with a service's settings (read when it is made)."""

    def __init__(self, settings: Any):
        super().__init__(
            store=TableAlertStore(),
            resend_api_key=getattr(settings, "resend_api_key", None),
            from_email=getattr(settings, "notification_from_email", None),
            vapid_private_key=getattr(settings, "vapid_private_key", None),
            vapid_subject=getattr(settings, "vapid_subject", None),
        )

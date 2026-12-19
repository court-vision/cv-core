"""
`cv_core.notifications` sending over a fake store (the service's tables) and a fake push service:
each alert goes by its owner's pick for its kind, Off sends nothing, push falls back to email, the
device rows are kept true, and a store that fails or is missing means email.
"""

import json
from types import SimpleNamespace

import pytest

from cv_core import notifications
from cv_core.notifications import NotificationResult, NotificationService
from cv_core.web_push import PushOutcome

USER = SimpleNamespace(user_id=42, email="owner@courtvision.dev")
TEAM = SimpleNamespace(team_id=7, league_info=json.dumps({"team_name": "Wemby's Team"}))
DEVICE = SimpleNamespace(id=1, user_id=42, endpoint="https://web.push.apple.com/a", p256dh="k", auth="a")
WEMBY = {"player_id": 1, "name": "Victor Wembanyama", "role": "start", "to_slot": "C"}


class Store:
    def __init__(self, team=None, account=None, delivery=None, devices=(DEVICE,), fail=False):
        self.rows = (team, account, delivery)
        self._devices = list(devices)
        self.fail = fail
        self.read = []
        self.recorded = []

    def picks(self, user_id, team_id):
        if self.fail:
            raise RuntimeError("db down")
        self.read.append(("picks", user_id, team_id))
        return self.rows

    def devices(self, user_id):
        self.read.append(("devices", user_id))
        return self._devices

    def record_pushes(self, devices, outcomes):
        self.recorded.append([o.ok for o in outcomes])


@pytest.fixture
def wire(monkeypatch):
    """The push service's answers (ok unless told otherwise), the pushes posted and emails sent."""
    out = SimpleNamespace(pushes=[], emails=[], answer=PushOutcome(ok=True, status=201))

    def push(endpoint, p256dh, auth, payload, *, private_key, subject, **kw):
        assert private_key == "key" and subject == "mailto:ops@courtvision.dev"
        out.pushes.append(payload["kind"])
        return out.answer

    def email(self, to, subject, body):
        out.emails.append(to)
        return NotificationResult(success=True, message_id="m1")

    monkeypatch.setattr(notifications, "send_push", push)
    monkeypatch.setattr(NotificationService, "_send_email", email)
    return out


def service(store, key="key"):
    return NotificationService(store=store, vapid_private_key=key, vapid_subject="mailto:ops@courtvision.dev")


@pytest.mark.unit
def test_off_sends_nothing_and_is_a_muted_success(wire):
    store = Store(account={"lineup_alert": "off"}, delivery="both")
    result = service(store).send_lineup_alert(USER, TEAM, [WEMBY], [], "7:30 PM")
    assert result.success and result.muted and wire.pushes == [] and wire.emails == []
    assert store.read == [("picks", 42, 7)]


@pytest.mark.unit
def test_the_team_pick_wins_and_push_alone_skips_the_email(wire):
    store = Store(team={"late_scratch": "push"}, account={"late_scratch": "off"}, delivery="email")
    result = service(store).send_late_scratch_result(USER, TEAM, {"outcome": "applied", "player_name": "X",
                                                                   "verdict": "out", "moves": [WEMBY]})
    assert result.success and result.pushed == 1 and wire.pushes == ["late_scratch"] and wire.emails == []
    assert store.recorded == [[True]]


@pytest.mark.unit
def test_a_kind_nobody_picked_goes_by_the_delivery(wire):
    store = Store(delivery="both")
    result = service(store).send_message(USER.email, "Dime paused itself", "Body.", user_id=42, team_id=7)
    assert result.success and wire.pushes == ["dime_paused"] and wire.emails == [USER.email]


@pytest.mark.unit
@pytest.mark.parametrize("kind, url, opens", [
    ("dime_paused", None, notifications.PUSH_URL_AUTOMATION),
    ("late_scratch", None, notifications.PUSH_URL_TEAM),
    ("dime_paused", "/ai", "/ai"),
])
def test_a_message_push_opens_the_page_its_kind_belongs_on_unless_told(monkeypatch, wire, kind, url, opens):
    sent = []
    monkeypatch.setattr(notifications, "send_push", lambda endpoint, p256dh, auth, payload, **kw: sent.append(payload) or wire.answer)
    store = Store(delivery="push")
    service(store).send_message(USER.email, "Dime paused itself", "Body.", user_id=42, team_id=7, kind=kind,
                                **({"url": url} if url else {}))
    assert [p["url"] for p in sent] == [opens]


@pytest.mark.unit
@pytest.mark.parametrize("lane", [{"lane_id": 3, "lane": {"lane_id": 3, "notify": "email"}}, {"lane_id": 3}, {}])
def test_a_lane_pickup_goes_by_stream_lanes_even_without_its_details(wire, lane):
    # Stream lanes by push, scheduled pickups off: a lane's pickup still arrives when its lane's
    # bookkeeping failed and only the id came through
    store = Store(account={"stream_lane": "push", "scheduled_pickup": "off"})
    result = service(store).send_scheduled_pickup_result(USER, TEAM, {
        "outcome": "executed", "add": {"name": "Victor Wembanyama", "team": "SAS"}, "nba_date": "2026-12-19",
        **lane})
    if lane:
        assert result.success and not result.muted and wire.pushes == ["stream_lane"]
    else:
        assert result.success and result.muted and wire.pushes == []


@pytest.mark.unit
def test_push_with_no_push_taken_emails(wire):
    wire.answer = PushOutcome(ok=False, status=500, error="down")
    store = Store(delivery="push")
    result = service(store).send_lineup_alert(USER, TEAM, [WEMBY], [], "7:30 PM")
    assert result.success and result.pushed == 0 and wire.emails == [USER.email]
    assert store.recorded == [[False]]


@pytest.mark.unit
def test_without_a_key_a_push_pick_emails_and_no_device_is_read(wire):
    store = Store(delivery="push")
    result = service(store, key=None).send_lineup_alert(USER, TEAM, [WEMBY], [], "7:30 PM")
    assert result.success and wire.pushes == [] and wire.emails == [USER.email]
    assert store.read == [("picks", 42, 7)]


@pytest.mark.unit
def test_a_store_that_fails_or_is_missing_means_email(wire):
    result = service(Store(fail=True, delivery="push")).send_lineup_alert(USER, TEAM, [WEMBY], [], "7:30 PM")
    assert result.success and not result.muted and wire.emails == [USER.email]
    result = NotificationService().send_lineup_alert(USER, TEAM, [WEMBY], [], "7:30 PM")
    assert result.success and result.message_id == "m1"


@pytest.mark.unit
def test_a_secret_or_plain_text_key_both_work():
    class Secret:
        def get_secret_value(self):
            return "key"

    assert NotificationService(vapid_private_key=Secret()).vapid_private_key == "key"
    assert NotificationService(vapid_private_key="key", resend_api_key="").resend_api_key is None
    assert NotificationService().from_email == "alerts@courtvision.dev"

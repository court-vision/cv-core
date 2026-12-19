"""Which way each alert reaches its owner: off, email, push or both, picked per alert.

Both services send alerts (the data platform: lineup alerts, auto-lineup, daily actions; the
backend: scheduled pickups, stream lanes, late scratches, Dime pausing itself), and each alert
goes out the way its owner picked for that kind of alert, so the one rule lives here.

An account picks a channel per kind (`usr.notification_preferences.channels`), and any team can
take its own for any kind (`usr.notification_team_preferences.channels`). A kind the team leaves
out follows the account's pick; a kind the account leaves out follows the account's `delivery`
(its one choice for every alert, since push came in); an account that never picked anything
emails. `off` sends nothing: whatever the alert reports on still happens.

Push with no device to take it still falls back to email in the sender: that is about delivery,
not the pick, and an alert picked for push is never lost for want of a phone.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Optional

# Every kind of alert, in the order the Notifications table lists them. Each is the `kind` the
# sender puts on the push payload too.
LINEUP_ALERT = "lineup_alert"      # the moves to make before tip-off (Lineup at Notify)
AUTO_LINEUP = "auto_lineup"        # auto-lineup set the lineup, or couldn't (Lineup at Act or AI)
DAILY_ACTIONS = "daily_actions"    # the IR moves and pickups Daily actions made, or ESPN refused
SCHEDULED_PICKUP = "scheduled_pickup"  # a pickup scheduled in the Week desk settled
STREAM_LANE = "stream_lane"        # a lane's pickup, or the lane paused or missed a day
LATE_SCRATCH = "late_scratch"      # the swap a ruling calls for (Notify) or made (Act)
DIME_PAUSED = "dime_paused"        # Dime's limits stopped it on a team at AI

KINDS: tuple[str, ...] = (
    LINEUP_ALERT,
    AUTO_LINEUP,
    DAILY_ACTIONS,
    SCHEDULED_PICKUP,
    STREAM_LANE,
    LATE_SCRATCH,
    DIME_PAUSED,
)

OFF, EMAIL, PUSH, BOTH = "off", "email", "push", "both"
CHANNELS: tuple[str, ...] = (OFF, EMAIL, PUSH, BOTH)
# What `delivery` may hold: the account's one choice for every alert has no Off
DELIVERIES: tuple[str, ...] = (EMAIL, PUSH, BOTH)
# An account that never picked anything
DEFAULT_CHANNEL = EMAIL


def parse_channels(raw: Any) -> dict[str, str]:
    """The picks stored in a `channels` column, as {kind: channel}. Takes what the database driver
    hands back (a dict for jsonb, or its JSON text) and None. A kind or channel this version
    doesn't know is left out, so a newer writer never breaks an older reader."""
    if raw is None:
        return {}
    if isinstance(raw, (str, bytes)):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    if not isinstance(raw, Mapping):
        return {}
    return {k: v for k, v in raw.items() if k in KINDS and v in CHANNELS}


def check_channels(picks: Mapping[str, Any]) -> dict[str, str]:
    """The picks a client sent, checked before they are stored: every key a kind, every value a
    channel. Raises ValueError naming the first that isn't, so a typo never reads as "follow the
    account". Returned in the table's order."""
    if not isinstance(picks, Mapping):
        raise ValueError(f"channels must be an object of kind: channel, not {type(picks).__name__}")
    for kind, channel in picks.items():
        if not isinstance(kind, str) or kind not in KINDS:
            raise ValueError(f"unknown alert kind {kind!r}; the kinds are {', '.join(KINDS)}")
        if not isinstance(channel, str) or channel not in CHANNELS:
            raise ValueError(f"unknown channel {channel!r} for {kind}; pick one of {', '.join(CHANNELS)}")
    return {kind: picks[kind] for kind in KINDS if kind in picks}


def channel_for(
    kind: str,
    *,
    team: Any = None,
    account: Any = None,
    delivery: Optional[str] = None,
) -> str:
    """The channel one alert goes by on one team: the team's own pick for the kind, else the
    account's, else the account's `delivery`, else email. `team` and `account` are `channels`
    values as stored (see `parse_channels`). A kind this version doesn't know follows `delivery`."""
    for picks in (team, account):
        picked = parse_channels(picks).get(kind)
        if picked is not None:
            return picked
    return delivery if delivery in DELIVERIES else DEFAULT_CHANNEL


def emails(channel: str) -> bool:
    """The channel sends an email (it is `email` or `both`)."""
    return channel in (EMAIL, BOTH)


def pushes(channel: str) -> bool:
    """The channel sends a push (it is `push` or `both`)."""
    return channel in (PUSH, BOTH)

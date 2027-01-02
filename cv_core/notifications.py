"""
What every alert says to the user it is for. Each function takes what happened and gives an `Alert`: the title, the line
a push shows, the email's text and the page a tap opens, for the kind of alert that the user picks a way for
(cv_core.alert_channels).

Nothing is sent here. The service that knows what happened hands the alert to the notification service (`notifier`, in
the repo gofer), which finds the user's pick, address and devices, and is the only one that sends. The data platform
sends `lineup_alert`, `auto_lineup` and `daily_actions`; the backend `scheduled_pickup`, `stream_lane` and
`late_scratch`, and Dime's pause, whose words are its own (services/ai/acting.py there).

`moves` are the backend's fill-plan entries: dicts with `player_id`, `name`,
`from_slot_id`, `from_slot`, `to_slot_id`, `to_slot`, `role` (`start` |
`bench` | `shift`) and an optional `note` ("vs LAL · 7:30 PM" on a start,
"no game today" / "OUT" on a bench). `unfilled` entries carry `name`, `slot`
and `reason`. `team` is a row of usr.teams.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, TypedDict
from zoneinfo import ZoneInfo

from cv_core.alert_channels import (
    AUTO_LINEUP,
    DAILY_ACTIONS,
    LATE_SCRATCH,
    LINEUP_ALERT,
    SCHEDULED_PICKUP,
    STREAM_LANE,
    Kind,
)

AUTO_LINEUP_DISCLAIMER = (
    "Auto-lineup only fills empty or idle slots with players who have a game today; "
    "it never benches a healthy starter and never touches IR."
)
UNVERIFIED_SUFFIX = " (not yet confirmed by ESPN — please check your roster)"
SIGNATURE = "-- Court Vision"
# Who decided a verdict (nba.player_availability.decided_by), as the email names it
VERDICT_SOURCES = {
    "nba_report": "the NBA injury report",
    "nba_boxscore": "the NBA box score",
    "espn_injuries": "ESPN's injury list",
    "espn_fantasy": "ESPN fantasy",
    "news_claim": "a news report",
}
# Where a tap on a push opens: Home has every team and its moves
URL_TEAM = "/home"
# A push's line comes from the email: these lines only frame it
FRAMING = ("Team:", "First game today:", "Pickup for:", "Stream lane on:")
MOVES_SHOWN = 3
# A push's lead when the moves it lists were made but ESPN's re-read didn't confirm them
UNVERIFIED_LEAD = "Not yet confirmed by ESPN. "


class Alert(TypedDict):
    """One alert, with all its texts. Its fields are the notification service's (`Notification` in typestry's
    `notifier`), without the ones that say whom it is for."""

    kind: Kind
    team_id: int
    title: str      # the email's subject, and the push's title without a leading "Court Vision: "
    line: str       # what a push shows under the title; the title and this are cut to what a phone shows
    body: str       # the email's text
    url: str
    tag: str        # a newer push with the same tag replaces the older one; "" for one of its own


@dataclass(frozen=True)
class NotificationResult:
    """What became of an alert. `success`: it reached the user, or they picked Off for its kind (`muted`: nothing was
    sent, and nothing failed)."""

    success: bool
    error: Optional[str] = None
    muted: bool = False


# ---- the alerts ---------------------------------------------------------------


def lineup_alert(team, moves: list[dict], unfilled: list[dict], first_game_time, *,
                 extra_lines: Optional[list[str]] = None, kind: Kind = LINEUP_ALERT) -> Alert:
    """
    The lineup moves the backend suggests for today.

    Args:
        moves: Fill-plan moves (see module docstring)
        unfilled: Bench players with no eligible open slot
        first_game_time: datetime.time (ET) of today's first game, or a preformatted string
        extra_lines: Appended before the signature (e.g. why auto-lineup could not apply)
        kind: LINEUP_ALERT for the suggestions (Lineup at Notify), or AUTO_LINEUP when auto-lineup
            tried and couldn't make them (Lineup at Act or AI)
    """
    text = _moves_text(moves)
    # Why auto-lineup couldn't apply them, and what to do (reconnect ESPN), comes first: a
    # push-only account gets no email to read it in
    lead = " ".join(line if line[-1] in ".!?" else f"{line}." for line in
                    (line.strip() for line in extra_lines or []) if line)
    line = " ".join(part for part in (lead, f"{_team_name(team)}: {text}" if text else "") if part)
    return _alert(kind, team, f"Court Vision: {len(moves)} suggested lineup move(s) before today's games",
                  _alert_body(team, moves, unfilled, first_game_time, extra_lines), line, tag=_lineup_tag(team))


def auto_lineup(team, moves: list[dict], unfilled: list[dict], first_game_time, *,
                verified: Optional[bool] = None) -> Alert:
    """
    What auto-lineup just applied to the ESPN roster.

    Args:
        verified: Whether the backend's re-read confirmed the moves; False adds a
            "please check your roster" note, None says nothing about it.
    """
    line = _moves_text(moves)
    if line and verified is False:
        line = f"{UNVERIFIED_LEAD}{line}"
    return _alert(AUTO_LINEUP, team, f"Court Vision set your lineup for {_team_name(team)}: {len(moves)} move(s)",
                  _summary_body(team, moves, unfilled, first_game_time, verified), line, tag=_lineup_tag(team))


def scheduled_pickup(team, result: dict) -> Alert:
    """
    What became of a scheduled pickup. A stream lane's pickup goes by the Stream lanes pick, any other by
    Scheduled pickups'.

    Args:
        result: The backend's PickupResult as a dict — `outcome` (executed |
            skipped | failed | expired), `reason`, `detail`, `add` / `drop`
            ({name, team}), `nba_date` (ISO), `seated_slot`, `verified`, and for a
            stream lane's pickup `lane_id` (and `lane`, its details, when they were read).
    """
    title, body = _pickup_email(_team_name(team), result)
    return _alert(STREAM_LANE if _is_lane_pickup(result) else SCHEDULED_PICKUP, team, title, body)


def stream_lane(team, notice: dict) -> Alert:
    """
    That a stream lane could not act by itself.

    Args:
        notice: The backend's LaneNotice as a dict — `action` (paused | blocked),
            `reason`, `detail`, `holder` ({name}), `nba_date` (ISO), `ended` (the
            lane ended with it).
    """
    title, body = _lane_notice_email(_team_name(team), notice)
    return _alert(STREAM_LANE, team, title, body)


def late_scratch(team, result: dict) -> Alert:
    """
    The swap a late scratch made on the ESPN lineup, or suggests.

    Args:
        result: The backend's LineupReactTeam as a dict plus the change it answers:
            `outcome` (applied, or planned / rejected / failed: a suggestion),
            `level` (notify | act), `reason`, `player_name`, `verdict` (out |
            doubtful | available), `injury` (the reason, "Left Ankle; Sprain"),
            `source` (decided_by), `changed_at` (ISO), `moves`, `verified`.
    """
    title, body = _late_scratch_email(_team_name(team), result)
    # Led as the email heads its moves: unconfirmed, a write that may have gone, or a suggestion
    line = _moves_text(result.get("moves") or [])
    if line and result.get("outcome") == "applied":
        if result.get("verified") is False:
            line = f"{UNVERIFIED_LEAD}{line}"
    elif line and result.get("outcome") == "failed" and result.get("reason") == "write_uncertain":
        line = f"Tried on ESPN, not confirmed: {line}"
    elif line:
        line = f"Suggested: {line}"
    return _alert(LATE_SCRATCH, team, title, body, line, tag=_lineup_tag(team))


def daily_actions(team, result: dict) -> Alert:
    """
    What Daily actions at Act made on the ESPN roster before today's games.

    Args:
        result: The backend's DailyActionsRunData as a dict: `outcome` (applied, or
            rejected: nothing went), `reason`, `ir_moves` (fill-plan-shaped moves to or
            off IR), `adds` (each `player` {name, team}, `detail`, `verified`), `held`
            (why a spot was left open or a later move didn't go), `open_spots`,
            `first_game_time_et`.
    """
    title, body = _daily_actions_email(_team_name(team), result)
    # What was made, as the email lists it ("  - Moved X to IR"); a refusal's first line otherwise
    made = [line[4:] for line in body.splitlines() if line.startswith("  - ")]
    line = _join([line.removesuffix(UNVERIFIED_SUFFIX) for line in made])
    if line and any(add.get("verified") is False for add in result.get("adds") or []):
        # Said first, so a cut text or "and N more" never hides it
        line = f"{UNVERIFIED_LEAD}{line}"
    return _alert(DAILY_ACTIONS, team, title, body, line)


def _alert(kind: Kind, team, title: str, body: str, line: str = "", *, tag: str = "") -> Alert:
    """`line`: left out, the first of the email's lines that says something."""
    return {"kind": kind, "team_id": team.team_id, "title": title, "line": line or _first_line(body), "body": body,
            "url": URL_TEAM, "tag": tag}


def _lineup_tag(team) -> str:
    """One lineup notification per team on a device: a newer one replaces the last."""
    return f"lineup:{team.team_id}"


# ---- their words --------------------------------------------------------------


def _alert_body(
    team,
    moves: list[dict],
    unfilled: list[dict],
    first_game_time,
    extra_lines: Optional[list[str]] = None,
) -> str:
    lines = _header_lines(team, first_game_time)
    lines.append(f"Suggested lineup moves ({len(moves)}):")
    lines.extend(_render_moves(moves))
    lines.extend(_render_unfilled(unfilled))
    if extra_lines:
        lines.append("")
        lines.extend(extra_lines)
    lines.append("")
    lines.append(SIGNATURE)
    return "\n".join(lines)


def _summary_body(
    team,
    moves: list[dict],
    unfilled: list[dict],
    first_game_time,
    verified: Optional[bool],
) -> str:
    lines = _header_lines(team, first_game_time)
    heading = "Applied to ESPN:"
    if verified is False:
        heading += UNVERIFIED_SUFFIX
    lines.append(heading)
    lines.extend(_render_moves(moves))
    lines.extend(_render_unfilled(unfilled))
    lines.append("")
    lines.append(AUTO_LINEUP_DISCLAIMER)
    lines.append("")
    lines.append(SIGNATURE)
    return "\n".join(lines)


def _pickup_email(team_name: str, result: dict) -> tuple[str, str]:
    """Subject and body for one settled scheduled pickup."""
    add = (result.get("add") or {}).get("name") or "the player"
    drop = (result.get("drop") or {}).get("name")
    day = _format_day(result.get("nba_date"))
    outcome = result.get("outcome")
    reason = result.get("reason") or ""
    detail = result.get("detail")
    lines = [f"Team: {team_name}", f"Pickup for: {day}", ""]

    if outcome == "executed":
        subject = f"Court Vision picked up {add} for {team_name}"
        made = f"Added {add}" + (f", dropped {drop}" if drop and reason not in ("drop_missing", "drop_locked",
                                                                             "drop_protected") else "")
        made += " on a waiver claim." if reason == "claim_won" else " on ESPN."
        if result.get("verified") is False:
            made += UNVERIFIED_SUFFIX
        lines.append(made)
        seat = result.get("seated_slot")
        if seat:
            lines.append(f"He is in your {seat} slot for {day}.")
        else:
            lines.append(f"He is on your bench for {day} — set your lineup.")
        if reason == "drop_missing" and drop:
            lines.append(f"{drop} was no longer on your roster, so this was an add only.")
        elif reason == "drop_locked" and drop:
            lines.append(f"{drop} was locked for the day, so this was an add only.")
        elif reason == "drop_protected" and drop:
            # The roster lock (backend services/roster_protection.py): protected after scheduling
            lines.append(f"{drop} is protected, so this was an add only.")
    elif outcome == "skipped":
        subject = f"Pickup skipped: {add} for {team_name}"
        why = {
            "unavailable": f"{add} is no longer available in your league.",
            "already_on_roster": f"{add} is already on your roster.",
            "drop_missing": f"{drop} is no longer on your roster and there was no open seat.",
            "drop_locked": f"{drop} was locked for the day and there was no open seat.",
            # A lane's switch is skipped whatever the seats (its add alone would leave the spot to no one)
            "drop_protected": (f"{drop} is protected." if _is_lane_pickup(result)
                               else f"{drop} is protected and there was no open seat."),
            "roster_full": "your roster is full.",
            "acquisition_limit": "you had used every add your league allows for it.",
            "claim_lost": "your waiver claim was in, and another team's came before it.",
            "claim_canceled": "its waiver claim was taken back on ESPN.",
        }.get(reason, (reason or "nothing to do") + ".")
        lines.append(f"The pickup was not made: {why}")
        lines.append("Nothing was changed on ESPN.")
    elif outcome == "expired":
        subject = f"Pickup missed: {add} for {team_name}"
        why = {
            "locked_on_day": f"{add} was locked by the time the move was possible.",
            "deadline": "the day's games started before the move was possible.",
            "day_passed": "the day had already passed.",
        }.get(reason, (reason or "the window closed") + ".")
        lines.append(f"The pickup could not be made in time: {why}")
        lines.append("Nothing was changed on ESPN.")
    else:
        subject = f"Pickup failed: {add} for {team_name}"
        why = {
            "espn_rejected": "ESPN refused the transaction.",
            "auth_expired": "your ESPN connection has expired — reconnect it on Court Vision.",
            "max_attempts": "it was retried too many times without going through.",
            "team_not_found": "the team is no longer on Court Vision.",
            "claim_failed": "ESPN didn't grant the waiver claim.",
        }.get(reason, (reason or "an unexpected error") + ".")
        # Its waiver claim was in, and ESPN has neither it nor how it ended, or the pickup was given up on while it was in:
        # then what it was last put off for is in `detail`
        claimed = reason == "claim_unseen" or reason == "max_attempts" and str(detail or "").startswith("claim_")
        if claimed:
            why = "its waiver claim went in, and ESPN hasn't shown what became of it."
        lines.append(f"The pickup failed: {why}")
        if detail and reason == "espn_rejected":
            lines.append(f"ESPN said: {detail}")
        elif detail and reason == "claim_failed":
            lines.append(f"{detail}.")
        lines.append(f"Look on ESPN whether {add} is on your team." if claimed else "Nothing was changed on ESPN.")

    if _is_lane_pickup(result):
        # Without its details (lane bookkeeping failed) it is still the lane's, told without them
        lane = result.get("lane") or {}
        subject = {
            "executed": f"Stream lane picked up {add} for {team_name}",
            "skipped": f"Stream lane skipped {add} for {team_name}",
            "expired": f"Stream lane missed {add} for {team_name}",
        }.get(outcome, f"Stream lane pickup failed: {add} for {team_name}")
        lines.extend(_lane_pickup_lines(lane, outcome, add, drop, reason=reason))

    lines.append("")
    lines.append(SIGNATURE)
    return subject, "\n".join(lines)


def _is_lane_pickup(result: dict) -> bool:
    """A stream lane's pickup: by its details, or by its id alone. A pickup whose lane bookkeeping
    failed still arrives with `lane_id` and without `lane`, and is the lane's all the same: it is
    routed and told as one."""
    return bool(result.get("lane") or result.get("lane_id"))


def _lane_pickup_lines(lane: dict, outcome, add: str, drop, *, reason: str = "") -> list[str]:
    """What a stream lane's pickup adds: that the lane made it (and ends with it, on the matchup's
    last day), and how it compares with the projection shown before it (which can change as the
    market does). A switch skipped because the spot's player is protected ends the lane."""
    ends = "for the matchup's last day: the lane ends with the matchup." if lane.get("last_day") else None
    if outcome != "executed" and reason == "drop_protected":
        return ["", "This was your stream lane's pickup. You protected the spot's player, so the lane has ended."]
    if outcome != "executed":
        return ["", f"This was your stream lane's pickup {ends}" if ends
                else "This was your stream lane's pickup. The lane carries on and re-plans before the next day."]
    lines = ["", f"Your stream lane made this move {ends}" if ends
             else "Your stream lane made this move: it re-plans the spot before each day."]
    projected = (lane.get("projected") or {}).get("name")
    why = lane.get("why")
    if projected:
        if why == "as_projected":
            lines.append("This was the move the lane had projected.")
        elif why == "projected_gone":
            lines.append(f"The lane had projected {projected} for this day, but {projected} was no longer "
                         f"available, so it picked {add}.")
        elif why == "replanned" and projected == drop:
            lines.append(f"The lane had projected keeping {drop} for this day; with the latest projections "
                         f"{add} was the better pick.")
        elif why == "replanned":
            lines.append(f"The lane had projected {projected} for this day; with the latest projections "
                         f"{add} was the better pick.")
    return lines


def _lane_notice_email(team_name: str, notice: dict) -> tuple[str, str]:
    """Subject and body for a stream lane that paused, or a day it missed."""
    holder = (notice.get("holder") or {}).get("name") or "the spot's player"
    reason = notice.get("reason") or ""
    lines = [f"Team: {team_name}", f"Stream lane on: {holder}'s spot", ""]
    if notice.get("action") == "paused":
        subject = f"Stream lane paused for {team_name}"
        why = {
            "holder_gone": f"{holder} is no longer on your roster, so the lane has no spot to stream. "
                           "Start a new lane from a seat on Court Vision.",
            "auth_expired": "your ESPN connection has expired — reconnect it on Court Vision, then resume the lane.",
            "provider_not_supported": "your league's rosters can't be changed from Court Vision.",
            "waiver_period_unsupported": "your league's waiver period is longer than stream lanes support.",
        }.get(reason, f"{reason or 'an unexpected problem'}. Resume it on Court Vision when it is fixed.")
        lines.append(f"The lane paused: {why}")
        lines.append("The lane won't change anything else on ESPN." if reason == "holder_gone"
                     else "Nothing more will be changed on ESPN until you resume it.")
    else:
        day = _format_day(notice.get("nba_date"))
        subject = f"Stream lane missed a day for {team_name}"
        lines.append(f"No decision was made in time for {day}, so the spot stayed as it was.")
        lines.append("The matchup has no day left, so the lane has ended." if notice.get("ended")
                     else "The lane carries on with the next day.")
    lines.append("")
    lines.append(SIGNATURE)
    return subject, "\n".join(lines)


def _late_scratch_email(team_name: str, result: dict) -> tuple[str, str]:
    """Subject and body for one late-scratch swap: made (applied) or suggested (planned)."""
    player = result.get("player_name") or "a player"
    verdict = result.get("verdict") or "out"
    applied = result.get("outcome") == "applied"
    # The write raised after it was sent: ESPN may have taken it.
    uncertain = result.get("outcome") == "failed" and result.get("reason") == "write_uncertain"
    because = (f"{player} was upgraded to available" if verdict == "available"
               else f"{player} was ruled {verdict}")
    injury = result.get("injury")
    source = VERDICT_SOURCES.get(result.get("source") or "", result.get("source"))
    why = ", ".join(x for x in (injury, f"per {source}" if source else None) if x)
    when = _format_clock(result.get("changed_at"))
    line = f"Because {because}" + (f" ({why})" if why else "") + (f" at {when}" if when else "") + ":"

    if verdict == "available":
        subject = (f"{player} is available: Court Vision started him for {team_name}" if applied
                   else f"{player} is available: a lineup swap for {team_name}")
    else:
        subject = (f"{player} ruled {verdict}: Court Vision benched him for {team_name}" if applied
                   else f"{player} ruled {verdict}: a lineup swap for {team_name}")

    lines = [f"Team: {team_name}", "", line, ""]
    if applied:
        heading = "Applied to ESPN:"
        if result.get("verified") is False:
            heading += UNVERIFIED_SUFFIX
        lines.append(heading)
    else:
        lines.append("Tried on ESPN, not confirmed:" if uncertain else "Suggested swap:")
    lines.extend(_render_moves(result.get("moves") or []))
    lines.append("")
    if applied:
        lines.append("Only this swap was made; the rest of your lineup is as you set it.")
        if verdict != "available":
            lines.append(f"If {player} is upgraded again before his game, this swap is not undone.")
    else:
        why_not = _late_scratch_not_made(result)
        if why_not:
            lines.append(why_not)
        lines.append("If it isn't on ESPN, make it in Court Vision's Week desk or on ESPN." if uncertain
                     else "Nothing was changed on ESPN. Make the swap in Court Vision's Week desk or on ESPN.")
    lines.append("")
    lines.append(SIGNATURE)
    return subject, "\n".join(lines)


def _daily_actions_email(team_name: str, result: dict) -> tuple[str, str]:
    """Subject and body for one team's daily actions at Act: what was made (applied) or why
    nothing was (rejected)."""
    ir_moves = result.get("ir_moves") or []
    adds = result.get("adds") or []
    did: list[str] = []
    lines_made: list[str] = []
    for move in ir_moves:
        name = move.get("name") or f"player {move.get('player_id', '?')}"
        note = f" ({move['note']})" if move.get("note") else ""
        if move.get("to_slot") == "IR":
            did.append(f"moved {name} to IR")
            lines_made.append(f"Moved {name} to IR{note}")
        else:
            did.append(f"moved {name} off IR")
            lines_made.append(f"Moved {name} off IR to {move.get('to_slot') or 'the bench'}{note}")
    for add in adds:
        player = add.get("player") or {}
        name = player.get("name") or "a free agent"
        did.append(f"picked up {name}")
        team = f" ({player['team']})" if player.get("team") else ""
        line = f"Picked up {name}{team} for an open roster spot"
        if add.get("verified") is False:
            line += UNVERIFIED_SUFFIX
        lines_made.append(line)
        if add.get("detail"):
            lines_made.append(f"   {add['detail']}")

    lines = [f"Team: {team_name}"]
    tip = result.get("first_game_time_et")
    if tip:
        try:
            from datetime import time as _time
            tip = _time.fromisoformat(str(tip)).strftime("%-I:%M %p ET")
        except ValueError:
            pass
        lines.append(f"First game today: {tip}")
    lines.append("")
    if result.get("outcome") == "applied" and did:
        what = did[0] if len(did) == 1 else ", ".join(did[:-1]) + " and " + did[-1]
        subject = f"Court Vision {what} for {team_name}"
        lines.append("Your Daily actions are at Act, so before today's games Court Vision made these on ESPN:")
        lines.extend(f"  {line}" if line.startswith("   ") else f"  - {line}" for line in lines_made)
    else:
        reason = (result.get("reason") or "").removeprefix("PROVIDER_AUTH_EXPIRED: ")
        subject = f"Court Vision couldn't make today's daily actions for {team_name}"
        lines.append("Your Daily actions are at Act, but ESPN didn't take the first move, so nothing was changed"
                     + (f": {reason}" if reason else "."))
    if result.get("held"):
        lines.append("")
        lines.append(f"Not made: {result['held']}.".replace("..", "."))
    lines.append("")
    lines.append("Nobody was dropped: the day's drop-and-add swap is yours to make in Court Vision's Week desk.")
    if adds:
        lines.append("A pickup joins your bench; your Lineup automation decides whether he starts tonight.")
    lines.append("")
    lines.append(SIGNATURE)
    return subject, "\n".join(lines)


def _late_scratch_not_made(result: dict) -> Optional[str]:
    """Why a swap the team's Act level asked for wasn't made; None at Notify."""
    if result.get("level") != "act":
        return None
    outcome = result.get("outcome")
    reason = result.get("reason") or ""
    if outcome == "planned" and reason == "writes_disabled":
        return "Court Vision didn't make it: its lineup writes are switched off right now."
    if outcome == "planned" and reason.startswith("can_write:"):
        return "Court Vision didn't make it: ESPN isn't taking lineup changes for this team right now."
    if outcome == "failed" and reason == "write_uncertain":
        return "Court Vision tried to make it but couldn't confirm whether ESPN took it: check your lineup on ESPN."
    if outcome in ("rejected", "failed"):
        return "Court Vision tried to make it, but ESPN didn't take it" + (f" ({reason})." if reason else ".")
    return None


def _format_clock(iso_time) -> Optional[str]:
    """\"4:30 PM ET\" from an ISO timestamp (UTC when it has no zone); None when it is not one."""
    if not iso_time:
        return None
    try:
        at = iso_time if isinstance(iso_time, datetime) else datetime.fromisoformat(str(iso_time))
    except ValueError:
        return None
    if at.tzinfo is None:
        at = at.replace(tzinfo=ZoneInfo("UTC"))
    return at.astimezone(ZoneInfo("America/New_York")).strftime("%-I:%M %p ET")


def _format_day(iso_date) -> str:
    """\"Thu, Nov 12\" from an ISO date; the raw value when it is not one."""
    if not iso_date:
        return "that day"
    try:
        from datetime import date as _date
        d = _date.fromisoformat(str(iso_date))
    except ValueError:
        return str(iso_date)
    return f"{d.strftime('%a')}, {d.strftime('%b')} {d.day}"


def _header_lines(team, first_game_time) -> list[str]:
    return [
        f"Team: {_team_name(team)}",
        f"First game today: {_format_game_time(first_game_time)}",
        "",
    ]


def _render_moves(moves: list[dict]) -> list[str]:
    """Number each swap: a `start` move followed by the `bench`/`shift` moves it displaces."""
    groups: list[list[dict]] = []
    for move in moves:
        role = move.get("role")
        if role == "start" or not groups:
            groups.append([move])
        else:
            groups[-1].append(move)

    lines: list[str] = []
    for number, group in enumerate(groups, 1):
        first = True
        for move in group:
            prefix = f"  {number}. " if first else "     "
            lines.append(prefix + _describe_move(move))
            first = False
    return lines


def _describe_move(move: dict) -> str:
    name = move.get("name") or f"player {move.get('player_id', '?')}"
    role = move.get("role")
    note = move.get("note")
    suffix = f" ({note})" if note else ""
    if role == "start":
        return f"Start {name} at {move.get('to_slot', '?')}{suffix}"
    if role == "bench":
        return f"Bench {name}{suffix}"
    if role == "shift":
        return f"Shift {name} {move.get('from_slot', '?')}→{move.get('to_slot', '?')}{suffix}"
    return f"Move {name} {move.get('from_slot', '?')}→{move.get('to_slot', '?')}{suffix}"


def _render_unfilled(unfilled: list[dict]) -> list[str]:
    if not unfilled:
        return []
    lines = ["", "Still on the bench (no eligible open slot):"]
    for entry in unfilled:
        name = entry.get("name") or f"player {entry.get('player_id', '?')}"
        slot = entry.get("slot") or "BE"
        reason = entry.get("reason") or "no eligible open slot"
        lines.append(f"  - {name} ({slot}): {reason}")
    return lines


def _team_name(team) -> str:
    try:
        league_info = json.loads(team.league_info)
        return league_info.get("team_name") or "Your Team"
    except (json.JSONDecodeError, AttributeError, TypeError):
        return "Your Team"


def _format_game_time(first_game_time) -> str:
    if first_game_time is None:
        return "TBD"
    if hasattr(first_game_time, "strftime"):
        return first_game_time.strftime("%I:%M %p ET")
    return str(first_game_time)


def _first_line(body: str) -> str:
    for line in body.splitlines():
        line = line.strip()
        if line and line != SIGNATURE and not line.startswith(FRAMING):
            return line
    return ""


def _join(items: list[str]) -> str:
    """The first few items joined, "and N more" for the rest."""
    shown = [item for item in items if item][:MOVES_SHOWN]
    if not shown:
        return ""
    rest = len([item for item in items if item]) - len(shown)
    return "; ".join(shown) + (f" and {rest} more" if rest > 0 else "")


def _moves_text(moves: list[dict]) -> str:
    return _join([_describe_move(move) for move in moves])

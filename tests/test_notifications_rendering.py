"""
`cv_core.notifications`: what each alert says. The title and the email's text, swap by swap, with the unfilled block, the
extra lines and the unverified note in the right places; and what a push shows of it: its line, its tag, its page.
"""

import json
from datetime import time
from types import SimpleNamespace

import pytest

from cv_core.alert_channels import AUTO_LINEUP
from cv_core.notifications import (
    AUTO_LINEUP_DISCLAIMER,
    SIGNATURE,
    auto_lineup,
    daily_actions,
    late_scratch,
    lineup_alert,
    scheduled_pickup,
    stream_lane,
)

pytestmark = pytest.mark.unit

MOVES = [
    {"player_id": 1, "name": "Bench Guy", "from_slot": "BE", "to_slot": "UT", "role": "start", "note": "vs LAL · 7:30 PM"},
    {"player_id": 2, "name": "Idle Starter", "from_slot": "UT", "to_slot": "BE", "role": "bench", "note": "no game today"},
    {"player_id": 4, "name": "Second Sub", "from_slot": "BE", "to_slot": "G", "role": "start", "note": None},
    {"player_id": 5, "name": "Point Guard", "from_slot": "PG", "to_slot": "BE", "role": "bench", "note": "OUT"},
    {"player_id": 6, "name": "Shifter", "from_slot": "G", "to_slot": "PG", "role": "shift", "note": None},
]
UNFILLED = [{"player_id": 3, "name": "Third Man", "slot": "BE", "reason": "no eligible open slot"}]

TEAM = SimpleNamespace(team_id=7, league_info=json.dumps({"team_name": "Hoop Dreams"}))


def pickup_email(result):
    alert = scheduled_pickup(TEAM, result)
    return alert["title"], alert["body"]


def test_alert_body_groups_swaps_and_lists_unfilled():
    alert = lineup_alert(TEAM, MOVES, UNFILLED, time(19, 30))

    assert alert["title"] == "Court Vision: 5 suggested lineup move(s) before today's games"
    assert alert["body"] == "\n".join([
        "Team: Hoop Dreams",
        "First game today: 07:30 PM ET",
        "",
        "Suggested lineup moves (5):",
        "  1. Start Bench Guy at UT (vs LAL · 7:30 PM)",
        "     Bench Idle Starter (no game today)",
        "  2. Start Second Sub at G",
        "     Bench Point Guard (OUT)",
        "     Shift Shifter G→PG",
        "",
        "Still on the bench (no eligible open slot):",
        "  - Third Man (BE): no eligible open slot",
        "",
        "-- Court Vision",
    ])


def test_alert_extra_lines_sit_before_the_signature():
    body = lineup_alert(
        TEAM, MOVES[:2], [], time(19, 30),
        extra_lines=["Auto-lineup could not apply these moves: locked", "Reconnect ESPN."],
    )["body"]
    assert body.endswith(
        "  1. Start Bench Guy at UT (vs LAL · 7:30 PM)\n"
        "     Bench Idle Starter (no game today)\n"
        "\n"
        "Auto-lineup could not apply these moves: locked\n"
        "Reconnect ESPN.\n"
        "\n"
        "-- Court Vision"
    )
    assert "Still on the bench" not in body


def test_summary_body_verified():
    alert = auto_lineup(TEAM, MOVES[:2], UNFILLED, time(19, 30), verified=True)

    assert alert["title"] == "Court Vision set your lineup for Hoop Dreams: 2 move(s)"
    assert alert["body"] == "\n".join([
        "Team: Hoop Dreams",
        "First game today: 07:30 PM ET",
        "",
        "Applied to ESPN:",
        "  1. Start Bench Guy at UT (vs LAL · 7:30 PM)",
        "     Bench Idle Starter (no game today)",
        "",
        "Still on the bench (no eligible open slot):",
        "  - Third Man (BE): no eligible open slot",
        "",
        AUTO_LINEUP_DISCLAIMER,
        "",
        "-- Court Vision",
    ])


def test_summary_body_flags_unverified_writes():
    body = auto_lineup(TEAM, MOVES[:2], [], time(19, 30), verified=False)["body"]
    assert "Applied to ESPN: (not yet confirmed by ESPN — please check your roster)" in body
    assert "Still on the bench" not in body


def test_summary_says_nothing_about_verification_when_unknown():
    assert "not yet confirmed" not in auto_lineup(TEAM, MOVES[:2], [], time(19, 30), verified=None)["body"]


def test_header_tolerates_missing_team_name_and_string_times():
    team = SimpleNamespace(team_id=7, league_info="not json")
    body = lineup_alert(team, MOVES[:2], [], "7:30 PM ET")["body"]
    assert body.startswith("Team: Your Team\nFirst game today: 7:30 PM ET\n")

    assert "First game today: TBD" in lineup_alert(team, MOVES[:2], [], None)["body"]


# ---- stream lanes ----------------------------------------------------------------------------


def _pickup(outcome="executed", reason=None, lane=None):
    return {"outcome": outcome, "reason": reason, "add": {"name": "Kawhi Leonard"}, "drop": {"name": "Anthony Edwards"},
            "nba_date": "2026-11-17", "seated_slot": "UT", "verified": True, "lane": lane}


@pytest.mark.parametrize("projected, why, line", [
    ("Kawhi Leonard", "as_projected", "This was the move the lane had projected."),
    ("Joel Embiid", "projected_gone", "The lane had projected Joel Embiid for this day, but Joel Embiid was no longer "
                                      "available, so it picked Kawhi Leonard."),
    ("Joel Embiid", "replanned", "The lane had projected Joel Embiid for this day; with the latest projections "
                                 "Kawhi Leonard was the better pick."),
    ("Anthony Edwards", "replanned", "The lane had projected keeping Anthony Edwards for this day; with the latest "
                                     "projections Kawhi Leonard was the better pick."),
])
def test_a_lane_pickup_says_how_it_compares_with_the_projection(projected, why, line):
    subject, body = pickup_email(_pickup(lane={"lane_id": 7, "notify": "email", "projected": {"name": projected}, "why": why}))
    assert subject == "Stream lane picked up Kawhi Leonard for Hoop Dreams"
    assert "Your stream lane made this move" in body and line in body


def test_a_lane_pickup_that_did_not_go_through_and_a_users_own_pickup():
    subject, body = pickup_email(_pickup("skipped", "unavailable", lane={"lane_id": 7, "notify": "email"}))
    assert subject == "Stream lane skipped Kawhi Leonard for Hoop Dreams"
    assert "re-plans before the next day" in body and "made this move" not in body
    subject, body = pickup_email(_pickup())
    assert subject == "Court Vision picked up Kawhi Leonard for Hoop Dreams" and "stream lane" not in body


def test_a_pickup_whose_drop_was_protected_says_so():
    """The roster lock (backend services/roster_protection.py): protected after the pickup was scheduled."""
    subject, body = pickup_email(_pickup("executed", "drop_protected"))
    assert subject == "Court Vision picked up Kawhi Leonard for Hoop Dreams"
    assert "Added Kawhi Leonard on ESPN." in body and "dropped Anthony Edwards" not in body
    assert "Anthony Edwards is protected, so this was an add only." in body
    _, body = pickup_email(_pickup("skipped", "drop_protected"))
    assert "The pickup was not made: Anthony Edwards is protected and there was no open seat." in body


@pytest.mark.parametrize("outcome, reason, detail, subject, said", [
    ("executed", "claim_won", None, "Court Vision picked up Kawhi Leonard for Hoop Dreams",
     ["Added Kawhi Leonard, dropped Anthony Edwards on a waiver claim.", "He is in your UT slot"]),
    ("skipped", "claim_lost", None, "Pickup skipped: Kawhi Leonard for Hoop Dreams",
     ["The pickup was not made: your waiver claim was in, and another team's came before it.", "Nothing was changed on ESPN."]),
    ("skipped", "claim_canceled", None, "Pickup skipped: Kawhi Leonard for Hoop Dreams",
     ["The pickup was not made: its waiver claim was taken back on ESPN."]),
    ("failed", "claim_failed", "ESPN ran the claim and said NEWRULE", "Pickup failed: Kawhi Leonard for Hoop Dreams",
     ["The pickup failed: ESPN didn't grant the waiver claim.", "ESPN ran the claim and said NEWRULE.", "Nothing was changed on ESPN."]),
])
def test_a_pickup_that_put_in_a_waiver_claim_says_how_it_ended(outcome, reason, detail, subject, said):
    got, body = pickup_email({**_pickup(outcome, reason), "detail": detail})
    assert got == subject and all(line in body for line in said)


@pytest.mark.parametrize("reason, detail", [("max_attempts", "claim_in"), ("max_attempts", "claim_unseen: no answer"),
                                            ("claim_unseen", None)])
def test_a_pickup_whose_claim_nobody_saw_end_never_says_that_nothing_changed(reason, detail):
    _, body = pickup_email({**_pickup("failed", reason), "detail": detail})
    assert "its waiver claim went in, and ESPN hasn't shown what became of it." in body
    assert "Look on ESPN whether Kawhi Leonard is on your team." in body and "Nothing was changed" not in body


def test_a_lane_switch_skipped_for_a_protected_player_says_the_lane_ended():
    subject, body = pickup_email(_pickup("skipped", "drop_protected", lane={"lane_id": 7, "notify": "email"}))
    assert subject == "Stream lane skipped Kawhi Leonard for Hoop Dreams"
    assert "The pickup was not made: Anthony Edwards is protected." in body
    assert "You protected the spot's player, so the lane has ended." in body and "re-plans" not in body


@pytest.mark.parametrize("outcome, reason, subject, line", [
    ("executed", None, "Stream lane picked up Kawhi Leonard for Hoop Dreams", "Your stream lane made this move"),
    ("skipped", "drop_protected", "Stream lane skipped Kawhi Leonard for Hoop Dreams",
     "You protected the spot's player, so the lane has ended."),
])
def test_a_lane_pickup_without_its_details_is_still_told_as_the_lanes(outcome, reason, subject, line):
    """Lane bookkeeping failed: the result carries the lane's id alone, is routed as a stream lane's,
    and reads as one (a protected spot ends the lane whatever the open seats)."""
    result = {**_pickup(outcome, reason), "lane_id": 7}
    got, body = pickup_email(result)
    assert got == subject and line in body
    if reason == "drop_protected":
        assert "The pickup was not made: Anthony Edwards is protected." in body and "no open seat" not in body


def test_lane_notices():
    holder = {"name": "Anthony Edwards"}
    alert = stream_lane(TEAM, {"action": "paused", "reason": "holder_gone", "holder": holder})
    assert alert["title"] == "Stream lane paused for Hoop Dreams"
    assert "Anthony Edwards is no longer on your roster" in alert["body"] and "won't change anything else" in alert["body"]
    alert = stream_lane(TEAM, {"action": "paused", "reason": "auth_expired", "holder": holder})
    assert "reconnect it on Court Vision" in alert["body"] and "until you resume it" in alert["body"]
    alert = stream_lane(TEAM, {"action": "blocked", "reason": "missed", "nba_date": "2026-11-17", "holder": holder})
    assert alert["title"] == "Stream lane missed a day for Hoop Dreams" and "Tue, Nov 17" in alert["body"]


@pytest.mark.parametrize("outcome, reason, line", [
    ("executed", None, "Your stream lane made this move for the matchup's last day: the lane ends with the matchup."),
    ("expired", "deadline", "This was your stream lane's pickup for the matchup's last day: the lane ends with the "
                            "matchup."),
])
def test_a_lane_pickup_for_the_matchups_last_day_says_the_lane_ends(outcome, reason, line):
    _, body = pickup_email(_pickup(outcome, reason, lane={"lane_id": 7, "notify": "email", "last_day": True}))
    assert line in body
    assert "carries on" not in body and "before each day" not in body


@pytest.mark.parametrize("ended, line", [
    (True, "The matchup has no day left, so the lane has ended."),
    (False, "The lane carries on with the next day."),
])
def test_a_missed_day_says_whether_the_lane_ended_with_it(ended, line):
    alert = stream_lane(TEAM, {"action": "blocked", "reason": "missed", "nba_date": "2026-11-22",
                               "holder": {"name": "Anthony Edwards"}, "ended": ended})
    assert alert["title"] == "Stream lane missed a day for Hoop Dreams"
    assert line in alert["body"] and ("carries on" in alert["body"]) is not ended


# ---- late scratches ---------------------------------------------------------------


SWAP = [
    {"player_id": 3, "name": "Josh Hart", "from_slot": "BE", "to_slot": "UT", "role": "start", "note": "vs BOS · 7:30 PM"},
    {"player_id": 2, "name": "Victor Wembanyama", "from_slot": "UT", "to_slot": "BE", "role": "bench", "note": "OUT"},
]


def _scratch(**kw):
    result = {"outcome": "applied", "level": "act", "reason": None, "player_name": "Victor Wembanyama",
              "verdict": "out", "injury": "Left Ankle; Sprain", "source": "espn_injuries",
              "changed_at": "2026-11-10T21:30:00+00:00", "moves": SWAP, "verified": True}
    result.update(kw)
    return result


def scratch_email(result):
    alert = late_scratch(TEAM, result)
    return alert["title"], alert["body"]


def test_a_late_scratch_swap_made_says_why_and_what_moved():
    subject, body = scratch_email(_scratch())
    assert subject == "Victor Wembanyama ruled out: Court Vision benched him for Hoop Dreams"
    assert body == "\n".join([
        "Team: Hoop Dreams",
        "",
        "Because Victor Wembanyama was ruled out (Left Ankle; Sprain, per ESPN's injury list) at 4:30 PM ET:",
        "",
        "Applied to ESPN:",
        "  1. Start Josh Hart at UT (vs BOS · 7:30 PM)",
        "     Bench Victor Wembanyama (OUT)",
        "",
        "Only this swap was made; the rest of your lineup is as you set it.",
        "If Victor Wembanyama is upgraded again before his game, this swap is not undone.",
        "",
        SIGNATURE,
    ])


def test_at_notify_the_swap_is_suggested_and_nothing_changed():
    subject, body = scratch_email(_scratch(outcome="planned", level="notify", reason="notify",
                                                          verdict="doubtful", verified=None))
    assert subject == "Victor Wembanyama ruled doubtful: a lineup swap for Hoop Dreams"
    assert "Suggested swap:" in body and "Applied to ESPN:" not in body
    assert "didn't make it" not in body
    assert "Nothing was changed on ESPN. Make the swap in Court Vision's Week desk or on ESPN." in body


@pytest.mark.parametrize("outcome,reason,line", [
    ("planned", "writes_disabled", "Court Vision didn't make it: its lineup writes are switched off right now."),
    ("planned", "can_write:espn_locked",
     "Court Vision didn't make it: ESPN isn't taking lineup changes for this team right now."),
    ("rejected", "ESPN says the roster is locked",
     "Court Vision tried to make it, but ESPN didn't take it (ESPN says the roster is locked)."),
])
def test_at_act_a_swap_not_made_says_why(outcome, reason, line):
    subject, body = scratch_email(_scratch(outcome=outcome, reason=reason, verified=None))
    assert subject == "Victor Wembanyama ruled out: a lineup swap for Hoop Dreams"
    assert line in body and "Suggested swap:" in body


def test_a_late_scratch_a_news_claim_decided_names_it_in_words_and_one_no_source_decided_names_none():
    body = late_scratch(TEAM, _scratch(source="news_claim", injury=None))["body"]
    assert "Because Victor Wembanyama was ruled out (per a news report) at 4:30 PM ET:" in body
    # A claim taken back with no other source speaking (NEWS_CLAIMS_LIVE=false): nobody to name.
    body = late_scratch(TEAM, _scratch(verdict="available", injury=None, source=None))["body"]
    assert "Because Victor Wembanyama was upgraded to available at 4:30 PM ET:" in body


def test_a_bench_player_cleared_to_play_and_an_unverified_write():
    subject, body = scratch_email(_scratch(verdict="available", injury=None, source="nba_boxscore",
                                                          changed_at=None, verified=False))
    assert subject == "Victor Wembanyama is available: Court Vision started him for Hoop Dreams"
    assert "Because Victor Wembanyama was upgraded to available (per the NBA box score):" in body
    assert "upgraded again" not in body
    assert body.splitlines()[4].startswith("Applied to ESPN:") and body.splitlines()[4] != "Applied to ESPN:"


def test_a_write_that_may_have_gone_through_says_check_espn():
    subject, body = scratch_email(_scratch(outcome="failed", reason="write_uncertain", verified=None))
    assert subject == "Victor Wembanyama ruled out: a lineup swap for Hoop Dreams"
    assert "Tried on ESPN, not confirmed:" in body and "Suggested swap:" not in body
    assert "Court Vision tried to make it but couldn't confirm whether ESPN took it: check your lineup on ESPN." in body
    assert "Nothing was changed on ESPN" not in body
    assert "If it isn't on ESPN, make it in Court Vision's Week desk or on ESPN." in body


# ---- daily actions ----------------------------------------------------------------


IR_MOVE = {"player_id": 2, "name": "Hurt Guard", "from_slot": "PG", "to_slot": "IR", "note": "OUT"}
ADD = {"player": {"name": "Victor Wembanyama", "team": "SAS"}, "detail": "plays tonight vs BOS", "verified": True}


def test_daily_actions_say_what_was_made_and_that_nobody_was_dropped():
    alert = daily_actions(TEAM, {"outcome": "applied", "ir_moves": [IR_MOVE], "adds": [ADD], "first_game_time_et": "19:30"})
    assert alert["title"] == "Court Vision moved Hurt Guard to IR and picked up Victor Wembanyama for Hoop Dreams"
    assert "First game today: 7:30 PM ET" in alert["body"]
    assert "  - Moved Hurt Guard to IR (OUT)" in alert["body"]
    assert "  - Picked up Victor Wembanyama (SAS) for an open roster spot" in alert["body"]
    assert "plays tonight vs BOS" in alert["body"]
    assert "Nobody was dropped" in alert["body"] and "Lineup automation decides whether he starts" in alert["body"]
    assert "Not made" not in alert["body"]
    assert alert["line"] == ("Moved Hurt Guard to IR (OUT); Picked up Victor Wembanyama (SAS) for an open roster spot")


def test_daily_actions_say_what_was_left_and_an_unconfirmed_pickup():
    alert = daily_actions(TEAM, {"outcome": "applied", "adds": [{**ADD, "verified": False}],
                                 "held": "An open spot stays open: Every add this matchup allows is used (2 of 2)"})
    assert alert["title"] == "Court Vision picked up Victor Wembanyama for Hoop Dreams"
    assert "not yet confirmed by ESPN" in alert["body"]
    assert "Not made: An open spot stays open: Every add this matchup allows is used (2 of 2)." in alert["body"]


def test_daily_actions_whose_first_move_espn_refused():
    alert = daily_actions(TEAM, {"outcome": "rejected", "reason": "PROVIDER_AUTH_EXPIRED: ESPN no longer accepts espn_s2"})
    assert alert["title"] == "Court Vision couldn't make today's daily actions for Hoop Dreams"
    assert "nothing was changed: ESPN no longer accepts espn_s2" in alert["body"]
    assert "PROVIDER_AUTH_EXPIRED" not in alert["body"]
    assert alert["line"].startswith("Your Daily actions are at Act, but ESPN didn't take the first move")


# ---- what a push shows ------------------------------------------------------------


WEMBY = {"player_id": 1, "name": "Victor Wembanyama", "role": "start", "to_slot": "C", "note": "vs LAL · 7:30 PM"}
SAT = {"player_id": 2, "name": "Bench Guy", "role": "bench", "note": "no game today"}


def test_every_alert_names_its_kind_and_team_and_opens_home():
    pickup, notice = _pickup(), {"action": "paused", "reason": "holder_gone"}
    for alert, kind in [
        (lineup_alert(TEAM, [WEMBY], [], None), "lineup_alert"),
        (lineup_alert(TEAM, [WEMBY], [], None, kind=AUTO_LINEUP), "auto_lineup"),
        (auto_lineup(TEAM, [WEMBY], [], None), "auto_lineup"),
        (daily_actions(TEAM, {"outcome": "applied", "adds": [ADD]}), "daily_actions"),
        (scheduled_pickup(TEAM, pickup), "scheduled_pickup"),
        (scheduled_pickup(TEAM, {**pickup, "lane": {"last_day": False}}), "stream_lane"),
        # The lane's bookkeeping failed, so only its id came through: still the lane's
        (scheduled_pickup(TEAM, {**pickup, "lane_id": 3}), "stream_lane"),
        (stream_lane(TEAM, notice), "stream_lane"),
        (late_scratch(TEAM, _scratch()), "late_scratch"),
    ]:
        assert (alert["kind"], alert["team_id"], alert["url"]) == (kind, 7, "/home")


def test_only_the_lineup_alerts_name_a_tag_of_their_own():
    for alert in lineup_alert(TEAM, [WEMBY], [], None), auto_lineup(TEAM, [WEMBY], [], None), late_scratch(TEAM, _scratch()):
        assert alert["tag"] == "lineup:7"
    for alert in scheduled_pickup(TEAM, _pickup()), daily_actions(TEAM, {"outcome": "applied", "adds": [ADD]}):
        assert alert["tag"] == ""


def test_the_line_lists_the_first_moves():
    moves = [WEMBY, SAT, {"player_id": 3, "name": "A", "role": "start", "to_slot": "G"},
             {"player_id": 4, "name": "B", "role": "bench"}]
    assert lineup_alert(TEAM, moves, [], "7:30 PM")["line"] == (
        "Hoop Dreams: Start Victor Wembanyama at C (vs LAL · 7:30 PM); Bench Bench Guy (no game today); "
        "Start A at G and 1 more")


def test_the_line_says_first_why_auto_lineup_could_not_apply_them():
    alert = lineup_alert(TEAM, [WEMBY], [], "7:30 PM", extra_lines=[
        "Auto-lineup could not apply these moves: ESPN sign-in expired", "Reconnect ESPN in Account to let it apply them."])
    assert alert["line"] == (
        "Auto-lineup could not apply these moves: ESPN sign-in expired. Reconnect ESPN in Account to let it "
        "apply them. Hoop Dreams: Start Victor Wembanyama at C (vs LAL · 7:30 PM)")


def test_the_line_leads_with_what_espn_has_not_confirmed():
    lead = "Not yet confirmed by ESPN. "
    assert auto_lineup(TEAM, [WEMBY], [], None, verified=False)["line"] == (
        f"{lead}Start Victor Wembanyama at C (vs LAL · 7:30 PM)")
    assert late_scratch(TEAM, _scratch(verified=False))["line"].startswith(f"{lead}Start Josh Hart")
    # The unconfirmed add is the fourth line made, past what a push lists: the lead still says it
    line = daily_actions(TEAM, {"outcome": "applied", "adds": [{**ADD, "verified": False}],
                                "ir_moves": [{"name": f"Hurt {n}", "to_slot": "IR"} for n in range(3)]})["line"]
    assert line.startswith(f"{lead}Moved Hurt 0 to IR") and line.endswith("and 1 more") and "please check" not in line


def test_the_line_of_a_swap_that_was_not_made_says_so():
    swap = "Start Josh Hart at UT (vs BOS · 7:30 PM); Bench Victor Wembanyama (OUT)"
    assert late_scratch(TEAM, _scratch(outcome="planned", level="notify"))["line"] == f"Suggested: {swap}"
    assert late_scratch(TEAM, _scratch(outcome="failed", reason="write_uncertain"))["line"] == (
        f"Tried on ESPN, not confirmed: {swap}")


def test_the_line_is_else_the_first_that_says_something():
    assert scheduled_pickup(TEAM, _pickup())["line"] == "Added Kawhi Leonard, dropped Anthony Edwards on ESPN."
    assert stream_lane(TEAM, {"action": "paused", "reason": "auth_expired"})["line"].startswith(
        "The lane paused: your ESPN connection has expired")

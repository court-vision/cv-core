"""
Which channel each alert goes by: the team's pick, else the account's, else the account's one
choice for every alert, else email.
"""

import json

import pytest

from cv_core.alert_channels import (
    AUTO_LINEUP,
    CHANNELS,
    DIME_PAUSED,
    KINDS,
    LATE_SCRATCH,
    LINEUP_ALERT,
    STREAM_LANE,
    channel_for,
    check_channels,
    emails,
    parse_channels,
    pushes,
)


@pytest.mark.unit
def test_the_kinds_are_the_seven_alerts_in_table_order():
    assert KINDS == (
        "lineup_alert", "auto_lineup", "daily_actions", "scheduled_pickup", "stream_lane", "late_scratch",
        "dime_paused",
    )
    assert CHANNELS == ("off", "email", "push", "both")


@pytest.mark.unit
def test_an_account_that_never_picked_emails():
    for kind in KINDS:
        assert channel_for(kind) == "email"
        assert channel_for(kind, account={}, team=None, delivery=None) == "email"


@pytest.mark.unit
def test_delivery_is_the_choice_for_every_alert_without_a_pick():
    assert channel_for(LATE_SCRATCH, delivery="both") == "both"
    assert channel_for(LATE_SCRATCH, account={AUTO_LINEUP: "off"}, delivery="push") == "push"


@pytest.mark.unit
def test_a_delivery_off_or_unknown_is_read_as_email():
    # delivery has no Off (its column refuses one); anything else stored there emails
    assert channel_for(LATE_SCRATCH, delivery="off") == "email"
    assert channel_for(LATE_SCRATCH, delivery="carrier pigeon") == "email"


@pytest.mark.unit
def test_the_account_pick_wins_over_delivery():
    assert channel_for(LATE_SCRATCH, account={LATE_SCRATCH: "push"}, delivery="email") == "push"
    assert channel_for(LATE_SCRATCH, account={LATE_SCRATCH: "off"}, delivery="both") == "off"


@pytest.mark.unit
def test_the_team_pick_wins_over_the_account_both_ways():
    account = {LATE_SCRATCH: "push", AUTO_LINEUP: "off"}
    team = {LATE_SCRATCH: "off", AUTO_LINEUP: "both"}
    assert channel_for(LATE_SCRATCH, team=team, account=account, delivery="email") == "off"
    assert channel_for(AUTO_LINEUP, team=team, account=account, delivery="email") == "both"


@pytest.mark.unit
def test_a_kind_the_team_leaves_out_follows_the_account():
    team = {LATE_SCRATCH: "off"}
    assert channel_for(STREAM_LANE, team=team, account={STREAM_LANE: "push"}, delivery="email") == "push"
    assert channel_for(DIME_PAUSED, team=team, account={}, delivery="both") == "both"


@pytest.mark.unit
def test_stored_json_text_reads_like_a_dict():
    assert channel_for(LINEUP_ALERT, team=json.dumps({LINEUP_ALERT: "push"})) == "push"
    assert parse_channels(b'{"late_scratch": "both"}') == {LATE_SCRATCH: "both"}


@pytest.mark.unit
def test_unreadable_or_unknown_picks_are_left_out():
    assert parse_channels(None) == {}
    assert parse_channels("not json") == {}
    assert parse_channels("[1, 2]") == {}
    assert parse_channels(["late_scratch"]) == {}
    assert parse_channels({"late_scratch": "pager", "news": "push", LINEUP_ALERT: "off"}) == {LINEUP_ALERT: "off"}
    # A pick this version can't read falls through to the next level instead of breaking the send
    assert channel_for(LATE_SCRATCH, team={LATE_SCRATCH: "pager"}, account={LATE_SCRATCH: "push"}) == "push"


@pytest.mark.unit
def test_an_unknown_kind_follows_delivery():
    assert channel_for("news", account={"news": "off"}, delivery="push") == "push"


@pytest.mark.unit
def test_check_channels_keeps_table_order_and_refuses_typos():
    picks = {DIME_PAUSED: "off", LINEUP_ALERT: "push"}
    assert list(check_channels(picks)) == [LINEUP_ALERT, DIME_PAUSED]
    assert check_channels({}) == {}
    with pytest.raises(ValueError, match="unknown alert kind 'late_scratches'"):
        check_channels({"late_scratches": "push"})
    with pytest.raises(ValueError, match="unknown channel 'sms' for late_scratch"):
        check_channels({LATE_SCRATCH: "sms"})


@pytest.mark.unit
@pytest.mark.parametrize("picks", [["late_scratch"], "late_scratch=push", None, {LATE_SCRATCH: ["push"]}, {1: "push"}])
def test_check_channels_refuses_anything_but_kinds_to_channels_with_a_value_error(picks):
    with pytest.raises(ValueError):
        check_channels(picks)


@pytest.mark.unit
@pytest.mark.parametrize(("channel", "email", "push"), [
    ("off", False, False), ("email", True, False), ("push", False, True), ("both", True, True),
])
def test_what_each_channel_sends(channel, email, push):
    assert emails(channel) is email
    assert pushes(channel) is push

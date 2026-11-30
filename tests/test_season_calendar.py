"""
The fantasy-week calendar, as both services read it.

Before v0.4 each service shipped its own copy of the generated files and its
own `schedule_service.py` over them, and the two modules had drifted (the
backend's had gained the streaming week and a cached date parser). These tests
check the packaged files' shape for every season, and pin the 2026-27 facts the
services depend on.
"""

from datetime import date, timedelta

import pytest

from cv_core import season_calendar as sc
from cv_core.espn_vocab import PRO_TEAM_MAP, normalize_nba_abbrev

SEASONS = sc.available_seasons()
NBA_TRICODES = {normalize_nba_abbrev(code) for code in PRO_TEAM_MAP.values() if code != "FA"}
S = "2026-27"


def test_both_seasons_ship():
    assert SEASONS == ["2025-26", "2026-27"]


@pytest.mark.parametrize("season", SEASONS)
def test_weeks_run_back_to_back_from_opening_night(season):
    weeks = list(sc.iter_weeks(season))
    assert [w["matchup_number"] for w in weeks] == list(range(1, len(weeks) + 1))
    assert weeks[0]["start_date"] == sc.season_bounds(season).opening_night
    for prev, nxt in zip(weeks, weeks[1:]):
        assert nxt["start_date"] == prev["end_date"] + timedelta(days=1)
    for w in weeks:
        assert w["game_span"] == (w["end_date"] - w["start_date"]).days + 1


@pytest.mark.parametrize("season", SEASONS)
def test_one_merged_all_star_week(season):
    long_weeks = [w for w in sc.iter_weeks(season) if w["game_span"] > 7]
    assert len(long_weeks) == 1 and long_weeks[0]["game_span"] == 14


@pytest.mark.parametrize("season", SEASONS)
def test_every_game_is_two_nba_teams_inside_its_week(season):
    for w in sc.iter_weeks(season):
        assert set(w["games"]) <= NBA_TRICODES, w["matchup_number"]
        for days in w["games"].values():
            assert all(0 <= int(d) < w["game_span"] for d in days)
    # The per-day file holds only NBA teams once the build script made it: the
    # hand-built 2025-26 file (no .meta.json) lists international preseason
    # opponents and All-Star weekend teams (MEL, AUS).
    generated = (sc.CALENDAR_DIR / sc.calendar_path("schedule", season).name.replace(".json", ".meta.json")).exists()
    for day, games in sc.games_by_date(season).items():
        sc.parse_date(day)
        for g in games:
            if generated:
                assert {g["homeTeam"], g["awayTeam"]} <= NBA_TRICODES, day


def test_2026_27_bounds():
    b = sc.season_bounds(S)
    assert (b.opening_night, b.regular_season_end, b.preseason_start) == (
        date(2026, 10, 20), date(2027, 4, 11), date(2026, 10, 3),
    )
    assert (b.week_count, b.espn_year) == (24, 2027)
    assert sc.max_week(S) == 24
    week_18 = sc.week_by_number(18, S)
    assert (week_18["start_date"], week_18["end_date"], week_18["game_span"]) == (
        date(2027, 2, 15), date(2027, 2, 28), 14,
    )
    assert sc.week_by_number(25, S) is None


@pytest.mark.parametrize("day, phase", [
    (date(2026, 9, 1), "offseason"),
    (date(2026, 10, 3), "preseason"),
    (date(2026, 10, 19), "preseason"),
    (date(2026, 10, 20), "regular"),
    (date(2027, 4, 11), "regular"),
    (date(2027, 4, 12), "offseason"),
])
def test_season_phase(day, phase):
    assert sc.season_phase(day, S) == phase


def test_season_day_is_espns_scoring_period():
    assert sc.season_day(date(2026, 10, 20), S) == 1
    assert sc.season_day(date(2026, 11, 30), S) == 42
    assert sc.season_day(date(2026, 10, 19), S) is None
    assert sc.season_day(date(2027, 4, 12), S) is None
    assert sc.date_for_espn_scoring_period(1, S) == date(2026, 10, 20)
    assert sc.date_for_espn_scoring_period(42, S) == date(2026, 11, 30)


def test_week_containing():
    week = sc.week_containing(date(2026, 11, 30), S)
    assert (week["matchup_number"], week["current_day_index"]) == (7, 0)
    assert sc.week_containing(date(2026, 12, 6), S)["current_day_index"] == 6
    assert sc.week_containing(date(2026, 10, 19), S) is None


def test_streaming_week():
    before = sc.streaming_week(date(2026, 10, 10), S)
    assert (before["matchup_number"], before["current_day_index"], before["upcoming"]) == (1, 0, True)
    during = sc.streaming_week(date(2026, 11, 30), S)
    assert (during["matchup_number"], during["upcoming"]) == (7, False)
    assert sc.streaming_week(date(2027, 5, 1), S) is None


def test_scoring_periods():
    assert sc.espn_scoring_periods({"21": [22, 23]}, 21) == [22, 23]
    assert sc.espn_scoring_periods({}, 7) == [7]
    assert sc.espn_scoring_periods(None, 7) == [7]
    w22, w23 = sc.week_by_number(22, S), sc.week_by_number(23, S)
    assert sc.dates_for_scoring_periods([22, 23], S) == (w22["start_date"], w23["end_date"])
    assert sc.dates_for_scoring_periods([99], S) is None


def test_team_game_days_and_back_to_backs():
    week = sc.week_containing(date(2026, 11, 30), S)
    team, days = next(iter(week["games"].items()))
    assert sc.remaining_game_days(team, date(2026, 11, 30), S) == sorted(int(d) for d in days)
    assert sc.remaining_game_days(team, date(2026, 10, 1), S) == []
    assert sc.back_to_back_pairs([0, 1, 3, 5, 6]) == [(0, 1), (5, 6)]
    assert sc.back_to_back_pairs([1]) == []


def test_games_on_date():
    games = sc.games_on_date(date(2026, 10, 20), S)
    assert games and all({"homeTeam", "awayTeam"} <= set(g) for g in games)
    assert sc.games_on_date(date(2026, 8, 1), S) == []


def test_missing_season_names_the_file():
    with pytest.raises(FileNotFoundError, match="schedule30-31.json"):
        sc.load_calendar("schedule", "2030-31")


def test_parse_date_hands_out_one_object():
    assert sc.parse_date("11/30/2026") is sc.parse_date("11/30/2026") == date(2026, 11, 30)

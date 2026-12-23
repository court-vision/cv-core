"""The calendar for the season the service is in: file selection, bounds and phase, ESPN period to date, the fantasy day."""

from datetime import date, timedelta

import pytest
from freezegun import freeze_time

from cv_core import schedule_service as ss
from cv_core import season as season_mod
from cv_core.nba_calendar import fantasy_day, nba_date_et


@pytest.fixture
def season():
    def _use(key: str):
        season_mod.set_season_source(lambda: key)
        ss.reset_cache()
    yield _use
    season_mod.set_season_source(season_mod.season_key)
    ss.reset_cache()


@pytest.mark.unit
def test_the_season_is_the_service_s_own_and_today_s_until_it_plugs_one_in(season):
    assert season_mod.current_season() == season_mod.season_key()
    season("2025-26")
    assert season_mod.current_season() == "2025-26"
    assert ss.get_season_bounds().espn_year == 2026
    assert ss.get_season_bounds("2026-27").espn_year == 2027


@pytest.mark.unit
def test_2025_26_calendar_and_espn_day_alignment(season):
    season("2025-26")
    assert ss.calendar_path("schedule").name == "schedule25-26.json"
    assert ss.calendar_path("matchupsPerDay").name == "matchupsPerDay25-26.json"
    b = ss.get_season_bounds()
    assert (b.opening_night, b.regular_season_end, b.week_count, b.espn_year) == (date(2025, 10, 21), date(2026, 4, 12), 24, 2026)
    assert ss.get_max_week() == 24
    assert b.preseason_start == date(2025, 10, 2)
    # ESPN's 2025-26 playoff round [22, 23] started at day id 154 == our merged week 22's first day
    assert ss.date_for_espn_scoring_period(154) == ss.get_matchup_by_number(22)["start_date"] == date(2026, 3, 23)
    assert ss.get_matchup_by_number(17)["game_span"] == 14
    assert ss.get_season_phase(date(2026, 1, 10)) == "regular"
    assert ss.get_season_phase(date(2025, 10, 5)) == "preseason"
    assert ss.get_season_phase(date(2026, 8, 25)) == "offseason"
    assert ss.season_day(date(2025, 10, 21)) == 1 and ss.season_day(date(2026, 8, 25)) is None
    assert ss.get_upcoming_games_on_date(date(2025, 10, 2)) != []
    assert ss.get_upcoming_games_on_date(date(2026, 8, 25)) == []


@pytest.mark.unit
def test_current_matchup_and_week_helpers(season):
    season("2025-26")
    wk = ss.get_current_matchup(date(2025, 10, 21))
    assert (wk["matchup_number"], wk["current_day_index"]) == (1, 0)
    assert ss.get_current_matchup(date(2026, 8, 25)) is None
    assert ss.get_matchup_dates(2) == (ss.get_matchup_by_number(2)["start_date"], ss.get_matchup_by_number(2)["end_date"])
    assert ss.get_matchup_dates(99) is None
    assert [w["matchup_number"] for w in ss.iter_weeks()] == list(range(1, 25))


@pytest.mark.unit
def test_espn_matchup_dates_aligned_missing_key_and_misaligned(season):
    season("2025-26")
    m = {"1": [1], "2": [2], "20": [20, 21], "21": [22, 23]}
    assert ss.espn_scoring_periods(m, 21) == [22, 23]
    assert ss.espn_scoring_periods(m, 99) == [99] and ss.espn_scoring_periods(None, 4) == [4]
    # regression: day id 8 must not be appended to the weekly ids (used to stretch week 2 to week 8's end)
    wk2 = ss.get_matchup_by_number(2)
    assert ss.get_espn_matchup_dates(m, 2, latest_scoring_period=8) == (wk2["start_date"], wk2["end_date"])
    assert (wk2["end_date"] - wk2["start_date"]).days == 6
    # two-week playoff round spans both weeks
    assert ss.get_espn_matchup_dates(m, 21, latest_scoring_period=160) == (
        ss.get_matchup_by_number(22)["start_date"], ss.get_matchup_by_number(23)["end_date"])
    # missing key with a day id: the calendar week containing that day
    day30 = ss.date_for_espn_scoring_period(30)
    wk = ss.get_current_matchup(day30)
    assert ss.get_espn_matchup_dates({}, 99, latest_scoring_period=30) == (wk["start_date"], wk["end_date"])
    # misaligned ids (ESPN says period 3 but the day is in our week 5): self-corrects
    day = ss.get_matchup_by_number(5)["start_date"] + timedelta(days=2)
    sp = (day - ss.get_season_bounds().opening_night).days + 1
    assert ss.get_espn_matchup_dates({"3": [3]}, 3, latest_scoring_period=sp) == (
        ss.get_matchup_by_number(5)["start_date"], ss.get_matchup_by_number(5)["end_date"])
    # offseason: a day id beyond the calendar keeps the id-based range
    assert ss.get_espn_matchup_dates(m, 21, latest_scoring_period=175) == (
        ss.get_matchup_by_number(22)["start_date"], ss.get_matchup_by_number(23)["end_date"])
    assert ss.get_espn_matchup_dates({}, 99, latest_scoring_period=None) is None


@pytest.mark.unit
def test_missing_calendar_is_a_clear_error(season):
    season("2099-00")
    with pytest.raises(FileNotFoundError):
        ss.assert_calendar_available()
    with pytest.raises(FileNotFoundError):
        ss.get_current_matchup(date(2099, 11, 1))


@pytest.mark.unit
def test_2026_27_calendar(season):
    season("2026-27")
    ss.assert_calendar_available()
    b = ss.get_season_bounds()
    assert (b.opening_night, b.regular_season_end, b.week_count, b.espn_year) == (date(2026, 10, 20), date(2027, 4, 11), 24, 2027)
    assert b.preseason_start == date(2026, 10, 3)
    assert ss.get_current_matchup(date(2026, 10, 20))["current_day_index"] == 0
    wk18 = ss.get_current_matchup(date(2027, 2, 22))
    assert (wk18["matchup_number"], wk18["game_span"], wk18["current_day_index"]) == (18, 14, 7)
    assert ss.get_current_matchup(date(2027, 4, 11))["matchup_number"] == 24
    assert (ss.get_matchup_by_number(23)["end_date"] - b.opening_night).days + 1 == 167
    assert ss.get_season_phase(date(2026, 8, 25)) == "offseason"
    assert ss.get_season_phase(date(2026, 10, 3)) == "preseason"
    assert ss.get_season_phase(date(2026, 10, 20)) == "regular"
    assert ss.get_season_phase(date(2027, 4, 12)) == "offseason"


@pytest.mark.unit
def test_streaming_matchup_is_week_one_before_opening_night(season):
    season("2026-27")
    wk1 = ss.get_matchup_by_number(1)
    for day in (date(2026, 9, 9), date(2026, 10, 3)):          # offseason and preseason alike
        m = ss.get_streaming_matchup(day)
        assert (m["matchup_number"], m["current_day_index"], m["upcoming"]) == (1, 0, True)
        assert (m["start_date"], m["end_date"], m["game_span"]) == (wk1["start_date"], wk1["end_date"], wk1["game_span"])
        assert ss.get_current_matchup(day) is None             # the public schedule keeps its None
    opening = ss.get_streaming_matchup(date(2026, 10, 20))
    assert (opening["matchup_number"], opening["current_day_index"], opening["upcoming"]) == (1, 0, False)
    mid = ss.get_streaming_matchup(date(2026, 10, 22))
    assert (mid["matchup_number"], mid["current_day_index"], mid["upcoming"]) == (1, 2, False)
    assert ss.get_streaming_matchup(date(2027, 4, 12)) is None  # after the last week: nothing to pick for


@pytest.mark.unit
class TestTheFantasyDay:
    """ESPN's fantasy day turns at 3 AM ET (since 2026-10-22; data-platform's own copy turned at 2 AM)."""

    def test_is_the_calendar_s_rule(self):
        assert ss.fantasy_day is fantasy_day

    def test_two_thirty_am_is_still_yesterday(self):
        with freeze_time("2026-10-22T06:30:00Z"):   # 2:30 AM EDT: the old 2 AM rule had turned
            assert ss.get_nba_today() == date(2026, 10, 21)
        with freeze_time("2026-10-22T07:00:00Z"):   # 3:00 AM EDT
            assert ss.get_nba_today() == date(2026, 10, 22)

    def test_it_is_not_the_game_date(self):
        with freeze_time("2026-03-05T09:00:00Z"):   # 4:00 AM EST
            assert ss.get_nba_today() == date(2026, 3, 5)   # past 3 AM: today
            assert nba_date_et() == date(2026, 3, 4)        # before 6 AM: last night

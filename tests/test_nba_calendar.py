"""
The NBA game date (`core/nba_calendar.py`) and the writer/reader split it closes.

`docs/PRODUCTION_READINESS.md` item 4: `nba.live_player_stats.game_date` was
written on a **Central** 6 AM cutoff and read on an **Eastern** one. These tests
pin the hour where those two rules disagree, so the split cannot come back by
someone reintroducing a local cutoff.
"""

from datetime import date, datetime, timedelta

import pytest
import pytz

from freezegun import freeze_time

from cv_core.nba_calendar import (
    EASTERN,
    FANTASY_DAY_ROLLOVER_ET,
    fantasy_day,
    fantasy_day_start,
    nba_date_et,
)

CENTRAL = pytz.timezone("US/Central")


def et(hour, minute=0, day=5) -> datetime:
    return EASTERN.localize(datetime(2026, 3, day, hour, minute))


def _central_rule(now_cst: datetime) -> date:
    """The rule every pipeline used to carry its own copy of."""
    if now_cst.hour < 6:
        return (now_cst - timedelta(days=1)).date()
    return now_cst.date()


@pytest.mark.unit
class TestTheRule:
    @pytest.mark.parametrize("hour,expected", [
        (0, date(2026, 3, 4)),
        (3, date(2026, 3, 4)),
        (5, date(2026, 3, 4)),
        (6, date(2026, 3, 5)),
        (12, date(2026, 3, 5)),
        (23, date(2026, 3, 5)),
    ])
    def test_six_am_eastern_rolls_the_day(self, hour, expected):
        assert nba_date_et(et(hour)) == expected

    def test_5_59_is_still_last_night(self):
        assert nba_date_et(et(5, 59)) == date(2026, 3, 4)

    def test_accepts_any_timezone(self):
        """A caller holding UTC or Central must get the same answer."""
        moment = et(6, 30)
        assert nba_date_et(moment.astimezone(pytz.utc)) == date(2026, 3, 5)
        assert nba_date_et(moment.astimezone(CENTRAL)) == date(2026, 3, 5)

    def test_naive_is_read_as_eastern(self):
        assert nba_date_et(datetime(2026, 3, 5, 5, 59)) == date(2026, 3, 4)


@pytest.mark.unit
class TestTheSplitThisCloses:
    def test_the_two_rules_disagree_for_exactly_one_hour(self):
        """06:00–06:59 ET is the window where writer and reader diverged."""
        disagreements = [
            minute
            for minute in range(24 * 60)
            if nba_date_et(et(minute // 60, minute % 60))
            != _central_rule(et(minute // 60, minute % 60).astimezone(CENTRAL))
        ]
        assert disagreements, "the split should be reproducible, not folklore"
        assert min(disagreements) == 6 * 60 and max(disagreements) == 6 * 60 + 59

    def test_in_that_hour_the_writer_stamped_a_date_no_reader_asks_for(self):
        moment = et(6, 30)
        assert _central_rule(moment.astimezone(CENTRAL)) == date(2026, 3, 4)
        assert nba_date_et(moment) == date(2026, 3, 5)


@pytest.mark.unit
class TestTheFantasyDay:
    """ESPN's fantasy day turns at 3 AM ET: the backend's rule since 2026-10-22,
    and the one data-platform's 2 AM copy drifted from."""

    def test_the_rollover_is_three_am(self):
        assert FANTASY_DAY_ROLLOVER_ET.hour == 3 and FANTASY_DAY_ROLLOVER_ET.minute == 0

    @pytest.mark.parametrize("hour,minute,expected", [
        (0, 0, date(2026, 3, 4)),
        (2, 0, date(2026, 3, 4)),    # the old data-platform rule had already turned here
        (2, 59, date(2026, 3, 4)),
        (3, 0, date(2026, 3, 5)),
        (12, 0, date(2026, 3, 5)),
        (23, 59, date(2026, 3, 5)),
    ])
    def test_three_am_eastern_rolls_the_day(self, hour, minute, expected):
        assert fantasy_day(et(hour, minute)) == expected

    def test_in_daylight_time_too(self):
        edt = EASTERN.localize(datetime(2026, 10, 22, 2, 30))
        assert fantasy_day(edt) == date(2026, 10, 21)
        assert fantasy_day(edt + timedelta(minutes=30)) == date(2026, 10, 22)

    def test_accepts_any_timezone(self):
        moment = et(3, 30)
        assert fantasy_day(moment.astimezone(pytz.utc)) == date(2026, 3, 5)
        assert fantasy_day(moment.astimezone(CENTRAL)) == date(2026, 3, 5)

    def test_naive_is_read_as_eastern(self):
        assert fantasy_day(datetime(2026, 3, 5, 2, 59)) == date(2026, 3, 4)
        assert fantasy_day(datetime(2026, 3, 5, 3, 0)) == date(2026, 3, 5)

    def test_defaults_to_the_clock(self):
        with freeze_time("2026-03-05T07:59:00Z"):   # 2:59 AM EST
            assert fantasy_day() == date(2026, 3, 4)
        with freeze_time("2026-03-05T08:00:00Z"):   # 3:00 AM EST
            assert fantasy_day() == date(2026, 3, 5)

    def test_it_disagrees_with_the_game_date_from_three_to_six(self):
        """Two clocks on purpose: the game date still says last night until 6 AM ET."""
        disagreements = [
            minute
            for minute in range(24 * 60)
            if fantasy_day(et(minute // 60, minute % 60)) != nba_date_et(et(minute // 60, minute % 60))
        ]
        assert min(disagreements) == 3 * 60 and max(disagreements) == 6 * 60 - 1
        assert len(disagreements) == 3 * 60


@pytest.mark.unit
class TestTheFantasyDayStart:
    def test_is_three_am_eastern_in_utc(self):
        start = fantasy_day_start(date(2026, 3, 5))
        assert start == datetime(2026, 3, 5, 8, 0, tzinfo=pytz.utc)
        assert start.utcoffset() == timedelta(0)

    def test_follows_daylight_time(self):
        assert fantasy_day_start(date(2026, 10, 22)) == datetime(2026, 10, 22, 7, 0, tzinfo=pytz.utc)

    @pytest.mark.parametrize("day,utc_hour", [
        (date(2026, 3, 8), 7),    # spring forward at 2 AM: 3 AM is already EDT
        (date(2026, 11, 1), 8),   # fall back at 2 AM: 3 AM is already EST
    ])
    def test_is_one_instant_on_dst_change_days(self, day, utc_hour):
        assert fantasy_day_start(day) == datetime(day.year, day.month, day.day, utc_hour, 0, tzinfo=pytz.utc)

    def test_the_start_is_the_first_instant_of_its_day(self):
        for day in (date(2026, 3, 5), date(2026, 3, 8), date(2026, 11, 1), date(2026, 10, 22)):
            start = fantasy_day_start(day)
            assert fantasy_day(start) == day
            assert fantasy_day(start - timedelta(microseconds=1)) == day - timedelta(days=1)

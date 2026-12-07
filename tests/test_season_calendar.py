"""
The fantasy-week calendar, as both services read it.

Before v0.4 each service shipped its own copy of the generated files and its
own `schedule_service.py` over them, and the two modules had drifted (the
backend's had gained the streaming week and a cached date parser). These tests
check the packaged files' shape for every season, and pin the 2026-27 facts the
services depend on. Both seasons are built by backend's build_season_calendar.py
(2025-26 was regenerated from its raw feed in v0.4.0).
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
    for day, games in sc.games_by_date(season).items():
        sc.parse_date(day)
        for g in games:
            assert {g["homeTeam"], g["awayTeam"]} <= NBA_TRICODES, day


@pytest.mark.parametrize("season", SEASONS)
def test_both_files_come_from_the_build_script(season):
    assert (sc.CALENDAR_DIR / f"schedule{season[2:4]}-{season[5:7]}.meta.json").exists()


# Games per team in the weekly file. A season is built before the NBA posts the
# two Cup-window games each team plays (Dec 4-11 in 2026-27), so it reads 80
# until it is regenerated after they are posted. A build made between the
# quarterfinals and the semifinal pairings leaves the eight quarterfinalists at
# 81 (v0.4.1, Dec 4): list them in CUP_KNOCKOUT_PENDING until the next build.
# 2026-27 was rebuilt in v0.5.1 (Dec 7) with the semifinals and the
# quarterfinal losers' games named, so every team reads 82.
TEAM_GAMES = {"2025-26": 82, "2026-27": 82}
CUP_KNOCKOUT_PENDING = {
    "2025-26": set(),
    "2026-27": set(),
}


@pytest.mark.parametrize("season", SEASONS)
def test_every_team_plays_the_same_games_and_each_is_in_the_per_day_file(season):
    """
    The weekly file must agree with the per-day file. The hand-built 2025-26
    weekly file didn't (teams at 81 to 83 games, rescheduled December and
    January games on their old dates) until it was regenerated in v0.4.0.
    The per-day file may also list the Cup final, which no fantasy week counts.
    """
    playing = {}
    for day, games in sc.games_by_date(season).items():
        for g in games:
            for team in (g["homeTeam"], g["awayTeam"]):
                playing.setdefault(team, set()).add(sc.parse_date(day))
    weekly = {}
    for w in sc.iter_weeks(season):
        for team, days in w["games"].items():
            weekly.setdefault(team, set()).update(w["start_date"] + timedelta(days=int(d)) for d in days)
    pending = CUP_KNOCKOUT_PENDING[season]
    assert {t: len(days) for t, days in weekly.items()} == {
        t: TEAM_GAMES[season] - (t in pending) for t in weekly
    }
    assert len(weekly) == 30
    for team, days in weekly.items():
        assert days <= playing[team], (team, sorted(days - playing[team]))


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


def test_2026_27_cup_window_days():
    """
    The NBA moved IND@ATL and TOR@SAS from Dec 3 to Dec 2 after the August feed,
    and posted the Cup-window games (Dec 4-10) in late November. v0.4.1 carries
    both; v0.5.1 adds the Dec 8 semifinals and the quarterfinal losers' Dec 10
    games. nba.games is the truth these are checked against.
    """
    def pairs(day):
        return {(g["awayTeam"], g["homeTeam"]) for g in sc.games_by_date(S).get(day, [])}

    assert {("IND", "ATL"), ("TOR", "SAS")} <= pairs("12/02/2026")
    assert pairs("12/03/2026") == {("WAS", "MIA"), ("CLE", "CHI"), ("UTA", "POR")}
    assert pairs("12/04/2026") == {("PHI", "ATL"), ("SAS", "DAL")}
    assert pairs("12/05/2026") == {("BOS", "DET"), ("MEM", "POR")}
    assert len(pairs("12/06/2026")) == 7 and len(pairs("12/07/2026")) == 4
    assert pairs("12/08/2026") == {("BOS", "ATL"), ("SAS", "MEM")}
    assert pairs("12/09/2026") == set()
    assert {("DET", "PHI"), ("POR", "DAL")} <= pairs("12/10/2026")
    assert len(pairs("12/10/2026")) == 13

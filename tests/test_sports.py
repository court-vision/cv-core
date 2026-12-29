"""The sports: what each one declares, football's week as one lineup day, and what a league pays."""

from datetime import date, datetime
from types import SimpleNamespace

import pytest

from cv_core import espn_vocab
from cv_core.league_scoring import resolve_league_scoring
from cv_core.nba_calendar import EASTERN
from cv_core.sports import NBA, NFL, SPORTS, by_espn_game, get_sport, sport_of
from cv_core.sports.nfl import defense_id
from cv_core.sports.scoring import read_points
from cv_core.sports.table import table

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("sport", SPORTS.values(), ids=SPORTS)
class TestEverySport:
    def test_its_slots_are_told_apart(self, sport):
        ids = [s.id for s in sport.slots]
        names = [s.name for s in sport.slots if s.name]
        assert len(ids) == len(set(ids)) and len(names) == len(set(names))
        assert [s.kind for s in sport.slots].count("bench") == [s.kind for s in sport.slots].count("ir") == 1
        assert sport.slot_ids[sport.flex_slot] in sport.active_slot_ids
        assert sport.bench_slot_id not in sport.active_slot_ids

    def test_espns_stats_pay_for_stats_it_has(self, sport):
        assert {stat for parts in sport.espn_stats.values() for stat, _ in parts} <= set(sport.stats)
        assert set(sport.default_weights) <= set(sport.stats)
        for position, weights in sport.default_position_weights.items():
            assert position in sport.positions.values() and set(weights) <= set(sport.stats)

    def test_a_scoring_period_and_its_lineup_day_name_each_other(self, sport):
        calendar = sport.calendar("2026-27" if sport is NBA else "2026")
        first = calendar.bounds().opening_night
        assert calendar.scoring_period(first) == 1
        for period in (1, 2, 17):
            assert calendar.scoring_period(calendar.day_of_scoring_period(period)) == period


def test_basketball_is_what_espn_vocab_says():
    assert NBA.active_slot_ids == espn_vocab.ACTIVE_SLOT_IDS
    assert (NBA.bench_slot_id, NBA.ir_slot_id) == (espn_vocab.BENCH_SLOT_ID, espn_vocab.IR_SLOT_ID)
    assert NBA.pro_teams[21] == "PHX"


def test_a_basketball_date_of_another_season_reads_its_own(monkeypatch):
    from cv_core import season
    monkeypatch.setattr(season, "_season_source", lambda: "pinned")
    today = date.today()
    assert NBA.season_on(today) == "pinned"
    assert NBA.season_on(date(2020, 12, 1)) == "2020-21"


def test_a_league_from_before_there_was_a_second_sport_is_basketballs():
    assert sport_of(None) is sport_of(SimpleNamespace()) is sport_of(SimpleNamespace(sport=None)) is NBA
    assert sport_of(SimpleNamespace(sport="nfl")) is NFL
    assert by_espn_game("ffl") is NFL and by_espn_game("flb") is None
    with pytest.raises(KeyError):
        get_sport("curling")


class TestFootballsWeek:
    @pytest.mark.parametrize("day", [date(2026, 12, 29), date(2026, 12, 31), date(2027, 1, 4)])
    def test_every_day_of_it_is_the_tuesday_it_opens_on(self, day):
        assert NFL.lineup_day(day) == date(2026, 12, 29)
        assert NBA.lineup_day(day) == day

    def test_it_turns_at_three_in_the_morning_as_espns_day_does(self):
        assert NFL.today(EASTERN.localize(datetime(2027, 1, 5, 2, 59))) == date(2026, 12, 29)
        assert NFL.today(EASTERN.localize(datetime(2027, 1, 5, 3, 0))) == date(2027, 1, 5)

    def test_a_week_is_one_lineup_with_all_its_games_in_it(self):
        calendar = NFL.calendar("2026")
        week = calendar.week_containing(NFL.lineup_day(date(2027, 1, 3)))
        assert week["matchup_number"] == 17 and week["start_date"] == week["end_date"] and week["game_span"] == 1
        games = calendar.games_on_date(week["start_date"])
        assert len(games) == 16 and set(week["games"]) == {g[k] for g in games for k in ("homeTeam", "awayTeam")}
        # the games keep their own times, over several days
        assert len({g["kickoff"][:10] for g in games}) > 1
        # a team with the week off isn't in it
        assert "KC" not in calendar.week_by_number(5)["games"]

    def test_a_playoff_round_over_two_weeks_is_both_their_days(self):
        assert NFL.calendar("2026").dates_for_scoring_periods([16, 17]) == (date(2026, 12, 22), date(2026, 12, 29))

    def test_january_is_the_season_that_began_in_september(self):
        assert NFL.season_on(date(2027, 1, 20)) == "2026" == NFL.season_of_year(2026)
        assert NFL.calendar("2026").espn_year == 2026


class TestWhatALeaguePays:
    def test_a_defense_is_paid_its_own(self):
        read = read_points(NFL, [
            {"statId": 25, "points": 6.0},
            {"statId": 99, "points": 0.0, "pointsOverrides": {"16": 1.0}},
        ])
        assert read.weights == {"rush_td": 6.0, "def_sack": 0.0}
        assert read.position_weights == {"D/ST": {"def_sack": 1.0}}

    def test_every_way_of_paying_for_a_stat_adds_up(self):
        # half a point a catch and one more for every five, and a tight end's catch worth a point and a half
        read = read_points(NFL, [
            {"statId": 53, "points": 0.5, "pointsOverrides": {"4": 1.5}},
            {"statId": 54, "points": 1.0},
        ])
        assert read.weights == {"rec": 0.7}
        assert read.position_weights == {"TE": {"rec": 1.7}}

    def test_a_defenses_touchdowns_are_worth_six_however_scored(self):
        items = [{"statId": i, "points": 6.0, "pointsOverrides": {"16": 6.0}} for i in (93, 101, 102, 103, 104)]
        read = read_points(NFL, items)
        assert read.position_weights["D/ST"]["def_td"] == 6.0 and read.weights["ret_td"] == 6.0

    def test_what_nothing_prices_is_named_only_when_it_pays(self):
        read = read_points(NFL, [{"statId": 161, "points": 10.0}, {"statId": 162, "points": 0.0}])
        assert read.unsupported == [161] and not read.weights

    def test_basketball_pays_everybody_alike(self):
        read = read_points(NBA, [{"statId": 0, "points": 1.0, "pointsOverrides": {"5": 2.0}}, {"statId": 19, "points": 3.0}])
        assert (read.weights, read.position_weights, read.ignored) == ({"pts": 1.0}, {}, ["pts"])

    def test_a_football_league_not_read_yet_is_on_espns_defaults(self):
        league = SimpleNamespace(sport="nfl", point_weights={}, scoring_type="points")
        scoring = resolve_league_scoring(league)
        assert scoring.format == "points" and scoring.point_weights["pass_td"] == 4.0
        assert scoring.position_weights["D/ST"]["def_sack"] == 1.0
        league.point_weights = {"pass_td": 6.0}
        assert resolve_league_scoring(league).position_weights == {}


def test_a_line_is_read_off_espns_stats():
    # as ESPN sends a week of a runner's, with what it also counts of the same thing, and a defense's
    assert NFL.espn_line({"23": 16.0, "24": 72.0, "27": 14.0, "25": 1.0, "53": 0.0}) == {
        "rush_att": 16.0, "rush_yds": 72.0, "rush_td": 1.0}
    assert NFL.espn_line({"103": 1.0, "104": 1.0, "99": 3.0})["def_td"] == 2.0


def test_espns_addresses_differ_by_the_game():
    assert NBA.espn_league_url(2027, 555).endswith("/games/fba/seasons/2027/segments/0/leagues/555")
    assert NFL.espn_season_url(2026).endswith("/games/ffl/seasons/2026")


def test_a_defenses_id_is_espns():
    assert defense_id(12) == -16012


def test_the_table_is_plain_data():
    football = table()["nfl"]
    assert football["lineup_period"] == "week"
    assert {"id": 16, "name": "D/ST", "kind": "start"} in football["slots"]
    assert {"key": "rush_yds", "label": "RUSH YDS", "higher_is_better": True, "is_rate": False} in football["stats"]

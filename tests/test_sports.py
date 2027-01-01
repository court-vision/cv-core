"""The sports: what each one declares, football's week as one lineup day, and what a league pays."""

from collections import Counter
from datetime import date, datetime
from types import SimpleNamespace

import pytest

from cv_core import espn_vocab
from cv_core.league_scoring import resolve_league_scoring
from cv_core.nba_calendar import EASTERN
from cv_core.scoring_vocab import rate_of
from cv_core.season_calendar import parse_date
from cv_core.sports import MLB, NBA, NFL, SPORTS, by_espn_game, get_sport, sport_of
from cv_core.sports.base import BENCH, IR
from cv_core.sports.nfl import defense_id
from cv_core.sports.scoring import category_totals, rate_parts, read_points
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

    def test_a_starting_slot_says_whose_it_is_where_there_is_more_than_one_kind(self, sport):
        whose = {s.player for s in sport.slots if s.kind == "start"}
        assert whose == (set(sport.player_kinds) or {None})
        assert len(sport.player_kinds) != 1
        assert all(s.player is None for s in sport.slots if s.kind != "start")

    def test_espns_stats_pay_for_stats_it_has(self, sport):
        assert {stat for parts in sport.espn_stats.values() for stat, _ in parts} <= set(sport.stats)
        assert set(sport.default_weights) <= set(sport.stats)
        for position, weights in sport.default_position_weights.items():
            assert position in sport.positions.values() and set(weights) <= set(sport.stats)

    def test_its_rates_are_worked_out_from_counts_of_its_own(self, sport):
        for stat in sport.stats.values():
            ratios = stat.ratios(sport.stats)
            assert bool(ratios) == stat.is_rate, stat.key
            for part in (key for r in ratios for key in (r.numerator, r.denominator)):
                assert not sport.stats[part].is_rate
        assert set(sport.default_categories) <= set(sport.stats)

    def test_a_count_made_of_others_is_made_of_ones_espn_has(self, sport):
        for stat, ids in sport.espn_line_parts.items():
            assert stat in sport.stats and set(ids) <= set(sport.espn_stats)

    def test_its_usual_lineup_is_of_its_own_slots(self, sport):
        assert {BENCH, IR} < set(sport.usual_lineup) <= set(sport.slot_ids)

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
    assert by_espn_game("ffl") is NFL and by_espn_game("fhl") is None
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


class TestBaseball:
    # one team's week as ESPN sent it, by statId; it leaves out total bases, which it makes SLG from
    WEEK = {"0": 338, "1": 68, "2": 0.20118343, "3": 19, "4": 3, "5": 4, "6": 26, "9": 0.31065089, "10": 35,
            "34": 233, "35": 336, "37": 79, "39": 27, "41": 1.36480687, "45": 40, "47": 4.63519313, "48": 80,
            "82": 2.96296296}

    @pytest.mark.parametrize("key", ["avg", "slg", "whip", "era", "kbb"])
    def test_a_teams_rates_come_out_as_espns(self, key):
        stat = MLB.stats[key]
        assert rate_of(MLB.espn_line(self.WEEK), stat.ratios(MLB.stats)) == pytest.approx(self.WEEK[str(stat.espn_id)])

    def test_ops_is_two_rates_added_up(self):
        ops = MLB.stats["ops"].ratios(MLB.stats)
        assert [(r.numerator, r.denominator) for r in ops] == [("on_base", "on_base_pa"), ("tb", "ab")]
        # 2 for 4 with a homer, and a walk: .600 on base and 1.250 a bat
        assert rate_of(MLB.espn_line({"0": 4, "1": 2, "5": 1, "10": 1}), ops) == pytest.approx(0.6 + 5 / 4)

    def test_a_rate_with_nothing_to_divide_by_is_none(self):
        era = MLB.stats["era"].ratios(MLB.stats)
        assert rate_of({}, era) is rate_of({"er": 3.0, "outs": 0.0}, era) is None
        assert rate_of({"outs": 9.0}, era) == 0.0
        assert rate_of({"pts": 20.0}, NBA.stats["pts"].ratios(NBA.stats)) is None
        # ESPN's own word for it isn't a number of a line's
        assert MLB.espn_line({"45": 2, "34": 0, "47": "Infinity"}) == {"er": 2.0}
        # nor is one with something to divide by: his line has the counts
        assert MLB.espn_line({"32": 1, "34": 18, "45": 2, "47": 3.0}) == {"p_g": 1.0, "outs": 18.0, "er": 2.0}
        assert MLB.espn_line({"81": 1}) == {"g": 1.0}               # he ran for somebody

    def test_a_grand_slam_is_no_cycle(self):
        # a game of each in 2022, as ESPN sent it: 4 hits of every kind, and a homer that drove in 4 of 5
        assert MLB.espn_line({"5": 1, "30": 1, "31": 0})["cyc"] == 1.0
        slam = MLB.espn_line({"5": 1, "21": 5, "30": 0, "31": 1})
        assert slam["gshr"] == 1.0 and not slam.get("cyc")

    def test_a_teams_week_in_a_category_matchup(self):
        week = {i: {"score": v, "result": None} for i, v in self.WEEK.items()}
        totals = category_totals(MLB, week)
        assert (totals["era"], totals["hr"]) == (self.WEEK["47"], 4)
        assert (totals["tb"], totals["p_wh"], totals["outs"]) == (68 + 19 + 2 * 3 + 3 * 4, 79 + 27, 233)
        # who was hit by a pitch it didn't say, so nothing that counts them is made up
        assert not {"on_base", "obp", "ops"} & set(totals)

    def test_a_rate_espn_leaves_out_is_made_and_an_infinite_one_is_not(self):
        totals = category_totals(MLB, {"0": 20, "1": 5, "34": 0, "45": 0, "47": {"score": "Infinity"}, "junk": 1})
        assert totals["avg"] == 0.25 and "era" not in totals
        assert category_totals(MLB, {"0": 0, "1": 0})["avg"] == 0.0
        assert category_totals(MLB, None) == {}

    def test_a_hitter_and_a_pitcher_who_strike_out_are_two_things(self):
        read = read_points(MLB, [{"statId": 27, "points": -1.0}, {"statId": 48, "points": 1.0}])
        assert read.weights == {"so": -1.0, "k": 1.0}

    def test_only_the_stats_of_a_slots_kind_count_in_it(self):
        """One who hits and pitches on a day scores with the half that his slot is for."""
        line = MLB.espn_line({"0": 4, "1": 2, "5": 1, "10": 1, "32": 1, "33": 1, "34": 18, "39": 2, "48": 7})
        slots = MLB.slot_ids
        bat, arm = MLB.counted(line, slots["UTIL"]), MLB.counted(line, slots["P"])
        assert {**bat, **arm} == line and not bat.keys() & arm.keys()
        assert (bat["bb"], bat["on_base"], arm["p_bb"], arm["p_wh"]) == (1.0, 3.0, 2.0, 2.0)
        assert MLB.counted(line, slots["SP"]) == arm and MLB.counted(line, slots["C"]) == bat
        for slot in (slots["BE"], slots["IR"], None):           # nothing counts there, or his slot isn't known
            assert MLB.counted(line, slot) == line
        assert NBA.counted({"pts": 30.0}, 0) == {"pts": 30.0}   # every slot counts alike

    def test_every_stat_is_a_hitters_or_a_pitchers(self):
        hitters, pitchers = (MLB.stats_of_kind[kind] for kind in MLB.player_kinds)
        assert hitters | pitchers == MLB.stats.keys() and not hitters & pitchers

    def test_the_stats_nothing_reads_have_a_name(self):
        assert not MLB.unread_stats.keys() & MLB.espn_stats.keys()
        assert MLB.unread_stats[72] == "errors"

    def test_its_matchups_are_espns(self):
        # the days of each matchup of a league of 2026, from what its teams scored on each
        calendar = MLB.calendar("2026")
        spans = [(calendar.scoring_period(w["start_date"]), calendar.scoring_period(w["end_date"]))
                 for w in calendar.iter_weeks()]
        assert spans[:2] == [(1, 12), (13, 19)] and len(spans) == 25
        assert spans[14] == (104, 117)                          # the All-Star Game's, two weeks long
        assert all(b == a + 6 for a, b in (*spans[1:14], *spans[15:])) and spans[-1][1] == 187

    def test_two_games_on_a_day_are_one_lineup_day(self):
        calendar = MLB.calendar("2026")
        twice = [(day, team) for day, games in calendar.games_by_date().items()
                 for team, n in Counter(g[k] for g in games for k in ("homeTeam", "awayTeam")).items() if n == 2]
        assert len(twice) == 50
        day = parse_date(twice[0][0])
        assert calendar.lineup_days(day, day) == [day] and calendar.games_between(twice[0][1], day, day) == 1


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

    def test_basketballs_side_of_a_category_matchup(self):
        side = {"13": {"score": 40}, "14": {"score": 90}, "3": {"score": 24.0}, "11": {"score": 10}, "0": {"score": None}}
        assert category_totals(NBA, side) == {
            "pts": 0.0, "ast": 24.0, "tov": 10.0, "fgm": 40.0, "fga": 90.0, "fg_pct": 0.4444, "ato": 2.4}
        assert rate_parts(NBA) == ("fgm", "fga", "ftm", "fta", "fg3m", "fg3a", "ast", "tov")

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


def test_the_table_says_whose_a_slot_is_where_a_sport_has_two_kinds_of_player():
    baseball = table()["mlb"]
    assert baseball["player_kinds"] == ["hitter", "pitcher"]
    whose = {s["name"]: s.get("player") for s in baseball["slots"]}
    assert (whose["UTIL"], whose["P"], whose["BE"]) == ("hitter", "pitcher", None)
    assert table()["nba"]["player_kinds"] == [] and not any("player" in s for s in table()["nba"]["slots"])

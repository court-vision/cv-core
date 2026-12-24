"""Our copy of a league, put back together as ESPN answers it."""

import pytest

from cv_core.db.league_copy import as_answered, players

ANSWER = {"id": 1, "scoringPeriodId": 66, "status": {"latestScoringPeriod": 66},
          "teams": [{"id": 1, "name": "Ours"}, {"id": 2, "name": "Theirs"}], "schedule": [{"id": 9}]}


def entry(player: int, slot: int, word: str = "ACTIVE", locked: bool = False) -> dict:
    return {"playerId": player, "lineupSlotId": slot,
            "playerPoolEntry": {"id": player, "lineupLocked": locked,
                                "player": {"id": player, "injuryStatus": word}}}


def rosters(ours: list[dict], theirs: list[dict]) -> list[dict]:
    return [{"id": 1, "roster": {"entries": ours}}, {"id": 2, "roster": {"entries": theirs}}]


@pytest.mark.unit
class TestAsAnswered:
    def test_each_team_gets_its_roster_and_keeps_the_rest(self):
        got = as_answered(ANSWER, 66, rosters([entry(10, 0)], [entry(20, 12)]))
        assert [(t["name"], [e["playerId"] for e in t["roster"]["entries"]]) for t in got["teams"]] == [
            ("Ours", [10]), ("Theirs", [20])]
        assert got["schedule"] == ANSWER["schedule"] and got["scoringPeriodId"] == 66

    def test_it_says_which_period_it_is_and_what_the_league_is_in(self):
        got = as_answered(ANSWER, 68, rosters([], []))
        assert (got["scoringPeriodId"], got["status"]["latestScoringPeriod"]) == (68, 66)

    def test_a_period_ahead_has_its_own_slots_and_todays_facts(self):
        ahead = rosters([entry(10, 12)], [entry(20, 4)])
        now = rosters([entry(10, 0, "OUT", locked=True)], [entry(20, 4)])
        [mine] = as_answered(ANSWER, 68, ahead, as_now=now)["teams"][0]["roster"]["entries"]
        assert mine["lineupSlotId"] == 12
        assert mine["playerPoolEntry"]["player"]["injuryStatus"] == "OUT"
        assert mine["playerPoolEntry"]["lineupLocked"] is False     # a lock is the period's own

    def test_a_player_no_one_has_today_keeps_the_facts_he_was_read_with(self):
        got = as_answered(ANSWER, 68, rosters([entry(30, 12, "DAY_TO_DAY")], []), as_now=rosters([entry(10, 0)], []))
        assert got["teams"][0]["roster"]["entries"] == [entry(30, 12, "DAY_TO_DAY")]

    def test_a_player_who_changed_teams_is_found_on_the_other(self):
        got = as_answered(ANSWER, 68, rosters([entry(20, 0)], []), as_now=rosters([], [entry(20, 4, "OUT")]))
        assert players(got["teams"][:1])[20]["injuryStatus"] == "OUT"

    def test_what_was_kept_is_left_as_it_is(self):
        kept, now = rosters([entry(10, 12)], []), rosters([entry(10, 0, "OUT")], [])
        as_answered(ANSWER, 68, kept, as_now=now)
        assert kept == rosters([entry(10, 12)], []) and "roster" not in ANSWER["teams"][0]

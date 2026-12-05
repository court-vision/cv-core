"""
The limit an availability verdict puts on the chance a player plays his next game.

The caps are set by hand, close to out for doubtful and questionable, so these
tests pin the values: a change to them is a decision, not a refactor.
"""

from datetime import date

import pytest

from cv_core.availability import (
    NEXT_GAME_CHANCE,
    VERDICTS,
    capped,
    chance_cap,
    game_caps,
    verdict_game,
)
from cv_core.espn_vocab import ESPN_INJURY_STATUSES

THU, FRI, SAT, SUN, MON = (date(2026, 12, d) for d in (3, 4, 5, 6, 7))


@pytest.mark.unit
def test_the_caps_are_the_chosen_ones():
    assert dict(NEXT_GAME_CHANCE) == {
        "out": 0.0, "doubtful": 0.05, "questionable": 0.15, "day_to_day": 0.5, "probable": 0.9,
    }


@pytest.mark.unit
def test_every_cap_is_a_verdict_and_every_espn_tier_is_one():
    assert set(NEXT_GAME_CHANCE) <= set(VERDICTS)
    assert set(ESPN_INJURY_STATUSES.values()) <= set(VERDICTS)


@pytest.mark.unit
def test_worse_verdicts_never_allow_more():
    order = ["out", "doubtful", "questionable", "day_to_day", "probable"]
    caps = [NEXT_GAME_CHANCE[v] for v in order]
    assert caps == sorted(caps)


@pytest.mark.unit
@pytest.mark.parametrize("verdict, cap", [
    ("out", 0.0), ("doubtful", 0.05), ("questionable", 0.15), ("day_to_day", 0.5), ("probable", 0.9),
    ("QUESTIONABLE", 0.15), (" Doubtful ", 0.05), ("DAY_TO_DAY", 0.5),
    ("available", None), ("unknown", None), (None, None), ("", None),
])
def test_chance_cap(verdict, cap):
    assert chance_cap(verdict) == cap


@pytest.mark.unit
@pytest.mark.parametrize("chance, verdict, want", [
    (0.95, "questionable", 0.15),
    (0.10, "questionable", 0.10),    # the projection already thinks less of him
    (0.95, "available", 0.95),
    (0.95, None, 0.95),
    (0.95, "out", 0.0),
    (0.95, "probable", 0.9),
])
def test_capped(chance, verdict, want):
    assert capped(chance, verdict) == want


@pytest.mark.unit
def test_a_verdict_on_an_off_day_speaks_for_the_next_game():
    # Thursday's questionable, his team off until Friday: the Friday game
    assert verdict_game(THU, [FRI, SUN], THU) == FRI


@pytest.mark.unit
def test_a_verdict_on_a_game_day_speaks_for_that_game():
    assert verdict_game(FRI, [FRI, SUN], THU) == FRI


@pytest.mark.unit
def test_a_verdict_never_speaks_for_a_game_behind_today():
    # Thursday's verdict read on Saturday: Sunday's game, not Friday's
    assert verdict_game(THU, [FRI, SUN], SAT) == SUN


@pytest.mark.unit
def test_no_game_left():
    assert verdict_game(SAT, [FRI], SAT) is None
    assert verdict_game(SAT, [], SAT) is None


@pytest.mark.unit
def test_game_caps_the_martin_case():
    # Questionable on Thursday (Dallas off), priced Thursday evening: Friday capped, Sunday free
    assert game_caps([(THU, "questionable")], [FRI, SUN], THU) == {FRI: 0.15}


@pytest.mark.unit
def test_game_caps_the_later_verdict_on_a_game_stands():
    days = [FRI, SUN]
    # cleared on Friday morning: Thursday's questionable no longer limits Friday
    assert game_caps([(THU, "questionable"), (FRI, "available")], days, THU) == {}
    # downgraded on Friday: the doubtful stands
    assert game_caps([(THU, "questionable"), (FRI, "doubtful")], days, THU) == {FRI: 0.05}
    # order of the input does not matter
    assert game_caps([(FRI, "doubtful"), (THU, "questionable")], days, THU) == {FRI: 0.05}


@pytest.mark.unit
def test_game_caps_separate_games():
    # a back-to-back: Friday's questionable is about Friday; Saturday is free
    assert game_caps([(FRI, "questionable")], [FRI, SAT], THU) == {FRI: 0.15}
    assert game_caps([(FRI, "out"), (SAT, "probable")], [FRI, SAT, MON], FRI) == {FRI: 0.0, SAT: 0.9}


@pytest.mark.unit
def test_espn_day_to_day_is_its_own_verdict():
    # ESPN's in-between word: an even guess until the news says more
    assert ESPN_INJURY_STATUSES["DAY_TO_DAY"] == "day_to_day"
    assert ESPN_INJURY_STATUSES["QUESTIONABLE"] == "questionable"
    assert game_caps([(THU, "day_to_day")], [FRI, SUN], THU) == {FRI: 0.5}

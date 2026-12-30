"""The sports a league can play.

    from cv_core.sports import sport_of
    sport = sport_of(league)            # a usr.leagues row, or anything else with a `sport`
    sport.slot_names, sport.calendar(), sport.today()

Adding one is a module beside `nba.py`, `nfl.py` and `mlb.py` and its line in `SPORTS`. Code that serves every
sport takes a `Sport` (or a league, and asks `sport_of`); code about one sport alone may read that
sport's own modules. What has no sport is basketball's: every row was before there was a second one.
"""

from __future__ import annotations

from typing import Any

from cv_core.sports.base import BENCH, IR, LineupPeriod, Slot, SlotKind, Sport, SportKey
from cv_core.sports.mlb import MLB
from cv_core.sports.nba import NBA
from cv_core.sports.nfl import NFL

SPORTS: dict[str, Sport] = {s.key: s for s in (NBA, NFL, MLB)}

__all__ = ["BENCH", "IR", "MLB", "NBA", "NFL", "SPORTS", "LineupPeriod", "Slot", "SlotKind", "Sport", "SportKey",
           "by_espn_game", "get_sport", "sport_of"]


def get_sport(key: str | None) -> Sport:
    """A sport by its key; basketball when none is named. An unknown one is a KeyError."""
    return SPORTS[key or NBA.key]


def sport_of(league: Any) -> Sport:
    """The sport of a league, or of whatever carries its key as `sport`."""
    return get_sport(getattr(league, "sport", None))


def by_espn_game(code: str) -> Sport | None:
    """The sport ESPN calls `code` ("ffl"); None for one we don't have."""
    return next((s for s in SPORTS.values() if s.espn_game == code), None)

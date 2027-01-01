"""Basketball. Its words and ids are `cv_core.espn_vocab`'s and `cv_core.scoring_vocab`'s, which the
code that is about basketball alone reads directly."""

from __future__ import annotations

from datetime import date

from cv_core import season as _season
from cv_core.espn_vocab import (
    ACTIVE_SLOT_IDS,
    BENCH_SLOT_ID,
    IR_SLOT_ID,
    POSITION_MAP,
    PRO_TEAM_MAP,
    TEAM_ABBREV_CORRECTIONS,
)
from cv_core.scoring_vocab import DEFAULT_CATEGORIES, DEFAULT_POINT_WEIGHTS, ESPN_ID_TO_KEY, STATS
from cv_core.season_calendar import nba_calendar
from cv_core.sports.base import Slot, SlotKind, Sport


def _kind(slot_id: int) -> SlotKind:
    if slot_id in ACTIVE_SLOT_IDS:
        return "start"
    return {BENCH_SLOT_ID: "bench", IR_SLOT_ID: "ir"}.get(slot_id, "other")  # type: ignore[return-value]


def _season_on(day: date) -> str:
    """The season the service is in, which its settings may pin, for a date in today's; else the date's own."""
    own = _season.season_for_date(day)
    return _season.current_season() if own == _season.season_for_date(date.today()) else own


NBA = Sport(
    key="nba",
    name="Basketball",
    league="NBA",
    espn_game="fba",
    lineup_period="day",
    slots=tuple(Slot(i, name, _kind(i)) for i, name in POSITION_MAP.items() if isinstance(i, int)),
    flex_slot="UT",
    positions={1: "PG", 2: "SG", 3: "SF", 4: "PF", 5: "C"},
    pro_teams={i: TEAM_ABBREV_CORRECTIONS.get(code, code) for i, code in PRO_TEAM_MAP.items()},
    stats=STATS,
    espn_stats={i: ((key, 1.0),) for i, key in ESPN_ID_TO_KEY.items()},
    default_weights=DEFAULT_POINT_WEIGHTS,
    season_on=_season_on,
    season_of_year=lambda year: _season.season_from_year(year - 1),
    calendar_for=nba_calendar,
    usual_lineup={"PG": 1, "SG": 1, "SF": 1, "PF": 1, "C": 1, "G": 1, "F": 1, "UT": 3, "BE": 3, "IR": 1},
    default_categories=tuple(DEFAULT_CATEGORIES),
)

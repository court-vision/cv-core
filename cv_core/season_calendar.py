"""
The fantasy-week calendar: the generated files and the week and season math over them.

Two generated files per season ship as package data in `cv_core/calendars/`
(built by backend's `scripts/build_season_calendar.py` from the raw NBA feed,
which stays in the backend repo):

- `schedule{yy}-{yy}.json`: the fantasy weeks, {"schedule": {"1": {startDate,
  endDate, gameSpan, games: {TRICODE: {"dayIdx": true}}}}}. Week ids match
  ESPN's weekly scoring-period ids (the All-Star weeks are merged into one
  14-day week).
- `matchupsPerDay{yy}-{yy}.json`: {"MM/DD/YYYY": [{homeTeam, awayTeam}]} for
  every game date, preseason included.

A regenerated calendar ships as a cv-core release instead of files copied into
each service. Everything here takes the season explicitly; each service's
`services/schedule_service.py` fills in `settings.nba_season` and the ESPN
fantasy day.
"""

from __future__ import annotations

import functools
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterator, Literal, Optional

from cv_core.season import espn_year_for, short_key

CALENDAR_DIR = Path(__file__).parent / "calendars"
CalendarKind = Literal["schedule", "matchupsPerDay"]
SeasonPhase = Literal["preseason", "regular", "offseason"]

_CACHE: dict[tuple[str, str], dict] = {}


# ---- files -----------------------------------------------------------------


def calendar_path(kind: CalendarKind, season: str) -> Path:
    """`schedule26-27.json` or `matchupsPerDay26-27.json` for "2026-27"."""
    return CALENDAR_DIR / f"{kind}{short_key(season)}.json"


def load_calendar(kind: CalendarKind, season: str) -> dict:
    """One generated file, parsed once per process."""
    key = (kind, season)
    if key not in _CACHE:
        path = calendar_path(kind, season)
        if not path.exists():
            raise FileNotFoundError(
                f"No {kind} calendar for season {season}: expected {path.name} in cv-core's "
                "calendars (run backend's scripts/build_season_calendar.py and release cv-core)"
            )
        with open(path, "r") as f:
            _CACHE[key] = json.load(f)
    return _CACHE[key]


def week_map(season: str) -> dict:
    """{"1": {startDate, endDate, gameSpan, games}, ...} from the fantasy-week file."""
    return load_calendar("schedule", season).get("schedule", {})


def games_by_date(season: str) -> dict:
    """{"MM/DD/YYYY": [{homeTeam, awayTeam}]} from the per-day file."""
    return load_calendar("matchupsPerDay", season)


def available_seasons() -> list[str]:
    """Seasons with both files, oldest first ("2025-26", "2026-27")."""
    seasons = []
    for path in sorted(CALENDAR_DIR.glob("schedule??-??.json")):
        first, second = path.stem[len("schedule"):].split("-")
        season = f"20{first}-{second}"
        if calendar_path("matchupsPerDay", season).exists():
            seasons.append(season)
    return seasons


def reset_cache() -> None:
    """Forget loaded calendars."""
    _CACHE.clear()


@functools.lru_cache(maxsize=4096)
def parse_date(date_str: str) -> date:
    """Parse a calendar date in MM/DD/YYYY format.

    Cached: the season calendar holds a few hundred distinct dates, and one
    `season_bounds` call parsed about 870 of them with strptime. A `date` is
    immutable, so handing out the same object is safe.
    """
    return datetime.strptime(date_str, "%m/%d/%Y").date()


# ---- weeks -----------------------------------------------------------------


def _week_dict(matchup_num: int, matchup_data: dict) -> dict:
    return {
        "matchup_number": int(matchup_num),
        "start_date": parse_date(matchup_data["startDate"]),
        "end_date": parse_date(matchup_data["endDate"]),
        "game_span": matchup_data["gameSpan"],
        "games": matchup_data["games"],
    }


def iter_weeks(season: str) -> Iterator[dict]:
    """Every fantasy week in order: {matchup_number, start_date, end_date, game_span, games}."""
    for num, data in sorted(week_map(season).items(), key=lambda kv: int(kv[0])):
        yield _week_dict(int(num), data)


def max_week(season: str) -> int:
    return max((int(k) for k in week_map(season)), default=0)


def week_containing(day: date, season: str) -> Optional[dict]:
    """The fantasy week holding `day`, with `current_day_index` (0-based); None outside the calendar."""
    for week in iter_weeks(season):
        if week["start_date"] <= day <= week["end_date"]:
            week["current_day_index"] = (day - week["start_date"]).days
            return week
    return None


def streaming_week(day: date, season: str) -> Optional[dict]:
    """
    The week streaming picks are for: the week holding `day`, or (before opening
    night) week 1 as the *upcoming* one, at day 0 with `upcoming=True`, so a
    manager can shop the free-agent pool for opening week before it starts.
    None after the last week.
    """
    current = week_containing(day, season)
    if current is not None:
        current["upcoming"] = False
        return current

    first = next(iter_weeks(season), None)
    if first is not None and day < first["start_date"]:
        first["current_day_index"] = 0
        first["upcoming"] = True
        return first
    return None


def week_by_number(matchup_number: int, season: str) -> Optional[dict]:
    """A week by its number (1-based), or None if it isn't in the calendar."""
    matchup_data = week_map(season).get(str(matchup_number))
    if matchup_data:
        return _week_dict(int(matchup_number), matchup_data)
    return None


def dates_for_scoring_periods(scoring_periods: list[int], season: str) -> Optional[tuple[date, date]]:
    """
    Combined date range covering the given ESPN *weekly* scoring-period ids.

    Playoff rounds map one matchup period to several ids (e.g. [22, 23]).
    Ids outside the calendar are ignored; None when none match.
    """
    weeks = week_map(season)
    starts, ends = [], []
    for sp in scoring_periods:
        entry = weeks.get(str(sp))
        if entry:
            starts.append(parse_date(entry["startDate"]))
            ends.append(parse_date(entry["endDate"]))
    if not starts:
        return None
    return (min(starts), max(ends))


def espn_scoring_periods(matchup_period_map: Optional[dict], current_matchup_period: int) -> list[int]:
    """ESPN weekly scoring-period ids for a matchup period (falls back to the id itself)."""
    ids = matchup_period_map.get(str(current_matchup_period)) if matchup_period_map else None
    if not ids:
        return [int(current_matchup_period)]
    return [int(x) for x in ids]


# ---- season bounds ---------------------------------------------------------


@dataclass(frozen=True)
class SeasonBounds:
    season: str
    espn_year: int
    opening_night: date
    regular_season_end: date
    preseason_start: Optional[date]
    week_count: int


def season_bounds(season: str) -> SeasonBounds:
    weeks = list(iter_weeks(season))
    if not weeks:
        raise ValueError(f"Calendar for {season} has no weeks")
    first_day = min((parse_date(k) for k in games_by_date(season)), default=None)
    opening = weeks[0]["start_date"]
    preseason_start = first_day if first_day is not None and first_day < opening else None
    return SeasonBounds(
        season=season,
        espn_year=espn_year_for(season),
        opening_night=opening,
        regular_season_end=weeks[-1]["end_date"],
        preseason_start=preseason_start,
        week_count=len(weeks),
    )


def season_phase(day: date, season: str) -> SeasonPhase:
    """preseason (from the first preseason game to opening night), regular, or offseason."""
    b = season_bounds(season)
    if day < b.opening_night:
        return "preseason" if b.preseason_start is not None and day >= b.preseason_start else "offseason"
    if day <= b.regular_season_end:
        return "regular"
    return "offseason"


def season_day(day: date, season: str) -> Optional[int]:
    """1-based day of the regular season (ESPN's scoringPeriodId), None outside it."""
    b = season_bounds(season)
    if b.opening_night <= day <= b.regular_season_end:
        return (day - b.opening_night).days + 1
    return None


def date_for_espn_scoring_period(period_id: int, season: str) -> date:
    """ESPN's day-granular scoringPeriodId → calendar date (1 = opening night)."""
    return season_bounds(season).opening_night + timedelta(days=int(period_id) - 1)


# ---- team schedule ---------------------------------------------------------


def remaining_game_days(team_abbrev: str, day: date, season: str) -> list[int]:
    """A team's game-day indices (0-based) on or after `day` in the week holding it."""
    week = week_containing(day, season)
    if not week:
        return []
    current_day_index = week["current_day_index"]
    team_games = week["games"].get(team_abbrev, {})
    return sorted(int(d) for d in team_games if int(d) >= current_day_index)


def back_to_back_pairs(game_days: list[int]) -> list[tuple[int, int]]:
    """Consecutive day pairs (back-to-backs) in a sorted list of day indices."""
    return [(game_days[i], game_days[i + 1]) for i in range(len(game_days) - 1)
            if game_days[i + 1] - game_days[i] == 1]


def games_on_date(day: date, season: str) -> list[dict]:
    """Games on a date from the per-day file ([{homeTeam, awayTeam}]; [] if none)."""
    return games_by_date(season).get(day.strftime("%m/%d/%Y"), [])

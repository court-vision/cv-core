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
each service. Everything here takes the season explicitly;
`cv_core.schedule_service` fills in the service's own season and the ESPN
fantasy day.
"""

from __future__ import annotations

import functools
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterator, Literal, Optional

from cv_core.logging import get_logger
from cv_core.season import espn_year_for, short_key

log = get_logger("schedule_service")

CALENDAR_DIR = Path(__file__).parent / "calendars"
CalendarKind = Literal["schedule", "matchupsPerDay"]
SeasonPhase = Literal["preseason", "regular", "offseason"]

_CACHE: dict[Path, dict] = {}


@functools.lru_cache(maxsize=4096)
def parse_date(date_str: str) -> date:
    """Parse a calendar date in MM/DD/YYYY format.

    Cached: the season calendar holds a few hundred distinct dates, and one
    `season_bounds` call parsed about 870 of them with strptime. A `date` is
    immutable, so handing out the same object is safe.
    """
    return datetime.strptime(date_str, "%m/%d/%Y").date()


def espn_scoring_periods(matchup_period_map: Optional[dict], current_matchup_period: int) -> list[int]:
    """ESPN weekly scoring-period ids for a matchup period (falls back to the id itself)."""
    ids = matchup_period_map.get(str(current_matchup_period)) if matchup_period_map else None
    if not ids:
        return [int(current_matchup_period)]
    return [int(x) for x in ids]


def back_to_back_pairs(game_days: list[int]) -> list[tuple[int, int]]:
    """Consecutive day pairs (back-to-backs) in a sorted list of day indices."""
    return [(game_days[i], game_days[i + 1]) for i in range(len(game_days) - 1)
            if game_days[i + 1] - game_days[i] == 1]


def _week_dict(matchup_num: int, matchup_data: dict) -> dict:
    return {
        "matchup_number": int(matchup_num),
        "start_date": parse_date(matchup_data["startDate"]),
        "end_date": parse_date(matchup_data["endDate"]),
        "game_span": matchup_data["gameSpan"],
        "games": matchup_data["games"],
    }


@dataclass(frozen=True)
class SeasonBounds:
    season: str
    espn_year: int
    opening_night: date
    regular_season_end: date
    preseason_start: Optional[date]
    week_count: int


@dataclass(frozen=True)
class Calendar:
    """One sport's season: its two files, and the week and season math over them.

    The days are lineup days, the ones a lineup is set for. Basketball sets one a day. A sport
    that sets one a week (`cv_core.sports.Sport.lineup_period`) files the whole week under the day
    it opens on, so its weeks have one day in them and all of this holds for it unchanged.
    """

    season: str
    #: What the sport's files start with: "" for basketball, "nfl-" for football.
    prefix: str = ""
    #: The season as its files name it: "26-27".
    file_key: str = ""
    #: ESPN's seasonId for it.
    espn_year: int = 0

    # ---- files ---------------------------------------------------------------

    def path(self, kind: CalendarKind) -> Path:
        return CALENDAR_DIR / f"{self.prefix}{kind}{self.file_key}.json"

    def load(self, kind: CalendarKind) -> dict:
        """One generated file, parsed once per process."""
        path = self.path(kind)
        if path not in _CACHE:
            if not path.exists():
                raise FileNotFoundError(
                    f"No {kind} calendar for season {self.season}: expected {path.name} in cv-core's "
                    "calendars (its README says which script writes it)"
                )
            with open(path, "r") as f:
                _CACHE[path] = json.load(f)
        return _CACHE[path]

    def week_map(self) -> dict:
        """{"1": {startDate, endDate, gameSpan, games}, ...} from the fantasy-week file."""
        return self.load("schedule").get("schedule", {})

    def games_by_date(self) -> dict:
        """{"MM/DD/YYYY": [{homeTeam, awayTeam}]} from the per-day file."""
        return self.load("matchupsPerDay")

    # ---- weeks ---------------------------------------------------------------

    def iter_weeks(self) -> Iterator[dict]:
        """Every fantasy week in order: {matchup_number, start_date, end_date, game_span, games}."""
        for num, data in sorted(self.week_map().items(), key=lambda kv: int(kv[0])):
            yield _week_dict(int(num), data)

    def max_week(self) -> int:
        return max((int(k) for k in self.week_map()), default=0)

    def week_containing(self, day: date) -> Optional[dict]:
        """The fantasy week holding `day`, with `current_day_index` (0-based); None outside the calendar."""
        for week in self.iter_weeks():
            if week["start_date"] <= day <= week["end_date"]:
                week["current_day_index"] = (day - week["start_date"]).days
                return week
        return None

    def streaming_week(self, day: date) -> Optional[dict]:
        """
        The week streaming picks are for: the week holding `day`, or (before opening
        night) week 1 as the *upcoming* one, at day 0 with `upcoming=True`, so a
        manager can shop the free-agent pool for opening week before it starts.
        None after the last week.
        """
        current = self.week_containing(day)
        if current is not None:
            current["upcoming"] = False
            return current

        first = next(self.iter_weeks(), None)
        if first is not None and day < first["start_date"]:
            first["current_day_index"] = 0
            first["upcoming"] = True
            return first
        return None

    def week_by_number(self, matchup_number: int) -> Optional[dict]:
        """A week by its number (1-based), or None if it isn't in the calendar."""
        matchup_data = self.week_map().get(str(matchup_number))
        if matchup_data:
            return _week_dict(int(matchup_number), matchup_data)
        return None

    def dates_for_scoring_periods(self, scoring_periods: list[int]) -> Optional[tuple[date, date]]:
        """
        Combined date range covering the given ESPN *weekly* scoring-period ids.

        Playoff rounds map one matchup period to several ids (e.g. [22, 23]).
        Ids outside the calendar are ignored; None when none match.
        """
        weeks = self.week_map()
        starts, ends = [], []
        for sp in scoring_periods:
            entry = weeks.get(str(sp))
            if entry:
                starts.append(parse_date(entry["startDate"]))
                ends.append(parse_date(entry["endDate"]))
        if not starts:
            return None
        return (min(starts), max(ends))

    def matchup_dates(self, matchup_periods: Optional[dict], matchup_period: int,
                      latest_scoring_period: Optional[int] = None) -> Optional[tuple[date, date]]:
        """
        The first and last lineup day of an ESPN matchup period.

        Primary: the league's `scheduleSettings.matchupPeriods` weekly ids indexed
        into the calendar (they match when ESPN merges the All-Star weeks the way
        the calendar does). Safety net: `status.latestScoringPeriod` is ESPN's
        lineup day, so if that day falls outside the resolved range (or nothing
        resolved), the calendar week containing it wins and a warning is logged:
        the current week stays right even if ESPN's numbering diverges from ours.
        """
        ids = espn_scoring_periods(matchup_periods, matchup_period)
        dates = self.dates_for_scoring_periods(ids)

        if latest_scoring_period:
            try:
                today = self.day_of_scoring_period(int(latest_scoring_period))
            except (TypeError, ValueError, FileNotFoundError):
                today = None
            if today is not None and (dates is None or not (dates[0] <= today <= dates[1])):
                week = self.week_containing(today)
                if week is not None:
                    log.warning(
                        "espn_period_misaligned",
                        matchup_period=matchup_period, scoring_periods=ids,
                        latest_scoring_period=latest_scoring_period, day=str(today),
                        resolved=[str(d) for d in dates] if dates else None,
                        calendar_week=week["matchup_number"],
                    )
                    return (week["start_date"], week["end_date"])
        return dates

    def lineup_days(self, first: date, last: date) -> list[date]:
        """Every lineup day from `first` to `last`."""
        return [first + timedelta(days=i) for i in range((last - first).days + 1)]

    # ---- season bounds -------------------------------------------------------

    def bounds(self) -> SeasonBounds:
        weeks = list(self.iter_weeks())
        if not weeks:
            raise ValueError(f"Calendar for {self.season} has no weeks")
        first_day = min((parse_date(k) for k in self.games_by_date()), default=None)
        opening = weeks[0]["start_date"]
        preseason_start = first_day if first_day is not None and first_day < opening else None
        return SeasonBounds(
            season=self.season,
            espn_year=self.espn_year,
            opening_night=opening,
            regular_season_end=weeks[-1]["end_date"],
            preseason_start=preseason_start,
            week_count=len(weeks),
        )

    def phase(self, day: date) -> SeasonPhase:
        """preseason (from the first preseason game to opening night), regular, or offseason."""
        b = self.bounds()
        if day < b.opening_night:
            return "preseason" if b.preseason_start is not None and day >= b.preseason_start else "offseason"
        if day <= b.regular_season_end:
            return "regular"
        return "offseason"

    def scoring_period(self, day: date) -> Optional[int]:
        """ESPN's scoringPeriodId for a lineup day: the 1-based day of the regular season. None outside it."""
        b = self.bounds()
        if b.opening_night <= day <= b.regular_season_end:
            return (day - b.opening_night).days + 1
        return None

    def day_of_scoring_period(self, period_id: int) -> date:
        """The lineup day of ESPN's scoringPeriodId (1 = opening night)."""
        return self.bounds().opening_night + timedelta(days=int(period_id) - 1)

    # ---- team schedule -------------------------------------------------------

    def remaining_game_days(self, team_abbrev: str, day: date) -> list[int]:
        """A team's game-day indices (0-based) on or after `day` in the week holding it."""
        week = self.week_containing(day)
        if not week:
            return []
        current_day_index = week["current_day_index"]
        team_games = week["games"].get(team_abbrev, {})
        return sorted(int(d) for d in team_games if int(d) >= current_day_index)

    def games_between(self, team_abbrev: str, first: date, last: date) -> int:
        """How many games a team plays from one lineup day to another."""
        return sum(
            week["start_date"] + timedelta(days=day) <= last
            for week in self.iter_weeks() if week["start_date"] <= last and week["end_date"] >= first
            for day in self.remaining_game_days(team_abbrev, max(first, week["start_date"]))
        )

    def games_on_date(self, day: date) -> list[dict]:
        """Games on a date from the per-day file ([{homeTeam, awayTeam}]; [] if none)."""
        return self.games_by_date().get(day.strftime("%m/%d/%Y"), [])


@dataclass(frozen=True)
class WeeklyCalendar(Calendar):
    """A sport that sets one lineup a week: ESPN's scoring period is the week itself."""

    def scoring_period(self, day: date) -> Optional[int]:
        week = self.week_containing(day)
        return week["matchup_number"] if week else None

    def day_of_scoring_period(self, period_id: int) -> date:
        """The lineup day of a week; one outside the season is counted on in sevens."""
        week = self.week_by_number(period_id)
        if week is not None:
            return week["start_date"]
        return self.bounds().opening_night + timedelta(weeks=int(period_id) - 1)

    def lineup_days(self, first: date, last: date) -> list[date]:
        return [week["start_date"] for week in self.iter_weeks() if first <= week["start_date"] <= last]


def reset_cache() -> None:
    """Forget loaded calendars."""
    _CACHE.clear()


# ---- the NBA's -------------------------------------------------------------
#
# What both services have always called, for a season like "2026-27". A caller that knows its
# league's sport asks `cv_core.sports` for that sport's calendar instead.


def nba_calendar(season: str) -> Calendar:
    return Calendar(season=season, file_key=short_key(season), espn_year=espn_year_for(season))


def calendar_path(kind: CalendarKind, season: str) -> Path:
    """`schedule26-27.json` or `matchupsPerDay26-27.json` for "2026-27"."""
    return nba_calendar(season).path(kind)


def load_calendar(kind: CalendarKind, season: str) -> dict:
    """One generated file, parsed once per process."""
    return nba_calendar(season).load(kind)


def week_map(season: str) -> dict:
    return nba_calendar(season).week_map()


def games_by_date(season: str) -> dict:
    return nba_calendar(season).games_by_date()


def available_seasons() -> list[str]:
    """Seasons with both files, oldest first ("2025-26", "2026-27")."""
    seasons = []
    for path in sorted(CALENDAR_DIR.glob("schedule??-??.json")):
        first, second = path.stem[len("schedule"):].split("-")
        season = f"20{first}-{second}"
        if calendar_path("matchupsPerDay", season).exists():
            seasons.append(season)
    return seasons


def iter_weeks(season: str) -> Iterator[dict]:
    return nba_calendar(season).iter_weeks()


def max_week(season: str) -> int:
    return nba_calendar(season).max_week()


def week_containing(day: date, season: str) -> Optional[dict]:
    return nba_calendar(season).week_containing(day)


def streaming_week(day: date, season: str) -> Optional[dict]:
    return nba_calendar(season).streaming_week(day)


def week_by_number(matchup_number: int, season: str) -> Optional[dict]:
    return nba_calendar(season).week_by_number(matchup_number)


def dates_for_scoring_periods(scoring_periods: list[int], season: str) -> Optional[tuple[date, date]]:
    return nba_calendar(season).dates_for_scoring_periods(scoring_periods)


def season_bounds(season: str) -> SeasonBounds:
    return nba_calendar(season).bounds()


def season_phase(day: date, season: str) -> SeasonPhase:
    return nba_calendar(season).phase(day)


def season_day(day: date, season: str) -> Optional[int]:
    """1-based day of the regular season (ESPN's scoringPeriodId), None outside it."""
    return nba_calendar(season).scoring_period(day)


def date_for_espn_scoring_period(period_id: int, season: str) -> date:
    """ESPN's day-granular scoringPeriodId → calendar date (1 = opening night)."""
    return nba_calendar(season).day_of_scoring_period(period_id)


def remaining_game_days(team_abbrev: str, day: date, season: str) -> list[int]:
    return nba_calendar(season).remaining_game_days(team_abbrev, day)


def games_on_date(day: date, season: str) -> list[dict]:
    return nba_calendar(season).games_on_date(day)

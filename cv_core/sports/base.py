"""What a sport is to Court Vision: the facts everything else asks for instead of assuming basketball's.

A `Sport` is data and three small rules (its season's name, the day a lineup is set for, its
calendar). It holds no logic a league or a team needs: that is written once, and takes a sport.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from math import isfinite
from typing import Literal

from cv_core.nba_calendar import fantasy_day
from cv_core.scoring_vocab import StatDef
from cv_core.season_calendar import Calendar

SlotKind = Literal["start", "bench", "ir", "other"]
LineupPeriod = Literal["day", "week"]
SportKey = Literal["nba", "nfl", "mlb"]

ESPN_FANTASY = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/{}/seasons/{}"

#: The bench and IR are called this in every sport, whatever ESPN's ids for them.
BENCH = "BE"
IR = "IR"


@dataclass(frozen=True)
class Slot:
    """One of ESPN's lineup slots."""

    id: int
    name: str
    #: `other`: ESPN's own, which nobody is moved in or out of.
    kind: SlotKind = "start"
    #: The kind of player who scores in it, one of the sport's `player_kinds`; None where it has only one.
    player: str | None = None


@dataclass(frozen=True)
class Sport:
    key: SportKey                                       # in the database and on the wire
    name: str                                           # "Basketball"
    league: str                                         # "NBA"
    espn_game: str                                      # ESPN's code in its URLs: "fba"
    lineup_period: LineupPeriod                         # how long one lineup counts for
    slots: tuple[Slot, ...]                             # in the order a lineup is drawn
    flex_slot: str                                      # the starting slot that takes the most players
    positions: Mapping[int, str]                        # ESPN's defaultPositionId -> position
    pro_teams: Mapping[int, str]                        # ESPN's proTeamId -> the code its facts are keyed by
    stats: Mapping[str, StatDef]
    #: ESPN's statId -> the stats it pays for, each with the points one of it is worth per point of
    #: ESPN's ("every 25 passing yards" is 0.04 of a passing yard).
    espn_stats: Mapping[int, tuple[tuple[str, float], ...]]
    default_weights: Mapping[str, float]
    season_on: Callable[[date], str]                    # the season a date is in
    season_of_year: Callable[[int], str]                # ESPN's seasonId -> the season
    calendar_for: Callable[[str], Calendar]             # a season's calendar
    #: The lineup of ESPN's default league, its bench and IR included: what a room without a league drafts for.
    usual_lineup: Mapping[str, int]
    default_position_weights: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    #: Stats of a player's line that ESPN counts in parts: the stat -> its statIds, added up. One said twice
    #: counts twice.
    espn_line_parts: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    #: A league may pay one position more or less than the others for a stat.
    pays_by_position: bool = False
    #: Its kinds of player, where one kind's stats count for nothing in the other's slots: baseball's hitters
    #: and pitchers. One who is both scores as the slot he is in. None where every starting slot counts alike.
    player_kinds: tuple[str, ...] = ()
    #: Each of those kinds -> the stats that are its own.
    stats_of_kind: Mapping[str, frozenset[str]] = field(default_factory=dict)
    #: ESPN's stats that a league can count and nothing here reads, by statId, as they are told to its owner.
    unread_stats: Mapping[int, str] = field(default_factory=dict)
    #: The categories of a league that hasn't said its own, in display order; none where leagues of
    #: this sport can't be won on categories.
    default_categories: tuple[str, ...] = ()

    @property
    def has_categories(self) -> bool:
        return bool(self.default_categories)

    # ---- slots ---------------------------------------------------------------

    @property
    def slot_names(self) -> dict[int, str]:
        return {s.id: s.name for s in self.slots}

    @property
    def slot_ids(self) -> dict[str, int]:
        return {s.name: s.id for s in self.slots if s.name}

    @property
    def active_slot_ids(self) -> frozenset[int]:
        """The slots that score."""
        return frozenset(s.id for s in self.slots if s.kind == "start")

    @property
    def bench_slot_id(self) -> int:
        return self.slot_ids[BENCH]

    @property
    def ir_slot_id(self) -> int:
        return self.slot_ids[IR]

    # ---- ESPN ----------------------------------------------------------------

    def espn_season_url(self, year: int) -> str:
        """ESPN's fantasy API for a season of this sport: its schedule and its players."""
        return ESPN_FANTASY.format(self.espn_game, int(year))

    def espn_league_url(self, year: int, league_id: int | str) -> str:
        return f"{self.espn_season_url(year)}/segments/0/leagues/{league_id}"

    def espn_line(self, stats: Mapping[str, float]) -> dict[str, float]:
        """A player's line by our stat keys, from the `stats` ESPN sends of a game or a week (by its statId).
        Only what he has some of, and no rate: that is worked out from its counts."""
        line: dict[str, float] = {}
        for key, stat in self.stats.items():
            if stat.is_rate:
                continue
            ids = self.espn_line_parts.get(key) or (() if stat.espn_id is None else (stat.espn_id,))
            total = sum(float(stats.get(str(i)) or 0) for i in ids)
            if total and isfinite(total):
                line[key] = total
        return line

    def counted(self, line: Mapping[str, float], slot_id: int | None) -> Mapping[str, float]:
        """What of a player's line counts in a slot: only the stats of the kind of player it is for. All of it
        where every slot counts alike, and on the bench, on IR and where his slot isn't known."""
        kind = next((s.player for s in self.slots if s.id == slot_id), None)
        if kind is None:
            return line
        own = self.stats_of_kind[kind]
        return {key: value for key, value in line.items() if key in own}

    # ---- time ----------------------------------------------------------------

    def lineup_day(self, day: date) -> date:
        """The day the lineup covering `day` is filed under: the day itself, or, where a lineup
        covers a week, the Tuesday that week opens on."""
        if self.lineup_period == "day":
            return day
        return date.fromordinal(day.toordinal() - (day.weekday() - 1) % 7)

    def today(self, now: datetime | None = None) -> date:
        """The lineup day we are in. ESPN's day turns at 3 AM Eastern in every sport."""
        return self.lineup_day(fantasy_day(now))

    def calendar(self, season: str | None = None) -> Calendar:
        """A season's calendar; this one's when it isn't said."""
        return self.calendar_for(season or self.season_on(self.today()))

    # ---- players -------------------------------------------------------------

    def position(self, default_position_id: int | None) -> str | None:
        return self.positions.get(default_position_id) if default_position_id is not None else None

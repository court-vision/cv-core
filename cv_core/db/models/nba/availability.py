"""
nba.availability_reports and nba.player_availability (migration 0035).

`AvailabilityReport` is the append-only log of what each source said about a
player for a game (or, for roster-level sources, a date): one row per status
change, never one per poll. `PlayerAvailability` is the resolved verdict, one
row per (player, game_date); `changed_at` moves only when `verdict` changes and
is what the late-scratch reactor keys on. data-platform's availability pipeline
writes both; the backend reads the verdict.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Collection, NamedTuple, Optional

from peewee import (
    BigAutoField,
    BooleanField,
    CharField,
    CompositeKey,
    DateField,
    DateTimeField,
    ForeignKeyField,
    SmallIntegerField,
    TextField,
    UUIDField,
)

from cv_core.db import BaseModel
from cv_core.db.models.nba.news import NewsItem
from cv_core.db.models.nba.players import Player

REPORT_SOURCES = ("nba_boxscore", "nba_report", "espn_injuries", "espn_fantasy", "news_claim")
# `inactive` / `active` only ever come from the box score.
REPORT_STATUSES = ("out", "doubtful", "questionable", "day_to_day", "probable", "available", "inactive", "active")
# How far back ESPN's injury list is looked for: it is stored again on every date.
ESPN_LIST_WITHIN = timedelta(days=2)
VERDICTS = ("out", "doubtful", "questionable", "day_to_day", "probable", "available", "unknown")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class OnEspnList(NamedTuple):
    """What ESPN's injury list says of a player: `available` once it has stopped naming him."""

    status: str
    injury: Optional[str]
    back: Optional[date]                           # the day it expects him back


class AvailabilityReport(BaseModel):
    id = BigAutoField()
    player = ForeignKeyField(Player, on_delete="CASCADE", backref="availability_reports", column_name="player_id")
    game_id = CharField(max_length=20, null=True)  # when the source is per game; no FK, see 0035
    game_date = DateField()
    source = CharField(max_length=16)
    status = CharField(max_length=12)
    reason = CharField(max_length=100, null=True)
    detail = TextField(null=True)
    expected_return = DateField(null=True)
    source_time = DateTimeField(null=True)         # the source's own timestamp
    observed_at = DateTimeField(default=_now)
    confidence = SmallIntegerField()               # 100 box score ... 40-60 news claim
    news_item = ForeignKeyField(NewsItem, null=True, on_delete="SET NULL", column_name="news_item_id")
    pipeline_run_id = UUIDField(null=True)

    class Meta:
        table_name = "availability_reports"
        schema = "nba"

    @classmethod
    def espn_list(cls, today: date, player_ids: Optional[Collection[int]] = None) -> dict[int, OnEspnList]:
        """Blocking: ESPN's injury list as it was last read, of `player_ids` or of everybody on it, by NBA id.

        It is the one source that says when a player is expected back. A verdict keeps only the words of the
        source that decided it, and the NBA's report and the box score, which decide most, give no day: so
        whoever wants the day reads it here, whoever ruled him out."""
        if player_ids is not None and not player_ids:
            return {}
        query = cls.select(cls.player, cls.status, cls.reason, cls.expected_return).where(
            (cls.source == "espn_injuries")
            & cls.game_date.between(today - ESPN_LIST_WITHIN, today + timedelta(days=1)))
        if player_ids is not None:
            query = query.where(cls.player.in_(sorted({int(i) for i in player_ids})))
        newest = query.distinct([cls.player]).order_by(cls.player, cls.observed_at.desc(), cls.id.desc())
        return {int(r.player_id): OnEspnList(r.status, r.reason, r.expected_return) for r in newest}


class PlayerAvailability(BaseModel):
    player = ForeignKeyField(Player, on_delete="CASCADE", backref="availability", column_name="player_id")
    game_date = DateField()
    game_id = CharField(max_length=20, null=True)
    verdict = CharField(max_length=12)
    final = BooleanField(default=False)            # the box score has spoken
    decided_by = CharField(max_length=16, null=True)
    reason = CharField(max_length=100, null=True)
    detail = TextField(null=True)
    expected_return = DateField(null=True)
    confidence = SmallIntegerField(null=True)
    previous_verdict = CharField(max_length=12, null=True)
    changed_at = DateTimeField(default=_now)       # last time `verdict` changed
    updated_at = DateTimeField(default=_now)
    # Migration 0083: when `verdict` or `expected_return` last moved, and when a verdict change was
    # last news on the game's own date
    moved_at = DateTimeField(null=True)
    news_at = DateTimeField(null=True)

    class Meta:
        table_name = "player_availability"
        schema = "nba"
        primary_key = CompositeKey("player", "game_date")

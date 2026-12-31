"""
league.league_copies / league_copy_days / league_readers — our one live copy of each fantasy league (Backboard row
`next-infra-project`): ESPN's own answer about it, as last read, with a version that goes up whenever
something in it has changed.

    league_copies       a row per league: everything but the rosters, and the free agents most owned at ESPN
    league_copy_days    a row per scoring period: every team's roster in it, membership and slots
    league_readers      a row per account in it whose sign-in isn't the one it is read with: whether that reads it too

Written by the data platform alone (its services/league_copy.py), which asks ESPN whether the league has
changed on the beat gofer's flows keep. Read through `cv_core.db.league_copy`, which puts a period back
together as ESPN answers it, so whatever reads ESPN's payload reads the copy's.

A period that is over keeps the rosters it ended with, for good. The one the league is in and the ones
ahead are the copy's to change.

A copy may be shown only to a user with a team in the league whose sign-in at the provider works: it is
read with any one of theirs, and the others are asked about beside it (`cv_core.db.league_copy.Check.readers`).
"""

from datetime import datetime, timezone

from peewee import BigIntegerField, BooleanField, CharField, CompositeKey, DateField, ForeignKeyField, IntegerField
from playhouse.postgres_ext import BinaryJSONField, DateTimeTZField

from cv_core.db import BaseModel
from cv_core.db.models.leagues import League
from cv_core.db.models.teams import Team


def _now() -> datetime:
    return datetime.now(timezone.utc)


class LeagueCopy(BaseModel):
    """A league as last read."""

    league = ForeignKeyField(League, column_name="league_id", primary_key=True, on_delete="CASCADE")
    version = BigIntegerField()                     # one more with every change to what is kept here or of a period
    scoring_period_id = IntegerField()              # the period the league is in: ESPN's own count
    answer = BinaryJSONField()                      # the provider's answer for that period, without the rosters
    etag = CharField(max_length=128, null=True)     # its fingerprint: sent back, an unchanged league answers empty
    free_agents = BinaryJSONField(null=True)        # the players no team has, the most owned first; None: not read yet
    free_agents_etag = CharField(max_length=128, null=True)     # the fingerprint of their own read
    read_as = ForeignKeyField(Team, column_name="read_as_team_id", null=True, on_delete="SET NULL")   # whose sign-in read it
    changed_at = DateTimeTZField(default=_now)      # when this version was read
    checked_at = DateTimeTZField(default=_now)      # when the provider last said it still stands
    days_checked_at = DateTimeTZField(default=_now, null=True)  # the same, of every period ahead; None: they are owed a read

    class Meta:
        table_name = "league_copies"
        schema = "league"

    def __repr__(self):
        return f"<LeagueCopy(league={self.league_id}, version={self.version}, period={self.scoring_period_id})>"


class LeagueCopyDay(BaseModel):
    """Every team's roster in one scoring period (a day in the NBA)."""

    league = ForeignKeyField(League, column_name="league_id", on_delete="CASCADE")
    scoring_period_id = IntegerField()
    starts_on = DateField()                         # the period's first day on the calendar
    version = BigIntegerField()                     # the copy's version this period last changed in
    teams = BinaryJSONField()                       # [{"id", "roster"}], as the provider answers them
    etag = CharField(max_length=128, null=True)     # the fingerprint of this period's own read, when it had one
    changed_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "league_copy_days"
        schema = "league"
        primary_key = CompositeKey("league", "scoring_period_id")

    def __repr__(self):
        return f"<LeagueCopyDay(league={self.league_id}, period={self.scoring_period_id}, version={self.version})>"


class LeagueReader(BaseModel):
    """What the provider last answered another account of the league, beside the one whose sign-in reads the copy."""

    team = ForeignKeyField(Team, column_name="team_id", primary_key=True, on_delete="CASCADE")     # the account's
    league = ForeignKeyField(League, column_name="league_id", on_delete="CASCADE")
    reads = BooleanField()                          # whether its sign-in reads the league
    asked_at = DateTimeTZField()

    class Meta:
        table_name = "league_readers"
        schema = "league"

    def __repr__(self):
        return f"<LeagueReader(league={self.league_id}, team={self.team_id}, reads={self.reads})>"

"""nfl.week_reports (migration 0115): what was known of a player before a week's games, and ESPN's own projection of it.

For the week that is on, `nfl.players.injury_status` can be hours newer than the report here, which nflverse gives out once a night.
"""

from datetime import datetime, timezone

from peewee import BigIntegerField, BooleanField, CharField, CompositeKey, SmallIntegerField, TextField
from playhouse.postgres_ext import BinaryJSONField, DateTimeTZField

from cv_core.db import BaseModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class WeekReport(BaseModel):
    player_id = BigIntegerField()
    season = SmallIntegerField()
    week = SmallIntegerField()
    team = CharField(max_length=8)
    position = CharField(max_length=8)
    roster_status = CharField(max_length=8, null=True)          # the league's: ACT, INA (inactive on game day), RES, PUP, SUS, DEV, ...
    depth_rank = SmallIntegerField(null=True)                   # his place at his position, 1 first
    report_status = CharField(max_length=16, null=True)         # Questionable, Doubtful, Out, and Probable before 2016
    practice = CharField(max_length=8, null=True)               # full, limited, none
    injury = TextField(null=True)                               # as the team's report names it
    starter = BooleanField(null=True)                           # quarterbacks only, once a starter is named
    espn_line = BinaryJSONField(null=True, index=False)         # ESPN's projection; {}: nothing expected of him, None: not projected
    updated_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "week_reports"
        schema = "nfl"
        primary_key = CompositeKey("player_id", "season", "week")
        indexes = ((("season", "week"), False),)

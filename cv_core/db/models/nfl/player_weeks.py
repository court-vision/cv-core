"""nfl.player_weeks (migration 0115): what a player, or a defense, did in a week.

A row is there for everybody who took part in the game: a snap on offense or special teams, or any stat. So a player with
no row did not play, and one with an empty line played and did nothing that counts.
"""

from datetime import datetime, timezone

from peewee import BigIntegerField, BooleanField, CharField, CompositeKey, DoubleField, SmallIntegerField
from playhouse.postgres_ext import BinaryJSONField, DateTimeTZField

from cv_core.db import BaseModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PlayerWeek(BaseModel):
    player_id = BigIntegerField()
    season = SmallIntegerField()
    week = SmallIntegerField()
    team = CharField(max_length=8)                              # the one he played it for
    opponent = CharField(max_length=8)
    position = CharField(max_length=8)
    game_id = BigIntegerField()
    line = BinaryJSONField(default=dict, index=False)           # {stat: count}; a stat that isn't there is zero
    snap_share = DoubleField(null=True)                         # his share of the offense's snaps, 0 to 1
    final = BooleanField(default=False)                         # the game is over
    updated_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "player_weeks"
        schema = "nfl"
        primary_key = CompositeKey("player_id", "season", "week")
        indexes = ((("season", "week"), False),)

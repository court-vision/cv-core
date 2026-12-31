"""mlb.starters (migration 0125): what ESPN has said of who starts a game, each time it said something new.

ESPN names a game's starting pitchers some days ahead, and changes its mind. **The newest row of a player and a game is what
stands** (`latest`), and the ones before it say how early ESPN was right.
"""

from datetime import datetime, timezone

from peewee import BigIntegerField, CharField, CompositeKey, SmallIntegerField
from playhouse.postgres_ext import DateTimeTZField

from cv_core.db import BaseModel

#: ESPN's words for a player and a game of his team
PROBABLE, NOT_STARTING = "PROBABLE", "NOTSTARTING"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Starter(BaseModel):
    game_id = BigIntegerField()
    player_id = BigIntegerField()
    said_at = DateTimeTZField(default=_now)
    status = CharField(max_length=16, null=True)                # None: ESPN says nothing of him any more
    lineup_order = SmallIntegerField(null=True)                 # his place in the batting order, once ESPN has it

    class Meta:
        table_name = "starters"
        schema = "mlb"
        primary_key = CompositeKey("game_id", "player_id", "said_at")

    @classmethod
    def latest(cls):
        """What stands: the newest word on each player and game. Add a `where` for the games you want."""
        return (cls.select().distinct(cls.game_id, cls.player_id)
                .order_by(cls.game_id, cls.player_id, cls.said_at.desc()))

"""mlb.player_games (migration 0125): what a player did in a game.

A row is there for everybody ESPN counts a game for, pinch runners too. A player with no row did not play, or only came in
to field. One who hit and pitched has both in one line: no stat of a hitter's has the name of a pitcher's. While
`mlb.games.status` isn't FINAL it is the line so far.
"""

from datetime import datetime, timezone

from peewee import BigIntegerField, CharField, CompositeKey, DateField
from playhouse.postgres_ext import BinaryJSONField, DateTimeTZField

from cv_core.db import BaseModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PlayerGame(BaseModel):
    player_id = BigIntegerField()
    game_id = BigIntegerField()
    day = DateField()                                           # the game's lineup day
    team = CharField(max_length=8)                              # the one he played it for
    line = BinaryJSONField(default=dict, index=False)           # {stat: count}
    updated_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "player_games"
        schema = "mlb"
        primary_key = CompositeKey("player_id", "game_id")
        indexes = ((("day",), False),)

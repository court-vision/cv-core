"""mlb.games (migration 0125): the regular season's games."""

from datetime import datetime, timezone

from peewee import BigIntegerField, CharField, DateField, SmallIntegerField
from playhouse.postgres_ext import DateTimeTZField

from cv_core.db import BaseModel

#: A game's status, as in the other sports, and one that isn't played on its day: rain puts some twenty off a year. Such a
#: game keeps its row, and the one played in its place has another. A game stays ON until we have somebody's line
#: of it, or ESPN says that both teams sat it out
OFF, TO_COME, ON, FINAL = 0, 1, 2, 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Game(BaseModel):
    id = BigIntegerField(primary_key=True)                      # ESPN's event id
    season = SmallIntegerField()                                # its year
    scoring_period = SmallIntegerField()                        # ESPN's: opening night's day is 1
    day = DateField()                                           # the lineup day; two games can share it, and the teams too
    starts_at = DateTimeTZField(null=True)                      # None: the hour isn't set
    home_team = CharField(max_length=8)
    away_team = CharField(max_length=8)
    status = SmallIntegerField(default=TO_COME)
    updated_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "games"
        schema = "mlb"
        indexes = ((("day",), False),)

    def __repr__(self):
        return f"<mlb.Game({self.day}: {self.away_team} at {self.home_team})>"

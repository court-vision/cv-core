"""nfl.games (migration 0115): the regular season's games, their scores and what the betting lines expected."""

from datetime import datetime, timezone

from peewee import BigIntegerField, CharField, DoubleField, SmallIntegerField, TextField
from playhouse.postgres_ext import DateTimeTZField

from cv_core.db import BaseModel

#: A game's status, as in nba.live_game_score_snapshots. It only goes up
TO_COME, ON, FINAL = 1, 2, 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Game(BaseModel):
    id = BigIntegerField(primary_key=True)                      # ESPN's event id
    season = SmallIntegerField()                                # the year it starts in
    week = SmallIntegerField()                                  # ESPN's scoring period, 1 to 18
    kickoff_at = DateTimeTZField(index=True)
    home_team = CharField(max_length=8)
    away_team = CharField(max_length=8)
    home_score = SmallIntegerField(null=True)                   # None until it is played
    away_score = SmallIntegerField(null=True)
    status = SmallIntegerField(default=TO_COME)
    period = SmallIntegerField(null=True)
    clock = TextField(null=True)
    spread = DoubleField(null=True)                             # the points the home team is favored by; below zero, it isn't
    total = DoubleField(null=True)                              # the points both are expected to score
    roof = TextField(null=True)                                 # outdoors, dome, closed, open
    updated_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "games"
        schema = "nfl"
        indexes = ((("season", "week"), False),)

    def __repr__(self):
        return f"<nfl.Game({self.season} week {self.week}: {self.away_team} at {self.home_team})>"

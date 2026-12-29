"""nfl.players (migration 0115): everybody a fantasy football lineup can seat, and the 32 defenses."""

from datetime import datetime, timezone

from peewee import BigIntegerField, CharField, DateField, SmallIntegerField, TextField
from playhouse.postgres_ext import DateTimeTZField

from cv_core.db import BaseModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Player(BaseModel):
    id = BigIntegerField(primary_key=True)                      # ESPN's; a defense's is below zero
    gsis_id = CharField(max_length=16, null=True)               # the league's own id, which nflverse goes by
    yahoo_id = CharField(max_length=16, null=True)
    name = TextField()
    name_normalized = TextField(index=True)                     # cv_core.transformers.normalize_name
    position = CharField(max_length=8)                          # QB, RB (fullbacks too), WR, TE, K, D/ST
    team = CharField(max_length=8, null=True)                   # today's; None: on no team
    birth_date = DateField(null=True)
    rookie_season = SmallIntegerField(null=True)
    draft_pick = SmallIntegerField(null=True)                   # overall; None: undrafted, or not known
    injury_status = CharField(max_length=32, null=True)         # today's, in ESPN's word: ACTIVE, QUESTIONABLE, OUT, ...
    headshot_url = TextField(null=True)
    updated_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "players"
        schema = "nfl"

    def __repr__(self):
        return f"<nfl.Player(id={self.id}, name='{self.name}')>"

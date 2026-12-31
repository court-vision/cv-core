"""mlb.players (migration 0125): everybody ESPN lists, minor leaguers included."""

from datetime import datetime, timezone

from peewee import BigIntegerField, CharField, SmallIntegerField, TextField
from playhouse.postgres_ext import ArrayField, DateTimeTZField

from cv_core.db import BaseModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Player(BaseModel):
    id = BigIntegerField(primary_key=True)                      # ESPN's; one who hits and pitches is one player
    name = TextField()
    name_normalized = TextField(index=True)                     # cv_core.transformers.normalize_name
    position = CharField(max_length=8)                          # his first: SP, RP, C, 1B, 2B, 3B, SS, LF, CF, RF, DH
    eligible_slots = ArrayField(SmallIntegerField, default=list, index=False)   # ESPN's slot ids, by its own default rules
    team = CharField(max_length=8, null=True)                   # today's; None: on no team
    injury_status = CharField(max_length=32, null=True)         # today's, in ESPN's word: ACTIVE, DAY_TO_DAY, OUT, ...
    updated_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "players"
        schema = "mlb"

    def __repr__(self):
        return f"<mlb.Player(id={self.id}, name='{self.name}')>"

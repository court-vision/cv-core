"""mlb.projections (migration 0125): what ESPN expects of a player over the rest of the season, day by day.

ESPN has no projection of a single day, and keeps no old one: its line shrinks to what is left of the season, and at the end
of it there is none. So each day's is kept here. **A day without a row is a day on which nothing changed**: the newest row up
to a day is what ESPN said on it.
"""

from datetime import datetime, timezone

from peewee import BigIntegerField, CompositeKey, DateField
from playhouse.postgres_ext import BinaryJSONField, DateTimeTZField

from cv_core.db import BaseModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Projection(BaseModel):
    player_id = BigIntegerField()
    day = DateField()                                           # the lineup day ESPN said it on; its year is the season
    line = BinaryJSONField(default=dict, index=False)           # {stat: count}; {}: ESPN expects nothing more of him
    updated_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "projections"
        schema = "mlb"
        primary_key = CompositeKey("player_id", "day")

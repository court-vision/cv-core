"""mlb.draft_market (migration 0133): whom ESPN says to draft, and when its drafts take him, day by day.

ESPN ranks everybody twice, for points leagues and for category leagues (its STANDARD and ROTO), and the two lists disagree by a
lot: a closer is worth a pick in one and hardly in the other. It keeps no old one. **A day without a row is a day on which
nothing changed**: the newest row up to a day is what ESPN said on it, which is also how a finished draft is read on the list its
drafters had in front of them. A row with nothing in it: ESPN has let him go.
"""

from datetime import date, datetime, timezone

from peewee import BigIntegerField, CompositeKey, DateField, FloatField, IntegerField, SmallIntegerField
from playhouse.postgres_ext import DateTimeTZField

from cv_core.db import BaseModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class DraftMarket(BaseModel):
    player_id = BigIntegerField()
    day = DateField()                                           # the lineup day ESPN said it on; its year is the season
    overall_rank = IntegerField(null=True)                      # on the list for points leagues
    auction_value = SmallIntegerField(null=True)                # what it would pay for him there, of $260
    roto_rank = IntegerField(null=True)                         # on the list for category leagues
    roto_auction_value = SmallIntegerField(null=True)
    adp = FloatField(null=True)                                 # the pick ESPN's drafts take him at; None: none of them do
    updated_at = DateTimeTZField(default=_now)

    class Meta:
        table_name = "draft_market"
        schema = "mlb"
        primary_key = CompositeKey("player_id", "day")

    @classmethod
    def on(cls, day: date):
        """What stood on a day of its season: the newest row of each player up to it."""
        return (cls.select().distinct(cls.player_id).where(cls.day.between(date(day.year, 1, 1), day))
                .order_by(cls.player_id, cls.day.desc()))

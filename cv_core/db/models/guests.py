"""
usr.guests — people looking at their league without an account (Backboard row `open-without-sign-in`).

A guest is a row in `usr.users` like anybody else, with one team, so whatever reads a team by its id
reads a guest's too. The row here is what says it is a guest, and holds the key their browser shows for
it. A guest who stays away is deleted, with the team.

Written by the backend alone (its services/guests.py). Whatever goes through every team leaves guests
out: `cv_core.db.saved_teams.of_an_account`.
"""

from datetime import datetime, timezone

from peewee import CharField, ForeignKeyField
from playhouse.postgres_ext import DateTimeTZField

from cv_core.db import BaseModel
from cv_core.db.models.users import User


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Guest(BaseModel):
    user = ForeignKeyField(User, column_name="user_id", primary_key=True, on_delete="CASCADE")
    token_hash = CharField(max_length=64, unique=True)      # sha256 of the key; the key itself is never stored
    created_at = DateTimeTZField(default=_now)
    last_used_at = DateTimeTZField(default=_now)            # kept to within a few minutes

    class Meta:
        table_name = "guests"
        schema = "usr"

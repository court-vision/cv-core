"""
Which of the saved teams a job that goes through all of them is for.

`usr.teams` holds the teams of accounts and those of guests (`cv_core.db.models.guests`), who look at a
league without an account for a while. A guest's team is read when the guest opens a page, and never
otherwise: no nightly snapshot, no copy of the league, no share in the move ledger.

    Team.select().where(of_an_account())
"""

from __future__ import annotations

from peewee import Expression

from cv_core.db.models.guests import Guest
from cv_core.db.models.teams import Team


def of_an_account() -> Expression:
    """The teams whose owner has an account."""
    return Team.user_id.not_in(Guest.select(Guest.user))

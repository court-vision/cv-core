"""
Which of the saved teams a job that goes through all of them is for.

`usr.teams` holds the teams of accounts and those of guests (`cv_core.db.models.guests`), who look at a
league without an account for a while. A guest's team is read when the guest opens a page, and never
otherwise: no nightly snapshot, no copy of the league, no share in the move ledger.

It also holds the teams of every sport. A job that only knows one sport's leagues says which:

    Team.select().where(of_an_account() & plays(NBA))
"""

from __future__ import annotations

from functools import reduce
from operator import and_

from peewee import Expression

from cv_core.db.models.guests import Guest
from cv_core.db.models.leagues import League
from cv_core.db.models.teams import Team
from cv_core.sports import NBA, SPORTS, Sport


def of_an_account() -> Expression:
    """The teams whose owner has an account."""
    return Team.user_id.not_in(Guest.select(Guest.user))


def plays(sport: Sport) -> Expression:
    """The teams that play this sport: their league says so, or, for a team whose league was never stored, what
    was saved with the team. One that says nothing was saved before there was a second sport."""
    def says(key: str) -> Expression:
        return Team.league_info.contains(f'"sport": "{key}"')          # as json.dumps writes it

    if sport is NBA:
        unread = reduce(and_, (~says(key) for key in SPORTS if key != NBA.key))
    else:
        unread = says(sport.key)
    return Team.league.in_(League.select(League.id).where(League.sport == sport.key)) | (Team.league.is_null() & unread)

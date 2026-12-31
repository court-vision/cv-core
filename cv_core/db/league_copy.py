"""
Reading our copy of a fantasy league (cv_core.db.models.league_copies), put back together as ESPN answers it.

    copy = league_copy.read(league_id)              the period the league is in
    copy = league_copy.read(league_id, period)      another one: over, or ahead
    league_copy.ahead(league_id, periods, team)     who is on a team in several periods ahead, and in which slot
    league_copy.last_check(league_id)               when ESPN last said it stands, and who may see it

`copy.answer` is what ESPN's league endpoint returns for that period with the views the copy is read with,
so the code that reads ESPN's payload reads this one unchanged. Three things are not ESPN's:

- **It has no stat lines.** ESPN's live ones change every few seconds during games; ours come from the box
  scores.
- **A player is as he is now.** ESPN changes a player's injury word on every period at once, but each period
  is a read of its own, and one ahead may have been read a moment sooner. So a period ahead has only who is
  on each roster, and in which slot, for itself, and takes what is said of each player from the period the
  league is in. A period that is over keeps what was said when it ended.
- **It has nothing that is one manager's own** (a waiver claim that hasn't run, a watch list, the members'
  settings), because everyone in the league reads one copy.

`copy.free_agents` is ESPN's list of the players no team has, the FREE_AGENTS most owned first, as its player pool
answers it, with each player's facts and no more. It is a read of its own, so it is None until the copy has made it.

Whether the user may see the league is the caller's to check: `copy.readers` says whose sign-in reads it at ESPN, which is
the one this very copy was last held against ESPN with, and any other that ESPN took in the last hour. Blocking
database access.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

from peewee import JOIN, SQL, Value, fn

from cv_core.db.models.league_copies import LeagueCopy, LeagueCopyDay, LeagueReader
from cv_core.db.models.teams import Team


# How many free agents the copy keeps: as many as the Week desk's market weighs
FREE_AGENTS = 150
# How long an account may see the copy after ESPN took its sign-in, when it isn't the one the copy is read with
READS_FOR = timedelta(hours=1)


@dataclass(frozen=True)
class Copy:
    version: int                # of the league as a whole
    checked_at: datetime        # when ESPN last said it stands
    answer: dict[str, Any]
    free_agents: Optional[list[dict[str, Any]]] = None
    readers: frozenset[int] = frozenset()       # the users who may see it


@dataclass(frozen=True)
class Check:
    """The last time ESPN was asked about a league."""

    at: datetime
    readers: frozenset[int]     # the users who may see the copy


def _readers() -> Any:
    """The users whose sign-in reads the league: the one the copy was read with, and whoever else ESPN took lately."""
    lately = LeagueReader.reads & (LeagueReader.asked_at > datetime.now(timezone.utc) - READS_FOR)
    return fn.ARRAY(Team.select(Team.user_id)
                    .join(LeagueReader, JOIN.LEFT_OUTER, on=(
                        (LeagueReader.team == Team.team_id) & (LeagueReader.league == LeagueCopy.league)))
                    .where((Team.league == LeagueCopy.league) & ((Team.team_id == LeagueCopy.read_as) | lately)))


def last_check(league_id: int) -> Optional[Check]:
    """When the copy was last held against ESPN, without reading it. None when there is no copy."""
    found = (LeagueCopy.select(LeagueCopy.checked_at, _readers().alias("readers"))
             .where(LeagueCopy.league == league_id).tuples().first())
    return Check(found[0], frozenset(found[1])) if found is not None else None


def read(league_id: int, scoring_period_id: Optional[int] = None) -> Optional[Copy]:
    """The league in that period (default: the one it is in), or None when the copy doesn't have it."""
    # One statement, so that the league and its rosters are of the same version, whatever is stored meanwhile
    days = LeagueCopyDay.select(fn.jsonb_object_agg(LeagueCopyDay.scoring_period_id, LeagueCopyDay.teams)).where(
        (LeagueCopyDay.league == LeagueCopy.league)
        & LeagueCopyDay.scoring_period_id.in_([LeagueCopy.scoring_period_id, scoring_period_id or 0]))
    kept = (LeagueCopy.select(LeagueCopy.version, LeagueCopy.checked_at, LeagueCopy.scoring_period_id,
                              LeagueCopy.answer, LeagueCopy.free_agents, _readers().alias("readers"), days.alias("rosters"))
            .where(LeagueCopy.league == league_id).namedtuples().first())
    if kept is None:
        return None
    now = kept.scoring_period_id
    wanted = now if scoring_period_id is None else scoring_period_id
    rosters = {int(period): teams for period, teams in (kept.rosters or {}).items()}
    if wanted not in rosters or now not in rosters:
        return None
    return Copy(kept.version, kept.checked_at,
                as_answered(kept.answer, wanted, rosters[wanted], as_now=rosters[now] if wanted > now else None),
                kept.free_agents, frozenset(kept.readers))


def ahead(league_id: int, periods: Iterable[int], team_id: Optional[int] = None) -> dict[int, list[dict]]:
    """Who is on every team, or on `team_id`'s (ESPN's id) alone, in each of these periods ahead, and in which slot:
    the `teams` that `as_answered` puts into the league's answer.

    A period is left out when the copy can't tell it: it isn't kept, the team isn't in it, or it is owed a read (the
    league has changed, and ESPN is still to say what that did to it). The next period is asked about whenever the
    league itself is, so that one is never owed."""
    teams: Any = LeagueCopyDay.teams
    if team_id is not None:
        teams = fn.jsonb_path_query_array(teams, SQL("'$[*] ? (@.id == $team)'::jsonpath"),
                                          fn.jsonb_build_object("team", Value(team_id)))
    period, now = LeagueCopyDay.scoring_period_id, LeagueCopy.scoring_period_id
    found = (LeagueCopyDay.select(period, teams.alias("rosters")).join(LeagueCopy, on=LeagueCopyDay.league == LeagueCopy.league)
             .where((LeagueCopyDay.league == league_id) & period.in_([*periods])
                    & ((period == now + 1) | ((period > now) & LeagueCopy.days_checked_at.is_null(False)))))
    return {period: rosters for period, rosters in found.tuples() if rosters}


def as_answered(answer: dict, period: int, teams: list[dict], *, as_now: Optional[list[dict]] = None) -> dict:
    """The league's `answer` with a period's rosters in it. `as_now`: the rosters of the period the league is
    in, whose facts about a player stand in for the ones in `teams`."""
    facts = players(as_now or [])
    rosters = {team["id"]: _with_facts(team["roster"], facts) for team in teams}
    return {
        **answer,
        "scoringPeriodId": period,
        "teams": [{**team, "roster": rosters[team["id"]]} if team["id"] in rosters else team
                  for team in answer.get("teams") or []],
    }


def players(teams: list[dict]) -> dict[int, dict]:
    """What ESPN says of each player on these rosters, by his ESPN id."""
    return {entry["playerId"]: entry["playerPoolEntry"]["player"]
            for team in teams for entry in team["roster"].get("entries") or []}


def _with_facts(roster: dict, facts: dict[int, dict]) -> dict:
    if not facts:
        return roster
    return {**roster, "entries": [
        {**entry, "playerPoolEntry": {**entry["playerPoolEntry"], "player": facts[entry["playerId"]]}}
        if entry["playerId"] in facts else entry
        for entry in roster.get("entries") or []
    ]}

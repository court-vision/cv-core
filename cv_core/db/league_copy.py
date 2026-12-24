"""
Reading our copy of a fantasy league (cv_core.db.models.league_copies), put back together as ESPN answers it.

    copy = league_copy.read(league_id)              the period the league is in
    copy = league_copy.read(league_id, period)      another one: over, or ahead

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

Whether the user may see the league is the caller's to have checked. Blocking database access.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from peewee import fn

from cv_core.db.models.league_copies import LeagueCopy, LeagueCopyDay


@dataclass(frozen=True)
class Copy:
    version: int                # of the league as a whole
    checked_at: datetime        # when ESPN last said it stands
    answer: dict[str, Any]


def read(league_id: int, scoring_period_id: Optional[int] = None) -> Optional[Copy]:
    """The league in that period (default: the one it is in), or None when the copy doesn't have it."""
    # One statement, so that the league and its rosters are of the same version, whatever is stored meanwhile
    days = LeagueCopyDay.select(fn.jsonb_object_agg(LeagueCopyDay.scoring_period_id, LeagueCopyDay.teams)).where(
        (LeagueCopyDay.league == LeagueCopy.league)
        & LeagueCopyDay.scoring_period_id.in_([LeagueCopy.scoring_period_id, scoring_period_id or 0]))
    kept = (LeagueCopy.select(LeagueCopy.version, LeagueCopy.checked_at, LeagueCopy.scoring_period_id,
                              LeagueCopy.answer, days.alias("rosters"))
            .where(LeagueCopy.league == league_id).namedtuples().first())
    if kept is None:
        return None
    now = kept.scoring_period_id
    wanted = now if scoring_period_id is None else scoring_period_id
    rosters = {int(period): teams for period, teams in (kept.rosters or {}).items()}
    if wanted not in rosters or now not in rosters:
        return None
    return Copy(kept.version, kept.checked_at,
                as_answered(kept.answer, wanted, rosters[wanted], as_now=rosters[now] if wanted > now else None))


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

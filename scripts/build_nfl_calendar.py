#!/usr/bin/env python3
"""Football's season calendar, from ESPN's schedule.

    python scripts/build_nfl_calendar.py 2026

Writes `cv_core/calendars/nfl-schedule{year}.json` and `nfl-matchupsPerDay{year}.json`, in the shape of
basketball's two files (`cv_core.season_calendar`). A lineup covers a week, so a week is one day long,
filed under the Tuesday it opens on: every game of week 1 is under that Tuesday, each with its own
`kickoff`. A game ESPN has no date for yet is in its week without one.

ESPN moves games between days of a week late in the season (never between weeks), so a rebuilt file
changes kickoffs and little else.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests  # noqa: TID251 a script run by hand, not part of the package

from cv_core.nba_calendar import fantasy_day
from cv_core.season_calendar import CALENDAR_DIR
from cv_core.sports import NFL

URL = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/{game}/seasons/{year}?view=proTeamSchedules_wl"


def read(year: int) -> dict:
    answer = requests.get(URL.format(game=NFL.espn_game, year=year), timeout=30)
    answer.raise_for_status()
    return answer.json()


def build(payload: dict) -> tuple[dict, dict]:
    """(the week file, the per-day file)."""
    games: dict[int, dict[int, dict]] = defaultdict(dict)          # week -> game id -> game
    for team in payload["settings"]["proTeams"]:
        for week, played in (team.get("proGamesByScoringPeriod") or {}).items():
            for g in played:
                kickoff = None
                if g.get("date") and not g.get("startTimeTBD"):
                    kickoff = datetime.fromtimestamp(g["date"] / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                games[int(week)][g["id"]] = {
                    "id": g["id"],
                    "homeTeam": NFL.pro_teams[g["homeProTeamId"]],
                    "awayTeam": NFL.pro_teams[g["awayProTeamId"]],
                    "kickoff": kickoff,
                    "_date": g.get("date"),
                }
    # The day each week opens, from its first game; a week whose games have no dates yet counts from one that has
    dated = {week: NFL.lineup_day(fantasy_day(datetime.fromtimestamp(
                 min(g["_date"] for g in played.values() if g["_date"]) / 1000, timezone.utc)))
             for week, played in games.items() if any(g["_date"] for g in played.values())}
    if games and not dated:
        raise SystemExit("ESPN has no dates for this season yet")
    schedule, per_day = {}, {}
    for week in sorted(games):
        played = sorted(games[week].values(), key=lambda g: (g["_date"] or 0, g["id"]))
        near = min(dated, key=lambda w: abs(w - week))
        opens = (dated[near] + timedelta(weeks=week - near)).strftime("%m/%d/%Y")
        teams = sorted({g[side] for g in played for side in ("homeTeam", "awayTeam")})
        schedule[str(week)] = {"startDate": opens, "endDate": opens, "gameSpan": 1,
                               "games": {team: {"0": True} for team in teams}}
        per_day[opens] = [{k: v for k, v in g.items() if k != "_date"} for g in played]
    return {"schedule": schedule}, per_day


def write(path: Path, content: dict) -> None:
    path.write_text(json.dumps(content, indent=1) + "\n")
    print(f"wrote {path.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("year", type=int, help="the year the season starts in, ESPN's seasonId")
    year = parser.parse_args().year
    schedule, per_day = build(read(year))
    if len(per_day) != len(schedule["schedule"]):
        raise SystemExit("two weeks open on the same day")
    write(CALENDAR_DIR / f"nfl-schedule{year}.json", schedule)
    write(CALENDAR_DIR / f"nfl-matchupsPerDay{year}.json", per_day)


if __name__ == "__main__":
    main()

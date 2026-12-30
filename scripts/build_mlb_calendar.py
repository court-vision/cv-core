#!/usr/bin/env python3
"""Baseball's season calendar, from ESPN's schedule.

    python scripts/build_mlb_calendar.py 2026

Writes `cv_core/calendars/mlb-schedule{year}.json` and `mlb-matchupsPerDay{year}.json`, in the shape of
basketball's two files (`cv_core.season_calendar`), each game with its own `start`. A team that plays twice
in a day has two games on it. A postponed game is only on the day it is made up.

ESPN says which day of the season a game is on, but not where its matchups begin. They go like this, as its
leagues of 2025 and 2026 had them: a matchup is a week from Monday to Sunday, the first one runs to the
second Sunday, and the week of the All-Star Game is one matchup with the week before it. Once a league of
the season is there to look at, hold the file against it (a side's `pointsByScoringPeriod` has the days of
each matchup).
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import requests  # noqa: TID251 a script run by hand, not part of the package

from cv_core.nba_calendar import fantasy_day
from cv_core.season_calendar import CALENDAR_DIR
from cv_core.sports import MLB

WEEK = timedelta(days=7)


def read(year: int) -> dict:
    answer = requests.get(MLB.espn_season_url(year), params={"view": "proTeamSchedules_wl"}, timeout=30)
    answer.raise_for_status()
    return answer.json()


def matchups(played: list[date]) -> list[tuple[date, date]]:
    """The first and last day of each matchup, from the days with games."""
    opening, last = min(played), max(played)
    sunday = opening + timedelta(days=6 - opening.weekday())
    spans = [(opening, sunday + WEEK)]
    while spans[-1][1] < last:
        monday = spans[-1][1] + timedelta(days=1)
        spans.append((monday, monday + WEEK - timedelta(days=1)))
    # nobody plays for four days around the All-Star Game; only the first week has a longer gap (games abroad)
    days = sorted(d for d in played if d > spans[0][1])
    before, after = max(zip(days, days[1:]), key=lambda pair: pair[1] - pair[0])
    stars = next(i for i, (first, end) in enumerate(spans) if first <= before + timedelta(days=1) <= end)
    if after - before > timedelta(days=2):
        spans[stars - 1:stars + 1] = [(spans[stars - 1][0], spans[stars][1])]
    return spans


def build(payload: dict) -> tuple[dict, dict]:
    """(the week file, the per-day file)."""
    games: dict[date, dict[int, dict]] = defaultdict(dict)          # day -> game id -> game
    for team in payload["settings"]["proTeams"]:
        for played in (team.get("proGamesByScoringPeriod") or {}).values():
            for g in played:
                if not g.get("validForLocking", True):              # postponed
                    continue
                start = datetime.fromtimestamp(g["date"] / 1000, timezone.utc)
                games[fantasy_day(start)][g["id"]] = {
                    "id": g["id"],
                    "homeTeam": MLB.pro_teams[g["homeProTeamId"]],
                    "awayTeam": MLB.pro_teams[g["awayProTeamId"]],
                    "start": None if g.get("startTimeTBD") else start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "_order": (g["date"], g["id"]),
                    "_period": g["scoringPeriodId"],
                }
    if not games:
        raise SystemExit("ESPN has no games for this season yet")
    opening = min(games)
    for day, played in games.items():
        if any(g["_period"] != (day - opening).days + 1 for g in played.values()):
            raise SystemExit(f"ESPN counts {day} as another day of the season than we do")
    schedule = {}
    for week, (first, last) in enumerate(matchups(list(games)), start=1):
        teams: dict[str, dict[str, bool]] = defaultdict(dict)
        for day in sorted(d for d in games if first <= d <= last):
            for g in games[day].values():
                teams[g["homeTeam"]][str((day - first).days)] = teams[g["awayTeam"]][str((day - first).days)] = True
        schedule[str(week)] = {"startDate": first.strftime("%m/%d/%Y"), "endDate": last.strftime("%m/%d/%Y"),
                               "gameSpan": (last - first).days + 1, "games": dict(sorted(teams.items()))}
    per_day = {
        day.strftime("%m/%d/%Y"): [{k: v for k, v in g.items() if not k.startswith("_")}
                                   for g in sorted(games[day].values(), key=lambda g: g["_order"])]
        for day in sorted(games)
    }
    return {"schedule": schedule}, per_day


def write(name: str, content: dict) -> None:
    """A week, or a game, to a line."""
    def lines(key: str, value: dict | list) -> str:
        entries = [f"{json.dumps(k)}: {json.dumps(v)}" for k, v in value.items()] if isinstance(value, dict) else [
            json.dumps(v) for v in value]
        opens, closes = "{}" if isinstance(value, dict) else "[]"
        return f"{json.dumps(key)}: {opens}\n  " + ",\n  ".join(entries) + f"\n {closes}"

    text = "{\n " + ",\n ".join(lines(k, v) for k, v in content.items()) + "\n}\n"
    assert json.loads(text) == content
    (CALENDAR_DIR / name).write_text(text)
    print(f"wrote {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("year", type=int, help="the season's year, ESPN's seasonId")
    year = parser.parse_args().year
    schedule, per_day = build(read(year))
    write(f"mlb-schedule{year}.json", schedule)
    write(f"mlb-matchupsPerDay{year}.json", per_day)


if __name__ == "__main__":
    main()

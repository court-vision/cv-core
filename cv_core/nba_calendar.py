"""
The NBA game date — one rule, one timezone.

A "game date" is the night a game belongs to, not the calendar date it ended
on: a game tipping at 22:30 ET finishes after midnight and still belongs to the
day it started. The rule everywhere is **6 AM Eastern** — before 6 AM ET we are
still on the previous night's game date.

Eastern, specifically, because the API's readers ask in Eastern. Both services
share this module so the writer of a date column and its reader cannot drift
apart by timezone: for years the pipelines derived their dates in Central,
which disagrees with the Eastern rule for exactly one hour a day
(06:00–06:59 ET) — a live writer/reader split until 2026
(PRODUCTION_READINESS item 4).

Pipelines should not call this directly for batch work: the trigger endpoint
computes the batch's date once and hands it to every pipeline in the batch
(`PipelineContext.nba_date` / `ctx.game_date()`), so a batch straddling the
cutoff cannot write half its rows under one date and half under the next.

The second rule here is ESPN's **fantasy day**, which turns at **3 AM Eastern**
(midnight Pacific): the day a lineup, a pickup or a scoring period belongs to.
It is a different clock from the game date on purpose, and the two disagree
from 3 to 6 AM ET every night. The backend moved to 3 AM on 2026-10-22 while
data-platform's copy of the rule still turned at 2 AM; one definition here
keeps that from happening again.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

import pytz

EASTERN = pytz.timezone("US/Eastern")

# Before this hour (Eastern) we are still on the previous night's game date.
DAY_ROLLOVER_HOUR_ET = 6


def nba_date_et(now: datetime | None = None) -> date:
    """The NBA game date for a moment in time, on the 6 AM ET rule.

    `now` may be in any timezone (it is converted) or naive (read as Eastern).
    Defaults to the current time.
    """
    now_et = _eastern(now)
    if now_et.hour < DAY_ROLLOVER_HOUR_ET:
        return (now_et - timedelta(days=1)).date()
    return now_et.date()


def _eastern(now: datetime | None) -> datetime:
    """`now` in Eastern: converted when aware, read as Eastern when naive, the clock when None."""
    if now is None:
        return datetime.now(EASTERN)
    if now.tzinfo is None:
        return EASTERN.localize(now)
    return now.astimezone(EASTERN)


# ---- the ESPN fantasy day ----------------------------------------------------

# ESPN's fantasy day turns at this Eastern wall-clock time (midnight Pacific):
# its `latestScoringPeriod` advances then.
FANTASY_DAY_ROLLOVER_ET = time(3)


def fantasy_day(now: datetime | None = None) -> date:
    """ESPN's fantasy day at `now`: before 3 AM ET it is still the previous day.

    `now` may be in any timezone (it is converted) or naive (read as Eastern,
    as `nba_date_et` reads it). Defaults to the current time.

    Do not collapse this onto `nba_date_et`. That is the NBA *game*-date rule
    (6 AM ET); this is ESPN's *fantasy*-day rule (3 AM ET). Conflating them is
    not hypothetical: it dropped a full day off the backend's live matchup
    scores whenever ESPN's batch ran late.
    """
    now_et = _eastern(now)
    if now_et.time() < FANTASY_DAY_ROLLOVER_ET:
        return (now_et - timedelta(days=1)).date()
    return now_et.date()


def fantasy_day_start(day: date) -> datetime:
    """When fantasy day `day` begins (3 AM ET on it), as an aware UTC datetime.

    The day ends when the next one begins: `fantasy_day_start(day + 1 day)`.
    3 AM ET exists and is unambiguous on both DST change days (the clocks move
    at 2 AM), so this is always one instant.
    """
    return EASTERN.localize(datetime.combine(day, FANTASY_DAY_ROLLOVER_ET)).astimezone(timezone.utc)

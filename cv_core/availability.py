"""
What an availability verdict says about the chance a player plays.

nba.player_availability holds one verdict per player per date, written by the
data platform's availability pipeline: out, doubtful, questionable,
day_to_day, probable, available or unknown. Day-to-day is ESPN's word for a
player somewhere between out and playing (`cv_core.espn_vocab.ESPN_INJURY_STATUSES`);
the pipeline sharpens it to doubtful, questionable, probable or out when the
news names his status for the game, and keeps it otherwise.

The live projection prices every game a player has left as his line in it
times the chance he plays it, and that chance is read off how many games he
has just missed. A verdict that has not been settled by a box score yet is
the newest word on his next game, so it caps that game's chance:

    chance = min(the projection's chance, NEXT_GAME_CHANCE[verdict])

Out is nothing. Doubtful and questionable are set close to out on purpose: a
pickup, a stream or a start spent on a player who may sit is the costly
mistake, and a player who is cleared drops the tag before his game.
Day-to-day, with nothing more specific said, is an even guess. Probable
barely moves him. Available and unknown add nothing to what the projection
already knows.

Which game a verdict speaks for (`verdict_game`): the first game his team
plays on or after the verdict's own date, and never one already behind the
day being priced. A verdict dated on a day his team is off is about the
game after it.

Pure: no database and no clock. The backend reads the verdicts at the moment
it prices (`services.live_price_service`), so a downgrade made in the
afternoon counts in a decision made that evening.
"""

from __future__ import annotations

from bisect import bisect_left
from datetime import date
from typing import Mapping, Optional, Sequence

# Every verdict the availability pipeline writes
VERDICTS: tuple[str, ...] = ("out", "doubtful", "questionable", "day_to_day", "probable", "available", "unknown")

# The most a verdict lets the chance of his next game be. Verdicts not named
# here (available, unknown) leave the projection's chance as it is.
NEXT_GAME_CHANCE: Mapping[str, float] = {
    "out": 0.0,
    "doubtful": 0.05,
    "questionable": 0.15,
    "day_to_day": 0.5,
    "probable": 0.9,
}


def chance_cap(verdict: Optional[str]) -> Optional[float]:
    """The most `verdict` lets the chance of his next game be; None when it sets no limit."""
    return NEXT_GAME_CHANCE.get((verdict or "").strip().lower())


def capped(chance: float, verdict: Optional[str]) -> float:
    """`chance` under the limit `verdict` sets on it."""
    cap = chance_cap(verdict)
    return chance if cap is None else min(chance, cap)


def verdict_game(verdict_date: date, game_days: Sequence[date], today: date) -> Optional[date]:
    """The game a verdict dated `verdict_date` speaks for: the first of `game_days` (his
    team's, in order) on or after both that date and `today`. None when none is left."""
    i = bisect_left(game_days, max(verdict_date, today))
    return game_days[i] if i < len(game_days) else None


def game_caps(verdicts: Sequence[tuple[date, str]], game_days: Sequence[date], today: date) -> dict[date, float]:
    """The limit each of his games is under, from his standing verdicts ((date, verdict)
    pairs): each verdict caps the game it speaks for, and where two speak for the same game
    the later-dated one stands. Games no verdict limits are left out."""
    by_game: dict[date, tuple[date, str]] = {}
    for when, verdict in verdicts:
        game = verdict_game(when, game_days, today)
        if game is None:
            continue
        held = by_game.get(game)
        if held is None or when >= held[0]:
            by_game[game] = (when, verdict)
    out: dict[date, float] = {}
    for game, (_when, verdict) in by_game.items():
        cap = chance_cap(verdict)
        if cap is not None:
            out[game] = cap
    return out

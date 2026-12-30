"""What a league pays, read off ESPN's scoring items into a sport's own stats."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from cv_core.sports.base import Sport


@dataclass
class Points:
    """A points league's scoring in the sport's stat keys."""

    weights: dict[str, float] = field(default_factory=dict)
    #: position -> stat -> points, for the stats a league pays that position differently for.
    position_weights: dict[str, dict[str, float]] = field(default_factory=dict)
    #: ESPN's stat ids nothing here prices.
    unsupported: list[int] = field(default_factory=list)
    #: The positions a sport that doesn't pay by position was asked to: basketball's overrides.
    ignored: list[str] = field(default_factory=list)


def read_points(sport: Sport, items: Iterable[Mapping[str, Any]]) -> Points:
    """ESPN's `scoringItems` as points per stat.

    An item pays every position its `points`, and one it names in `pointsOverrides` that much instead.
    Several items can pay for one stat (a field goal, and one from 40 yards), so they add up. A rate
    can't carry points and is passed over; so is an item worth nothing to anybody.
    """
    out = Points()
    paid: list[tuple[str, float, dict[str, float]]] = []        # (stat, everybody's, position -> its own)
    for item in items or ():
        stat_id = item.get("statId")
        parts = sport.espn_stats.get(int(stat_id)) if stat_id is not None else None
        points = float(item.get("points") or 0)
        overrides = {p: float(v or 0) for p, v in _by_position(sport, item.get("pointsOverrides")).items()}
        if parts is None:
            if stat_id is not None and (points or any(overrides.values())):
                out.unsupported.append(int(stat_id))
            continue
        for stat, share in parts:
            if sport.stats[stat].is_rate:
                continue
            own = {p: v * share for p, v in overrides.items()} if sport.pays_by_position else {}
            if overrides and not sport.pays_by_position:
                out.ignored.append(stat)
            paid.append((stat, points * share, own))
    for stat, everybody, _ in paid:
        out.weights[stat] = out.weights.get(stat, 0.0) + everybody
    for position in {p for _, _, own in paid for p in own}:
        # a position's own weight stands in place of the league's, so it carries every item's part of the stat
        mine = {stat for stat, _, own in paid if position in own}
        out.position_weights[position] = {
            stat: _tidy(sum(own.get(position, everybody) for s, everybody, own in paid if s == stat))
            for stat in sorted(mine)
        }
    out.weights = {stat: _tidy(w) for stat, w in out.weights.items()}
    return out


def _by_position(sport: Sport, overrides: Mapping[str, Any] | None) -> dict[str, Any]:
    """`pointsOverrides` by the position's name; ESPN keys it by defaultPositionId."""
    named = ((sport.position(int(i)), v) for i, v in (overrides or {}).items())
    return {name: v for name, v in named if name is not None}


def _tidy(x: float) -> float:
    """Without the dust of adding shares up: 6 x 0.45 + 6 x 0.55 is 6."""
    return round(x, 6)

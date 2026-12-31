"""The sports as plain data, for the code that isn't Python.

    python -m cv_core.sports > ../features/sport/sports.json

The features service compiles that file in, and the backend hands the same table to its clients, so a
slot is named in one place.
"""

from __future__ import annotations

from typing import Any

from cv_core.sports import SPORTS, Sport


def table_of(sport: Sport) -> dict[str, Any]:
    return {
        "key": sport.key,
        "name": sport.name,
        "league": sport.league,
        "lineup_period": sport.lineup_period,
        "flex_slot": sport.flex_slot,
        "player_kinds": list(sport.player_kinds),
        "slots": [{"id": s.id, "name": s.name, "kind": s.kind} | ({"player": s.player} if s.player else {})
                  for s in sport.slots],
        "positions": list(dict.fromkeys(sport.positions.values())),
        "stats": [
            {"key": d.key, "label": d.label, "higher_is_better": d.higher_is_better, "is_rate": d.is_rate}
            for d in sport.stats.values()
        ],
    }


def table() -> dict[str, dict[str, Any]]:
    return {key: table_of(sport) for key, sport in SPORTS.items()}

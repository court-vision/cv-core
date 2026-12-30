"""
A league's scoring as plain data: the format its matchups are scored in, its
points weights and its categories.

This is the reader both services need: the backend wraps it in its scoring
strategies (`services/scoring/resolver.py`), and the data platform sends it to
the features service with the move ledger. It is pure and reads the scoring
fields off anything that carries them: a `usr.leagues` row, the backend's
`LeagueDetail`, or a `SimpleNamespace` a pipeline built from a SQL row. The
fields read are `scoring_type`, `categories`, `point_weights`,
`category_win_mode` and `settings_synced_at`.

The rules, as the backend has always resolved them:

- No league: points, on `DEFAULT_POINT_WEIGHTS`, not synced. A league that has no weights yet is on its
  sport's (`cv_core.sports`).
- A category league (`scoring_type == "categories"` with categories), synced or
  not: its categories, won `category_win_mode` (default `each_category`); its
  points proxy is its sport's default weights. Stored categories only ever come from a
  sync, so the backend never gated on `settings_synced_at` here.
- Roto is a category league scored as season-long standings. Only a caller
  that can show one passes `roto=True` (the draft room); it then resolves to
  categories with `win_mode == "roto"`, else it falls through to points.
- Anything else: points, on the league's own weights when it has any.
- A team's `preview` ("categories" or "points") renders it in that format
  regardless; "categories" on a points league is its sport's standard ones
  (basketball's 9-cat), and says nothing where the sport isn't played on categories.

A category's key means a stat of its own sport ("h" is nothing in basketball), so
a `CategorySpec` carries the sport's key and looks its stat up there.

`settings_synced` says whether the answer can be trusted as the league's own
scoring: false with no league or no sync yet. A preview is always true, because
the user chose that format, so nothing is waiting on a sync (the backend's
desks read it that way).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

from cv_core.scoring_vocab import DEFAULT_POINT_WEIGHTS, Ratio, StatDef
from cv_core.sports import NBA, Sport, get_sport, sport_of

EACH_CATEGORY = "each_category"


@dataclass(frozen=True)
class CategorySpec:
    """One scored category."""

    key: str
    label: str
    higher_is_better: bool = True
    is_rate: bool = False
    #: Whose stats the key is one of.
    sport: str = NBA.key

    @classmethod
    def from_json(cls, d: Mapping[str, Any], sport: Sport = NBA) -> "CategorySpec":
        stat = sport.stats.get(d["key"])
        return cls(
            key=d["key"],
            label=d.get("label") or (stat.label if stat else d["key"].upper()),
            higher_is_better=bool(d.get("higher_is_better", True)),
            is_rate=bool(d.get("is_rate", False)),
            sport=sport.key,
        )

    @classmethod
    def for_key(cls, key: str, higher_is_better: bool | None = None, sport: Sport = NBA) -> "CategorySpec":
        d = sport.stats[key]
        return cls(
            key=key,
            label=d.label,
            higher_is_better=d.higher_is_better if higher_is_better is None else higher_is_better,
            is_rate=d.is_rate,
            sport=sport.key,
        )

    @property
    def stat(self) -> Optional[StatDef]:
        """The stat it counts; None for one its sport doesn't have."""
        return get_sport(self.sport).stats.get(self.key)

    @property
    def ratios(self) -> tuple[Ratio, ...]:
        """What a rate category is worked out from: one ratio, or the two that add up to OPS. None for
        a counting one."""
        d = self.stat
        return d.ratios(get_sport(self.sport).stats) if self.is_rate and d is not None else ()

    @property
    def numerator(self) -> Optional[str]:
        """The makes of a rate category (None for a counting one)."""
        return self.ratios[0].numerator if self.ratios else None

    @property
    def denominator(self) -> Optional[str]:
        """The attempts of a rate category (None for a counting one)."""
        return self.ratios[0].denominator if self.ratios else None

    def to_json(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "higher_is_better": self.higher_is_better,
            "is_rate": self.is_rate,
        }


@dataclass(frozen=True)
class LeagueScoring:
    """What a league's scoring computes."""

    format: str                                         # points | categories
    settings_synced: bool
    point_weights: dict[str, float]                     # the league's for points leagues; the default otherwise
    categories: Optional[tuple[CategorySpec, ...]] = None
    win_mode: Optional[str] = None                      # each_category | most_categories | roto
    # position -> stat -> points, where a position is paid its own (football's defenses)
    position_weights: dict[str, dict[str, float]] = field(default_factory=dict)

    @property
    def is_categories(self) -> bool:
        return self.format == "categories"


def default_categories(sport: Sport = NBA) -> tuple[CategorySpec, ...]:
    """A sport's standard categories, in display order: basketball's 9-cat."""
    return tuple(CategorySpec.for_key(k, sport=sport) for k in sport.default_categories)


def as_json(category: Any) -> Mapping[str, Any]:
    """A stored category as a plain mapping: a JSONB dict as it is, a pydantic model dumped."""
    return category if isinstance(category, Mapping) else category.model_dump()


def league_categories(league: Any, roto: bool = False) -> Optional[tuple[tuple[CategorySpec, ...], str]]:
    """The league's own categories and how a matchup is won, when it is a category league
    (roto only with `roto=True`); else None."""
    accepted = ("categories", "roto") if roto else ("categories",)
    if league is not None and getattr(league, "scoring_type", None) in accepted and getattr(league, "categories", None):
        cats = tuple(CategorySpec.from_json(as_json(c), sport_of(league)) for c in league.categories)
        mode = "roto" if league.scoring_type == "roto" else (getattr(league, "category_win_mode", None) or EACH_CATEGORY)
        return cats, mode
    return None


def league_weights(league: Any) -> dict[str, float]:
    """The league's points weights, else its sport's default."""
    weights = getattr(league, "point_weights", None) if league is not None else None
    if weights:
        return dict(weights)
    return dict(sport_of(league).default_weights)


def league_position_weights(league: Any) -> dict[str, dict[str, float]]:
    """What the league pays one position in place of `league_weights`; its sport's default until its
    own scoring is known."""
    if getattr(league, "point_weights", None):
        own = getattr(league, "position_weights", None) or {}
    else:
        own = sport_of(league).default_position_weights
    return {position: dict(weights) for position, weights in own.items()}


def _points(league: Any, synced: bool) -> "LeagueScoring":
    return LeagueScoring("points", synced, league_weights(league), position_weights=league_position_weights(league))


def resolve_league_scoring(league: Any, preview: Optional[str] = None, roto: bool = False) -> LeagueScoring:
    """The league's scoring, or the team's `preview` override (module docstring)."""
    synced = league is not None and getattr(league, "settings_synced_at", None) is not None

    if preview == "categories" and sport_of(league).has_categories:
        own = league_categories(league, roto)
        cats, mode = own if own is not None else (default_categories(sport_of(league)), EACH_CATEGORY)
        return LeagueScoring("categories", True, league_weights(league), cats, mode)
    if preview == "points":
        return _points(league, True)

    if league is None:
        return LeagueScoring("points", False, dict(DEFAULT_POINT_WEIGHTS))

    own = league_categories(league, roto)
    if own is not None:
        cats, mode = own
        return LeagueScoring("categories", synced, dict(sport_of(league).default_weights), cats, mode)
    return _points(league, synced)

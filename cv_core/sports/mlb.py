"""Baseball.

A lineup is set for a day, as in basketball, and ESPN counts the days from opening night. Two things are
its own. A team can play twice in a day, which is still one lineup. And there are two kinds of player: a
hitter's line and a pitcher's hold different stats, so both kinds strike out and walk batters under names
of their own here (`so` and `bb` are the hitter's, `k` and `p_bb` the pitcher's), as ESPN has them.

A season is named by its year, which is ESPN's seasonId too. A player's id is ESPN's, and one who hits and
pitches is one player: what he does at bat counts in a hitter's slot, and what he does on the mound in a
pitcher's.

**Innings are counted in outs**, as ESPN counts them: a rate per nine innings is per 27 outs.
"""

from __future__ import annotations

from datetime import date

from cv_core.scoring_vocab import StatDef
from cv_core.season_calendar import Calendar
from cv_core.sports.base import Slot, Sport

HITTER, PITCHER = "hitter", "pitcher"

_HITTING = ((0, "C"), (1, "1B"), (2, "2B"), (3, "3B"), (4, "SS"), (6, "2B/SS"), (7, "1B/3B"), (19, "IF"), (5, "OF"),
            (8, "LF"), (9, "CF"), (10, "RF"), (11, "DH"), (12, "UTIL"))
_PITCHING = ((14, "SP"), (15, "RP"), (13, "P"))
_SLOTS = (
    *(Slot(i, name, player=HITTER) for i, name in _HITTING),
    *(Slot(i, name, player=PITCHER) for i, name in _PITCHING),
    Slot(16, "BE", "bench"),
    Slot(17, "IR", "ir"),
)

# ESPN's defaultPositionId. Not the slot ids: a catcher is position 2 and starts in slot 0.
_POSITIONS = {1: "SP", 2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "LF", 8: "CF", 9: "RF", 10: "DH", 11: "RP"}

_PRO_TEAMS = {
    0: "FA", 1: "BAL", 2: "BOS", 3: "LAA", 4: "CHW", 5: "CLE", 6: "DET", 7: "KC", 8: "MIL", 9: "MIN", 10: "NYY",
    11: "ATH", 12: "SEA", 13: "TEX", 14: "TOR", 15: "ATL", 16: "CHC", 17: "CIN", 18: "HOU", 19: "LAD", 20: "WSH",
    21: "NYM", 22: "PHI", 23: "PIT", 24: "STL", 25: "SD", 26: "SF", 27: "COL", 28: "MIA", 29: "ARI", 30: "TB",
}

_HITTERS = (
    StatDef("g", "G", espn_id=81),
    StatDef("ab", "AB", espn_id=0),
    StatDef("pa", "PA", espn_id=16),
    StatDef("h", "H", espn_id=1),
    StatDef("1b", "1B", espn_id=7),
    StatDef("2b", "2B", espn_id=3),
    StatDef("3b", "3B", espn_id=4),
    StatDef("hr", "HR", espn_id=5),
    StatDef("xbh", "XBH", espn_id=6),
    StatDef("tb", "TB", espn_id=8),
    StatDef("r", "R", espn_id=20),
    StatDef("rbi", "RBI", espn_id=21),
    StatDef("bb", "BB", espn_id=10),
    StatDef("ibb", "IBB", espn_id=11),
    StatDef("hbp", "HBP", espn_id=12),
    StatDef("so", "SO", higher_is_better=False, espn_id=27),
    StatDef("sb", "SB", espn_id=23),
    StatDef("cs", "CS", higher_is_better=False, espn_id=24),
    StatDef("nsb", "SB-CS", espn_id=25),
    StatDef("sf", "SF", espn_id=13),
    StatDef("sh", "SH", espn_id=14),
    StatDef("sac", "SAC", espn_id=15),
    StatDef("gdp", "GDP", higher_is_better=False, espn_id=26),
    StatDef("gshr", "GSHR", espn_id=31),
    StatDef("cyc", "CYC", espn_id=30),
    StatDef("on_base", "TIMES ON BASE"),
    StatDef("on_base_pa", "OBP PA"),
    StatDef("avg", "AVG", is_rate=True, numerator="h", denominator="ab", espn_id=2),
    StatDef("obp", "OBP", is_rate=True, numerator="on_base", denominator="on_base_pa", espn_id=17),
    StatDef("slg", "SLG", is_rate=True, numerator="tb", denominator="ab", espn_id=9),
    StatDef("ops", "OPS", is_rate=True, sum_of=("obp", "slg"), espn_id=18),
)
_PITCHERS = (
    StatDef("p_g", "APP", espn_id=32),
    StatDef("gs", "GS", espn_id=33),
    StatDef("outs", "OUTS", espn_id=34),
    StatDef("tbf", "BF", espn_id=35),
    StatDef("pitches", "PITCHES", espn_id=36),
    StatDef("k", "K", espn_id=48),
    StatDef("p_h", "HA", higher_is_better=False, espn_id=37),
    StatDef("p_bb", "BBA", higher_is_better=False, espn_id=39),
    StatDef("p_ibb", "IBBA", higher_is_better=False, espn_id=40),
    StatDef("p_hbp", "HB", higher_is_better=False, espn_id=42),
    StatDef("p_r", "RA", higher_is_better=False, espn_id=44),
    StatDef("er", "ER", higher_is_better=False, espn_id=45),
    StatDef("p_hr", "HRA", higher_is_better=False, espn_id=46),
    StatDef("wp", "WP", higher_is_better=False, espn_id=50),
    StatDef("balk", "BLK", higher_is_better=False, espn_id=51),
    StatDef("pko", "PKO", espn_id=52),
    StatDef("w", "W", espn_id=53),
    StatDef("l", "L", higher_is_better=False, espn_id=54),
    StatDef("svo", "SVO", espn_id=56),
    StatDef("sv", "SV", espn_id=57),
    StatDef("bs", "BS", higher_is_better=False, espn_id=58),
    StatDef("hld", "HD", espn_id=60),
    StatDef("svhd", "SVHD", espn_id=83),
    StatDef("cg", "CG", espn_id=62),
    StatDef("qs", "QS", espn_id=63),
    StatDef("nh", "NH", espn_id=65),
    StatDef("pg", "PG", espn_id=66),
    StatDef("p_on_base", "BASERUNNERS", higher_is_better=False),
    StatDef("p_wh", "WALKS + HITS", higher_is_better=False),
    StatDef("decisions", "DEC"),
    StatDef("era", "ERA", higher_is_better=False, is_rate=True, numerator="er", denominator="outs", per=27.0, espn_id=47),
    StatDef("whip", "WHIP", higher_is_better=False, is_rate=True, numerator="p_wh", denominator="outs", per=3.0,
            espn_id=41),
    StatDef("k9", "K/9", is_rate=True, numerator="k", denominator="outs", per=27.0, espn_id=49),
    StatDef("kbb", "K/BB", is_rate=True, numerator="k", denominator="p_bb", espn_id=82),
    StatDef("p_obp", "OOBP", higher_is_better=False, is_rate=True, numerator="p_on_base", denominator="tbf", espn_id=43),
    StatDef("wpct", "WPCT", is_rate=True, numerator="w", denominator="decisions", espn_id=55),
    StatDef("svpct", "SV%", is_rate=True, numerator="sv", denominator="svo", espn_id=59),
)
_STATS = _HITTERS + _PITCHERS
STATS: dict[str, StatDef] = {d.key: d for d in _STATS}

# What a league can count that we have no number for: some of a hitter's, fielding, and his team's games won
_UNREAD = {
    19: "runs created", 28: "pitches seen", 29: "pitches per plate appearance", 38: "opponents' batting average",
    67: "total chances", 68: "putouts", 69: "assists", 70: "outfield assists", 71: "fielding percentage", 72: "errors",
    73: "double plays turned", 74: "games won as a hitter", 75: "games lost as a hitter", 76: "games won as a pitcher",
    77: "games lost as a pitcher",
}

# The counts a rate is worked out from that ESPN has no stat for, and those it leaves out of a team's score
# and sends only the parts of. An id said twice counts twice: a double is two bases.
_LINE_PARTS = {
    "tb": (1, 3, 4, 4, 5, 5, 5),
    "on_base": (1, 10, 12),
    "on_base_pa": (0, 10, 12, 13),
    "p_on_base": (37, 39, 42),
    "p_wh": (37, 39),
    "decisions": (53, 54),
    "svo": (57, 58),
}

# ESPN's own defaults for a new league, as `leaguedefaults/2` and `leaguedefaults/3` answer them.
DEFAULT_WEIGHTS: dict[str, float] = {
    "tb": 1.0, "r": 1.0, "rbi": 1.0, "bb": 1.0, "so": -1.0, "sb": 1.0,
    "outs": 1.0, "k": 1.0, "p_h": -1.0, "p_bb": -1.0, "er": -2.0, "w": 2.0, "l": -2.0, "sv": 5.0, "hld": 2.0,
}
DEFAULT_CATEGORIES = ("r", "hr", "rbi", "sb", "avg", "k", "w", "sv", "hld", "era", "whip")


def calendar_for(season: str) -> Calendar:
    return Calendar(season=season, prefix="mlb-", file_key=season, espn_year=int(season))


MLB = Sport(
    key="mlb",
    name="Baseball",
    league="MLB",
    espn_game="flb",
    lineup_period="day",
    slots=_SLOTS,
    flex_slot="UTIL",
    positions=_POSITIONS,
    pro_teams=_PRO_TEAMS,
    stats=STATS,
    espn_stats={d.espn_id: ((d.key, 1.0),) for d in _STATS if d.espn_id is not None},
    espn_line_parts=_LINE_PARTS,
    default_weights=DEFAULT_WEIGHTS,
    season_on=lambda day: str(day.year),
    season_of_year=str,
    calendar_for=calendar_for,
    usual_lineup={"C": 1, "1B": 1, "2B": 1, "3B": 1, "SS": 1, "OF": 3, "UTIL": 1, "P": 7, "BE": 3, "IR": 3},
    player_kinds=(HITTER, PITCHER),
    stats_of_kind={HITTER: frozenset(d.key for d in _HITTERS), PITCHER: frozenset(d.key for d in _PITCHERS)},
    unread_stats=_UNREAD,
    default_categories=DEFAULT_CATEGORIES,
)

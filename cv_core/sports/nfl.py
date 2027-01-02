"""Football.

A lineup covers a week. ESPN's scoring period is that week, and here it is filed under the Tuesday it
opens on, so a football week is one lineup day wherever basketball has a day.

A season is named by the year it starts in, which is ESPN's seasonId too: "2026" runs into February
2027. A player's id is ESPN's (a defense's is `defense_id`), and a team's code is ESPN's own.

**Stats.** The keys are what a player's line holds, by position, and beside them the things a league
pays for that are chances of a line rather than counts in it: the 100-yard game, the points a defense
allows. ESPN has a stat id for every way a league can pay ("every 25 passing yards", "field goals of 40
to 49 yards attempted"), and each is given in terms of these. A few can only be near: a touchdown of
40 yards or more is a share of touchdowns, and a missed field goal's distance a share of the misses.
"""

from __future__ import annotations

from datetime import date

from cv_core.scoring_vocab import StatDef
from cv_core.season_calendar import Calendar, WeeklyCalendar
from cv_core.sports.base import Slot, Sport

DEFENSE = "D/ST"

_SLOTS = (
    Slot(0, "QB"),
    Slot(1, "TQB"),
    Slot(2, "RB"),
    Slot(4, "WR"),
    Slot(6, "TE"),
    Slot(3, "RB/WR"),
    Slot(5, "WR/TE"),
    Slot(23, "FLEX"),
    Slot(7, "OP"),
    Slot(8, "DT"),
    Slot(9, "DE"),
    Slot(10, "LB"),
    Slot(11, "DL"),
    Slot(12, "CB"),
    Slot(13, "S"),
    Slot(14, "DB"),
    Slot(15, "DP"),
    Slot(16, DEFENSE),
    Slot(17, "K"),
    Slot(18, "P"),
    Slot(19, "HC"),
    Slot(20, "BE", "bench"),
    Slot(21, "IR", "ir"),
    Slot(22, "", "other"),
    Slot(24, "ER", "other"),
    Slot(25, "Rookie", "other"),
)

# ESPN's defaultPositionId. Not the slot ids: a tight end is position 4 and starts in slot 6.
_POSITIONS = {
    1: "QB", 2: "RB", 3: "WR", 4: "TE", 5: "K", 7: "P", 9: "DT", 10: "DE", 11: "LB", 12: "CB", 13: "S",
    14: "HC", 15: "TQB", 16: DEFENSE,
}

_PRO_TEAMS = {
    0: "FA", 1: "ATL", 2: "BUF", 3: "CHI", 4: "CIN", 5: "CLE", 6: "DAL", 7: "DEN", 8: "DET", 9: "GB", 10: "TEN",
    11: "IND", 12: "KC", 13: "LV", 14: "LAR", 15: "MIA", 16: "MIN", 17: "NE", 18: "NO", 19: "NYG", 20: "NYJ",
    21: "PHI", 22: "ARI", 23: "PIT", 24: "LAC", 25: "SF", 26: "SEA", 27: "TB", 28: "WSH", 29: "CAR", 30: "JAX",
    33: "BAL", 34: "HOU",
}

_STATS = (
    # passing
    StatDef("pass_att", "ATT", espn_id=0),
    StatDef("pass_cmp", "CMP", espn_id=1),
    StatDef("pass_yds", "PASS YDS", espn_id=3),
    StatDef("pass_td", "PASS TD", espn_id=4),
    StatDef("pass_2pt", "PASS 2PT", espn_id=19),
    StatDef("pass_int", "INT", higher_is_better=False, espn_id=20),
    StatDef("sacked", "SCK", higher_is_better=False, espn_id=64),
    StatDef("pass_300", "300 YD PASS", espn_id=17),
    StatDef("pass_400", "400 YD PASS", espn_id=18),
    # rushing
    StatDef("rush_att", "CAR", espn_id=23),
    StatDef("rush_yds", "RUSH YDS", espn_id=24),
    StatDef("rush_td", "RUSH TD", espn_id=25),
    StatDef("rush_2pt", "RUSH 2PT", espn_id=26),
    StatDef("rush_100", "100 YD RUSH", espn_id=37),
    StatDef("rush_200", "200 YD RUSH", espn_id=38),
    # receiving
    StatDef("rec", "REC", espn_id=53),
    StatDef("rec_yds", "REC YDS", espn_id=42),
    StatDef("rec_td", "REC TD", espn_id=43),
    StatDef("rec_2pt", "REC 2PT", espn_id=44),
    StatDef("targets", "TGT", espn_id=58),
    StatDef("rec_100", "100 YD REC", espn_id=56),
    StatDef("rec_200", "200 YD REC", espn_id=57),
    # the ball on the ground, and returns
    StatDef("fum_lost", "FUM", higher_is_better=False, espn_id=72),
    StatDef("fum_td", "FUM TD", espn_id=63),
    StatDef("ret_td", "RET TD"),
    StatDef("ret_yds", "RET YDS"),
    # kicking
    StatDef("fg_0_39", "FG 0-39", espn_id=80),
    StatDef("fg_40_49", "FG 40-49", espn_id=77),
    StatDef("fg_50", "FG 50+", espn_id=74),
    StatDef("fg_miss", "FG MISS", higher_is_better=False, espn_id=85),
    StatDef("pat", "XP", espn_id=86),
    StatDef("pat_miss", "XP MISS", higher_is_better=False, espn_id=88),
    # defense and special teams
    StatDef("def_sack", "SACK", espn_id=99),
    StatDef("def_int", "INT", espn_id=95),
    StatDef("def_fum_rec", "FR", espn_id=96),
    StatDef("def_ff", "FF", espn_id=106),
    StatDef("def_block", "BLK", espn_id=97),
    StatDef("def_safety", "SFTY", espn_id=98),
    StatDef("def_td", "DEF TD"),
    StatDef("pts_allowed", "PA", higher_is_better=False, espn_id=120),
    StatDef("yds_allowed", "YA", higher_is_better=False, espn_id=127),
    StatDef("pa_0", "0 PA", espn_id=89),
    StatDef("pa_1_6", "1-6 PA", espn_id=90),
    StatDef("pa_7_13", "7-13 PA", espn_id=91),
    StatDef("pa_14_17", "14-17 PA", espn_id=92),
    StatDef("pa_18_21", "18-21 PA", espn_id=121),
    StatDef("pa_22_27", "22-27 PA", espn_id=122),
    StatDef("pa_28_34", "28-34 PA", espn_id=123),
    StatDef("pa_35_45", "35-45 PA", espn_id=124),
    StatDef("pa_46", "46+ PA", espn_id=125),
    StatDef("ya_0_99", "0-99 YA", espn_id=128),
    StatDef("ya_100_199", "100-199 YA", espn_id=129),
    StatDef("ya_200_299", "200-299 YA", espn_id=130),
    StatDef("ya_300_349", "300-349 YA", espn_id=131),
    StatDef("ya_350_399", "350-399 YA", espn_id=132),
    StatDef("ya_400_449", "400-449 YA", espn_id=133),
    StatDef("ya_450_499", "450-499 YA", espn_id=134),
    StatDef("ya_500_549", "500-549 YA", espn_id=135),
    StatDef("ya_550", "550+ YA", espn_id=136),
)
STATS: dict[str, StatDef] = {d.key: d for d in _STATS}

_MADE = (("fg_0_39", 1.0), ("fg_40_49", 1.0), ("fg_50", 1.0))
# The share of touchdowns that go 40 yards or more, and 50; the share of missed field goals by distance; and
# of made ones past 50, how many are past 60. Rounded from recent seasons; close is enough for what they pay.
_TD_40, _TD_50, _RUSH_TD_40, _RUSH_TD_50 = 0.12, 0.08, 0.07, 0.05
_MISS_0_39, _MISS_40_49, _MISS_50, _MISS_60 = 0.20, 0.35, 0.38, 0.07
_FG_60 = 0.07

# What each of ESPN's stat ids pays for. The ones a key names outright come from `STATS`.
_ESPN_STATS: dict[int, tuple[tuple[str, float], ...]] = {
    **{d.espn_id: ((d.key, 1.0),) for d in _STATS if d.espn_id is not None},
    2: (("pass_att", 1.0), ("pass_cmp", -1.0)),                                     # incompletions
    **{i: (("pass_yds", 1 / n),) for i, n in zip(range(5, 11), (5, 10, 20, 25, 50, 100))},
    11: (("pass_cmp", 1 / 5),),
    12: (("pass_cmp", 1 / 10),),
    13: (("pass_att", 1 / 5), ("pass_cmp", -1 / 5)),
    14: (("pass_att", 1 / 10), ("pass_cmp", -1 / 10)),
    15: (("pass_td", _TD_40),),
    16: (("pass_td", _TD_50),),
    22: (("pass_yds", 1.0),),
    **{i: (("rush_yds", 1 / n),) for i, n in zip(range(27, 33), (5, 10, 20, 25, 50, 100))},
    33: (("rush_att", 1 / 5),),
    34: (("rush_att", 1 / 10),),
    35: (("rush_td", _RUSH_TD_40),),
    36: (("rush_td", _RUSH_TD_50),),
    40: (("rush_yds", 1.0),),
    41: (("rec", 1.0),),
    45: (("rec_td", _TD_40),),
    46: (("rec_td", _TD_50),),
    **{i: (("rec_yds", 1 / n),) for i, n in zip(range(47, 53), (5, 10, 20, 25, 50, 100))},
    54: (("rec", 1 / 5),),
    55: (("rec", 1 / 10),),
    61: (("rec_yds", 1.0),),
    62: (("pass_2pt", 1.0), ("rush_2pt", 1.0), ("rec_2pt", 1.0)),
    68: (("fum_lost", 2.0),),                                                       # about half are lost
    73: (("pass_int", 1.0), ("fum_lost", 1.0)),
    76: (("fg_miss", _MISS_50 + _MISS_60),),
    78: (("fg_40_49", 1.0), ("fg_miss", _MISS_40_49)),
    79: (("fg_miss", _MISS_40_49),),
    81: (("fg_0_39", 1.0), ("fg_miss", _MISS_0_39)),
    82: (("fg_miss", _MISS_0_39),),
    83: _MADE,
    84: (*_MADE, ("fg_miss", 1.0)),
    87: (("pat", 1.0), ("pat_miss", 1.0)),
    198: (("fg_50", 1 - _FG_60),),
    200: (("fg_miss", _MISS_50),),
    201: (("fg_50", _FG_60),),
    203: (("fg_miss", _MISS_60),),
    214: (("fg_0_39", 29.0), ("fg_40_49", 44.5), ("fg_50", 53.5)),                   # a yard of a made field goal
    # Touchdowns that aren't the offense's. A returner scores his own; a defense's five kinds are one stat,
    # each by how often it is the one.
    93: (("def_td", 0.05),),
    101: (("ret_td", 0.5), ("def_td", 0.10)),
    102: (("ret_td", 0.5), ("def_td", 0.10)),
    103: (("def_td", 0.45),),
    104: (("def_td", 0.30),),
    94: (("def_td", 0.75),),
    114: (("ret_yds", 0.75),),
    115: (("ret_yds", 0.25),),
}

# A defense's touchdowns are five of ESPN's stats, and a returner's his own two.
_LINE_PARTS = {"def_td": (93, 103, 104), "ret_td": (101, 102), "ret_yds": (114, 115)}

# ESPN's own defaults for a new league (full PPR), as `leaguedefaults/3` answers them.
DEFAULT_WEIGHTS: dict[str, float] = {
    "pass_yds": 0.04, "pass_td": 4.0, "pass_2pt": 2.0, "pass_int": -2.0,
    "rush_yds": 0.1, "rush_td": 6.0, "rush_2pt": 2.0,
    "rec": 1.0, "rec_yds": 0.1, "rec_td": 6.0, "rec_2pt": 2.0,
    "fum_lost": -2.0, "fum_td": 6.0, "ret_td": 6.0,
    "fg_0_39": 3.0, "fg_40_49": 4.0, "fg_50": 5.07, "fg_miss": -1.0, "pat": 1.0,
}
DEFAULT_POSITION_WEIGHTS: dict[str, dict[str, float]] = {
    DEFENSE: {
        "def_sack": 1.0, "def_int": 2.0, "def_fum_rec": 2.0, "def_block": 2.0, "def_safety": 2.0, "def_td": 6.0,
        "pa_0": 5.0, "pa_1_6": 4.0, "pa_7_13": 3.0, "pa_14_17": 1.0, "pa_28_34": -1.0, "pa_35_45": -3.0, "pa_46": -5.0,
        "ya_0_99": 5.0, "ya_100_199": 3.0, "ya_200_299": 2.0, "ya_350_399": -1.0, "ya_400_449": -3.0,
        "ya_450_499": -5.0, "ya_500_549": -6.0, "ya_550": -7.0,
    },
}


def defense_id(pro_team_id: int) -> int:
    """ESPN's player id for a team's defense and special teams."""
    return -16000 - pro_team_id


def season_on(day: date) -> str:
    """The season a date is in: it opens in September, and ESPN is on the next one from March."""
    return str(day.year if day.month >= 3 else day.year - 1)


def calendar_for(season: str) -> Calendar:
    return WeeklyCalendar(season=season, prefix="nfl-", file_key=season, espn_year=int(season))


NFL = Sport(
    key="nfl",
    name="Football",
    league="NFL",
    espn_game="ffl",
    lineup_period="week",
    slots=_SLOTS,
    flex_slot="FLEX",
    positions=_POSITIONS,
    pro_teams=_PRO_TEAMS,
    stats=STATS,
    espn_stats=_ESPN_STATS,
    espn_line_parts=_LINE_PARTS,
    default_weights=DEFAULT_WEIGHTS,
    default_position_weights=DEFAULT_POSITION_WEIGHTS,
    season_on=season_on,
    season_of_year=str,
    calendar_for=calendar_for,
    usual_lineup={"QB": 1, "RB": 2, "WR": 2, "TE": 1, "FLEX": 1, "D/ST": 1, "K": 1, "BE": 7, "IR": 1},
    pays_by_position=True,
)

"""
ESPN's fantasy vocabulary: the ids, codes and statuses its payloads speak.

Both services used to carry their own copy (`utils/espn_helpers.py` in each,
plus hand copies of the slot ids, the team-code fixes, the injury sets and the
scoring types in about a dozen modules). They now read it from here.

- Lineup slots: ESPN's `lineupSlotId` space (0 PG ... 11 UT, 12 BE, 13 IR).
- Teams: `proTeamId` -> ESPN's abbreviation, and the fixes that turn ESPN's
  abbreviations into NBA tricodes (the `nba.teams` keys).
- Stats: the stat ids and the stat-split ids a player's `stats` entries carry.
- Injury statuses: the sets the lineup code reads, one map from ESPN's
  `injuryStatus` to an availability tier, and one from an injury report's
  status to ESPN's (`report_status`).
- Scoring types: `scoringSettings.scoringType` -> Court Vision's format.
- Whose team: a SWID's one spelling, and which team in a league payload is the
  user's.
- Two walkers for ESPN's deeply nested JSON.
"""

import re
from collections.abc import Iterable
from typing import Any

# ------------------------------------------ Lineup slots ------------------------------------------

# lineupSlotId <-> name, both ways in one map (the shape every caller already reads).
POSITION_MAP: dict[Any, Any] = {
    0: 'PG',
    1: 'SG',
    2: 'SF',
    3: 'PF',
    4: 'C',
    5: 'G',
    6: 'F',
    7: 'SG/SF',
    8: 'G/F',
    9: 'PF/C',
    10: 'F/C',
    11: 'UT',
    12: 'BE',
    13: 'IR',
    14: '',
    15: 'Rookie',
    # reverse
    'PG': 0,
    'SG': 1,
    'SF': 2,
    'PF': 3,
    'C': 4,
    'G': 5,
    'F': 6,
    'SG/SF': 7,
    'G/F': 8,
    'PF/C': 9,
    'F/C': 10,
    'UT': 11,
    'BE': 12,
    'IR': 13,
    'Rookie': 15,
}

ACTIVE_SLOT_IDS: frozenset[int] = frozenset(range(0, 12))   # 0 PG ... 11 UT: the slots that score
UTIL_SLOT_ID = 11
BENCH_SLOT_ID = 12
IR_SLOT_ID = 13

# ------------------------------------------ Teams ------------------------------------------

# proTeamId -> ESPN's abbreviation. ESPN spells Philadelphia and Phoenix PHL and PHO.
PRO_TEAM_MAP: dict[int, str] = {
    0: 'FA',
    1: 'ATL',
    2: 'BOS',
    3: 'NOP',
    4: 'CHI',
    5: 'CLE',
    6: 'DAL',
    7: 'DEN',
    8: 'DET',
    9: 'GSW',
    10: 'HOU',
    11: 'IND',
    12: 'LAC',
    13: 'LAL',
    14: 'MIA',
    15: 'MIL',
    16: 'MIN',
    17: 'BKN',
    18: 'NYK',
    19: 'ORL',
    20: 'PHL',
    21: 'PHO',
    22: 'POR',
    23: 'SAC',
    24: 'SAS',
    25: 'OKC',
    26: 'UTA',
    27: 'WAS',
    28: 'TOR',
    29: 'MEM',
    30: 'CHA',
}

# ESPN's fantasy API uses PHL/PHO where the NBA (and nba.teams) use PHI/PHX.
TEAM_ABBREV_CORRECTIONS: dict[str, str] = {"PHL": "PHI", "PHO": "PHX"}

# ESPN's site API (scores, injuries) uses short forms the fantasy API doesn't.
# Every other abbreviation it sends is already the NBA tricode.
ESPN_SITE_ABBREVS: dict[str, str] = {
    "GS": "GSW",
    "NO": "NOP",
    "NY": "NYK",
    "SA": "SAS",
    "UTAH": "UTA",
    "WSH": "WAS",
}


def normalize_nba_abbrev(abbrev: str) -> str:
    """Any ESPN team abbreviation, from the fantasy or the site API, as an NBA tricode."""
    return TEAM_ABBREV_CORRECTIONS.get(abbrev) or ESPN_SITE_ABBREVS.get(abbrev, abbrev)


# ------------------------------------------ Stats ------------------------------------------

# ESPN statId (as the string keys of a stats dict) -> label.
STATS_MAP: dict[str, str] = {
    '0': 'PTS',
    '1': 'BLK',
    '2': 'STL',
    '3': 'AST',
    '4': 'OREB',
    '5': 'DREB',
    '6': 'REB',
    '7': 'EJ',
    '8': 'FF',
    '9': 'PF',
    '10': 'TF',
    '11': 'TO',
    '12': 'DQ',
    '13': 'FGM',
    '14': 'FGA',
    '15': 'FTM',
    '16': 'FTA',
    '17': '3PM',
    '18': '3PA',
    '19': 'FG%',
    '20': 'FT%',
    '21': '3PT%',
    '22': 'AFG%',
    '23': 'FGMI',
    '24': 'FTMI',
    '25': '3PMI',
    '26': 'APG',
    '27': 'BPG',
    '28': 'MPG',
    '29': 'PPG',
    '30': 'RPG',
    '31': 'SPG',
    '32': 'TOPG',
    '33': '3PG',
    '34': 'PPM',
    '35': 'A/TO',
    '36': 'STR',
    '37': 'DD',
    '38': 'TD',
    '39': 'QD',
    '40': 'MIN',
    '41': 'GS',
    '42': 'GP',
    '43': 'TW',
    '44': 'FTR',
    '45': '45',
}

# The two-digit prefix of a player stats entry's id -> its window.
STAT_ID_MAP: dict[str, str] = {
    '00': 'total',
    '10': 'projected',
    '01': 'last_7',
    '02': 'last_15',
    '03': 'last_30',
}

# User-facing window names -> STAT_ID_MAP's windows.
AVG_WINDOW_MAP: dict[str, str] = {
    "season": "total",       # '00'
    "last_7": "last_7",      # '01'
    "last_14": "last_15",    # ESPN's window is 15 days, '02'
    "last_30": "last_30",    # '03'
}

# ------------------------------------------ Injury statuses ------------------------------------------

# A player in one of these does not play. The set spells Yahoo's O / IL / IL+ too,
# because the lineup planner reads both providers' statuses through it.
OUT_STATUSES: frozenset[str] = frozenset({"OUT", "O", "IL", "IL+", "SUSPENSION", "INJURY_RESERVE"})
# ESPN's IR rule asks whether the player is injured, not whether he can play: a
# suspension keeps him out of the lineup, but moving him to IR is refused with
# TRAN_ROSTER_INELIGIBLE_IR_NOT_INJURED, so a suspension never opens slot 13.
IR_STATUSES: frozenset[str] = OUT_STATUSES - {"SUSPENSION"}
# A player in one of these may sit: ESPN still scores him if he plays.
MAY_SIT_STATUSES: frozenset[str] = frozenset({"QUESTIONABLE", "DOUBTFUL", "DAY_TO_DAY", "GTD", "DTD"})

# ESPN fantasy `injuryStatus` -> availability tier (`cv_core.availability.VERDICTS`).
ESPN_INJURY_STATUSES: dict[str, str] = {
    "OUT": "out",
    "SUSPENSION": "out",
    "INJURY_RESERVE": "out",
    "DOUBTFUL": "doubtful",
    "QUESTIONABLE": "questionable",
    "DAY_TO_DAY": "day_to_day",
    "PROBABLE": "probable",
    "ACTIVE": "available",
}

# nba.player_injuries' statuses (the NBA's report, and our verdicts' copy there) in ESPN's
# `injuryStatus` vocabulary, the one a draft board's flags speak. Probable and Available play,
# so they carry no flag.
REPORT_TO_ESPN_STATUS: dict[str, str | None] = {
    "out": "OUT",
    "doubtful": "DOUBTFUL",
    "questionable": "QUESTIONABLE",
    "day-to-day": "DAY_TO_DAY",
    "probable": None,
    "available": None,
}


def report_status(status: str | None) -> str | None:
    """An injury report's status in ESPN's vocabulary (`REPORT_TO_ESPN_STATUS`); None for a
    player who plays. A status the map doesn't name is upper-cased with its spaces as
    underscores ("Suspended" -> "SUSPENDED")."""
    if not status:
        return None
    key = str(status).strip().lower()
    if key in REPORT_TO_ESPN_STATUS:
        return REPORT_TO_ESPN_STATUS[key]
    return str(status).strip().upper().replace(" ", "_") or None


# ------------------------------------------ Scoring types ------------------------------------------

# scoringSettings.scoringType -> (Court Vision format, how a category matchup is won).
ESPN_SCORING_TYPES: dict[str, tuple[str, str | None]] = {
    "H2H_POINTS": ("points", None),
    "H2H_CATEGORY": ("categories", "each_category"),
    "H2H_MOST_CATEGORIES": ("categories", "most_categories"),
    "ROTO": ("roto", None),
    "TOTAL_SEASON_POINTS": ("points", None),
}


def espn_scoring_format(scoring_type: str | None) -> str:
    """points | categories | roto for a scoringType; an unknown or missing one is points."""
    return ESPN_SCORING_TYPES.get(scoring_type or "H2H_POINTS", ("points", None))[0]


# ------------------------------------------ Whose team ------------------------------------------

_SWID_NOISE = re.compile(r"[\s{}]")


def normalize_swid(value: str | None) -> str:
    """ESPN's SWID in its canonical form: an upper-case GUID in braces.

    ESPN issues the cookie as `{XXXXXXXX-XXXX-...}`; people paste it with or
    without the braces, in either case, with stray whitespace. It keys the
    backend's connection row, so every spelling of one account must be one
    string. Empty stays empty. The backend's migration 0024 applied the same
    rule to rows written before.
    """
    guid = _SWID_NOISE.sub("", value or "").upper()
    return "{" + guid + "}" if guid else ""


def find_espn_team(
    teams: Iterable[dict] | None,
    *,
    team_name: str | None,
    espn_team_id: int | None = None,
    swid: str | None = None,
) -> dict | None:
    """Which team in an ESPN league payload is the user's.

    The team name is the identity a user types when adding a team, but it is the
    one thing they can change on ESPN at any time. So a stored team is found by,
    in order: ESPN's numeric team id (once learned), the stored name, then the one
    team the user's SWID owns. The last rule is what keeps a renamed team working
    before its id has been learned.
    """
    teams = list(teams or [])
    if espn_team_id is not None:
        found = next((t for t in teams if t.get("id") == espn_team_id), None)
        if found is not None:
            return found
    wanted = (team_name or "").strip()
    if wanted:
        found = next((t for t in teams if (t.get("name") or "").strip() == wanted), None)
        if found is not None:
            return found
    mine = normalize_swid(swid)
    if mine:
        owned = [
            t for t in teams
            if mine in {normalize_swid(o) for o in (t.get("owners") or []) if isinstance(o, str)}
        ]
        if len(owned) == 1:
            return owned[0]
    return None


# ------------------------------------------ JSON walkers ------------------------------------------

def json_parsing(obj, key):
    """Recursively pull values of specified key from nested JSON."""
    arr = []

    def extract(obj, arr, key):
        """Return all matching values in an object."""
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, (dict)) or (isinstance(v, (list)) and  v and isinstance(v[0], (list, dict))):
                    extract(v, arr, key)
                elif k == key:
                    arr.append(v)
        elif isinstance(obj, list):
            for item in obj:
                extract(item, arr, key)
        return arr

    results = extract(obj, arr, key)
    return results[0] if results else results


def first_values(obj, keys: Iterable[str]) -> dict:
    """`json_parsing` for several keys in one walk: each key's first match, found in the
    same depth-first order. A key with no match is left out (`json_parsing` answers []).

    `Player` reads nine keys from a player's JSON, and a walk per key was most of the
    CPU of a free-agent read (300 players: about 60 ms, on the one event loop).
    """
    wanted = frozenset(keys)
    found: dict = {}

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, dict) or (isinstance(v, list) and v and isinstance(v[0], (list, dict))):
                    walk(v)
                elif k in wanted and k not in found:
                    found[k] = v
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(obj)
    return found

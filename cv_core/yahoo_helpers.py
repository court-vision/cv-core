"""
Yahoo Fantasy API helpers and data mappings.

Yahoo Fantasy API documentation:
https://developer.yahoo.com/fantasysports/guide/
"""

# ------------------------------------------ Yahoo Fantasy Data ------------------------------------------

# Yahoo position mappings
# Yahoo uses string position codes directly
YAHOO_POSITION_MAP = {
    "PG": "PG",
    "SG": "SG",
    "G": "G",
    "SF": "SF",
    "PF": "PF",
    "F": "F",
    "C": "C",
    "Util": "UT",
    "BN": "BE",
    "IL": "IR",
    "IL+": "IR",
}

# Yahoo team abbreviations -> canonical NBA abbreviations (nba.teams primary keys).
# Note: ESPN uses PHL/PHO; the canonical forms are PHI/PHX (see cv_core.espn_vocab.TEAM_ABBREV_CORRECTIONS).
YAHOO_TEAM_MAP = {
    "ATL": "ATL",
    "BOS": "BOS",
    "BKN": "BKN",
    "CHA": "CHA",
    "CHI": "CHI",
    "CLE": "CLE",
    "DAL": "DAL",
    "DEN": "DEN",
    "DET": "DET",
    "GS": "GSW",
    "GSW": "GSW",
    "HOU": "HOU",
    "IND": "IND",
    "LAC": "LAC",
    "LAL": "LAL",
    "MEM": "MEM",
    "MIA": "MIA",
    "MIL": "MIL",
    "MIN": "MIN",
    "NO": "NOP",
    "NOP": "NOP",
    "NY": "NYK",
    "NYK": "NYK",
    "OKC": "OKC",
    "ORL": "ORL",
    "PHI": "PHI",
    "PHL": "PHI",
    "PHO": "PHX",
    "PHX": "PHX",
    "POR": "POR",
    "SAC": "SAC",
    "SA": "SAS",
    "SAS": "SAS",
    "TOR": "TOR",
    "UTA": "UTA",
    "WAS": "WAS",
}

def normalize_team_abbr(yahoo_abbr: str) -> str:
    """Normalize Yahoo team abbreviation to standard format."""
    return YAHOO_TEAM_MAP.get(yahoo_abbr, yahoo_abbr)


def normalize_position(yahoo_position: str) -> str:
    """Normalize Yahoo position to standard format."""
    return YAHOO_POSITION_MAP.get(yahoo_position, yahoo_position)


def parse_yahoo_player_positions(eligible_positions: list[dict]) -> list[str]:
    """
    Parse Yahoo player eligible positions into standard position codes.

    Args:
        eligible_positions: List of position dicts from Yahoo API
            e.g., [{"position": "PG"}, {"position": "SG"}, {"position": "G"}]

    Returns:
        List of normalized position codes
    """
    positions = []
    for pos in eligible_positions:
        position = pos.get("position", "")
        normalized = normalize_position(position)
        if normalized and normalized not in positions:
            positions.append(normalized)
    return positions


def parse_yahoo_team_key(team_key: str) -> dict:
    """
    Parse Yahoo team key into components.

    Yahoo team keys have format: {game_key}.l.{league_id}.t.{team_id}
    Example: "428.l.12345.t.3"

    Args:
        team_key: Yahoo team key string

    Returns:
        Dict with game_key, league_id, team_id
    """
    parts = team_key.split(".")
    if len(parts) >= 5:
        return {
            "game_key": parts[0],
            "league_id": parts[2],
            "team_id": parts[4],
        }
    return {"game_key": "", "league_id": "", "team_id": ""}

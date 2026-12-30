"""The `nfl` schema: players, games, what a player did in a week and what was known of him before it.

A player's id is ESPN's (a defense's is `cv_core.sports.nfl.defense_id`), a team's code is ESPN's own, and a week is
ESPN's scoring period, 1 to 18: only the regular season is here. The keys of a stat line are `cv_core.sports.nfl.STATS`'.
data-platform writes all four; the football model in features and the backend read them.
"""

from cv_core.db.models.nfl.games import Game
from cv_core.db.models.nfl.player_weeks import PlayerWeek
from cv_core.db.models.nfl.players import Player
from cv_core.db.models.nfl.week_reports import WeekReport

__all__ = ["Game", "Player", "PlayerWeek", "WeekReport"]

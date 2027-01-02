"""The `mlb` schema: players, games, who is to start them, what each player did in one, what ESPN expects of him, and whom it
says to draft.

A player's id is ESPN's and a team's code is ESPN's own (`cv_core.sports.mlb`). **What happened is kept by game, never by
day**: a team can play twice in a day, and each game has its own starting pitcher. A `day` is the lineup day, ESPN's scoring
period by its date. The keys of a stat line are `cv_core.sports.mlb.STATS`' without the rates, a pitcher's innings in outs,
and a stat that isn't in it is zero. Only the regular season is here.

data-platform writes all six, from ESPN's fantasy API; the baseball model in features and the backend read them.
"""

from cv_core.db.models.mlb.draft_market import DraftMarket
from cv_core.db.models.mlb.games import Game
from cv_core.db.models.mlb.player_games import PlayerGame
from cv_core.db.models.mlb.players import Player
from cv_core.db.models.mlb.projections import Projection
from cv_core.db.models.mlb.starters import Starter

__all__ = ["DraftMarket", "Game", "Player", "PlayerGame", "Projection", "Starter"]

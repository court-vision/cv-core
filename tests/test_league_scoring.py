from datetime import datetime, timezone
from types import SimpleNamespace

from cv_core.league_scoring import CategorySpec, default_categories, resolve_league_scoring
from cv_core.scoring_vocab import DEFAULT_POINT_WEIGHTS, Ratio
from cv_core.sports import MLB, NFL

SYNCED = datetime(2026, 10, 1, tzinfo=timezone.utc)
CATS = [
    {"key": "fg_pct", "label": "FG%", "higher_is_better": True, "is_rate": True},
    {"key": "pts"},
    {"key": "tov", "higher_is_better": False},
]


def league(**kw):
    base = dict(scoring_type="points", categories=None, point_weights=None, category_win_mode=None,
                settings_synced_at=SYNCED)
    base.update(kw)
    return SimpleNamespace(**base)


def test_no_league_is_the_default_points_unsynced():
    s = resolve_league_scoring(None)
    assert (s.format, s.settings_synced, s.categories) == ("points", False, None)
    assert s.point_weights == DEFAULT_POINT_WEIGHTS


def test_a_points_league_uses_its_own_weights_else_the_default():
    s = resolve_league_scoring(league(point_weights={"pts": 1.0, "reb": 1.2}))
    assert (s.format, s.settings_synced, s.point_weights) == ("points", True, {"pts": 1.0, "reb": 1.2})
    assert resolve_league_scoring(league(settings_synced_at=None)).point_weights == DEFAULT_POINT_WEIGHTS
    assert resolve_league_scoring(league(settings_synced_at=None)).settings_synced is False


def test_a_category_league_reads_its_categories_and_win_mode():
    s = resolve_league_scoring(league(scoring_type="categories", categories=CATS, category_win_mode="most_categories",
                                      point_weights={"pts": 3.0}))
    assert s.is_categories and s.win_mode == "most_categories"
    assert [c.key for c in s.categories] == ["fg_pct", "pts", "tov"]
    assert s.categories[1] == CategorySpec("pts", "PTS", True, False)           # label from the vocabulary
    assert s.categories[2].higher_is_better is False
    assert s.point_weights == DEFAULT_POINT_WEIGHTS                              # the proxy, not the league's
    assert resolve_league_scoring(league(scoring_type="categories", categories=CATS)).win_mode == "each_category"


def test_a_category_league_with_no_categories_is_points():
    assert resolve_league_scoring(league(scoring_type="categories", categories=[])).format == "points"


def test_roto_is_categories_only_for_a_caller_that_asks():
    roto = league(scoring_type="roto", categories=CATS)
    assert resolve_league_scoring(roto).format == "points"
    s = resolve_league_scoring(roto, roto=True)
    assert (s.format, s.win_mode) == ("categories", "roto")


def test_a_preview_renders_the_team_in_that_format():
    points = league(point_weights={"pts": 2.0})
    s = resolve_league_scoring(points, "categories")
    assert s.is_categories and s.categories == default_categories() and s.win_mode == "each_category"
    assert s.point_weights == {"pts": 2.0} and s.settings_synced is True
    cats = league(scoring_type="categories", categories=CATS)
    s = resolve_league_scoring(cats, "points")
    assert (s.format, s.categories, s.point_weights) == ("points", None, DEFAULT_POINT_WEIGHTS)


def test_a_rate_category_knows_its_makes_and_attempts():
    fg = CategorySpec.for_key("fg_pct")
    assert (fg.numerator, fg.denominator, fg.is_rate) == ("fgm", "fga", True)
    assert CategorySpec.for_key("pts").numerator is None


def test_a_category_is_one_of_its_leagues_sport():
    stored = [{"key": "h", "label": "H"}, {"key": "era", "higher_is_better": False, "is_rate": True}]
    s = resolve_league_scoring(league(sport="mlb", scoring_type="categories", categories=stored))
    hits, era = s.categories
    assert (hits.label, hits.sport, hits.ratios) == ("H", "mlb", ())
    assert (era.label, era.ratios) == ("ERA", (Ratio("er", "outs", 27.0),))
    assert s.point_weights == MLB.default_weights                                # the proxy is its sport's too
    assert era.to_json() == {"key": "era", "label": "ERA", "higher_is_better": False, "is_rate": True}


def test_a_preview_of_categories_is_the_sports_standard_ones():
    s = resolve_league_scoring(league(sport="mlb", point_weights={"hr": 4.0}), "categories")
    assert [c.key for c in s.categories] == list(MLB.default_categories)
    # football isn't played on them
    s = resolve_league_scoring(league(sport="nfl"), "categories")
    assert (s.format, s.categories, s.point_weights) == ("points", None, NFL.default_weights)


def test_a_pydantic_like_category_is_read_through_model_dump():
    class Model:
        def model_dump(self):
            return {"key": "blk", "label": "BLK", "higher_is_better": True, "is_rate": False}

    s = resolve_league_scoring(league(scoring_type="categories", categories=[Model()]))
    assert s.categories == (CategorySpec("blk", "BLK"),)

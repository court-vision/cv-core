"""The shared tables: the plug, what binds to it, and the helpers that read through it."""

import importlib
import json
import pkgutil
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from peewee import DatabaseProxy, PostgresqlDatabase, SqliteDatabase

from cv_core import crypto
from cv_core import db as shared
from cv_core.db import credentials, models
from cv_core.db.models import mlb, nfl
from cv_core.db.models.guests import Guest
from cv_core.db.models.nba.live_game_score_snapshots import LatestSnapshot
from cv_core.db.models.nba.live_player_stats import LivePlayerStats
from cv_core.db.models.nba.players import Player
from cv_core.db.models.nfl.games import TO_COME
from cv_core.db.models.provider_connections import ProviderConnection
from cv_core.db.models.teams import Team
from cv_core.db.models.users import User
from cv_core.db.saved_teams import of_an_account, plays
from cv_core.sports import NBA, NFL
from cv_core.sports.nfl import DEFENSE, defense_id


def every_table() -> list[type[shared.BaseModel]]:
    for module in pkgutil.walk_packages(models.__path__, f"{models.__name__}."):
        importlib.import_module(module.name)
    return [t for t in shared.BaseModel.__subclasses__() if t.__module__.startswith(models.__name__)]


@pytest.fixture
def unplugged():
    """The plug as a service finds it, empty again afterwards."""
    yield shared.database
    shared.database.initialize(None)


@pytest.fixture
def plugged(unplugged):
    """A small database with the one schema the tests touch."""
    db = SqliteDatabase(":memory:")
    db.connect()
    db.execute_sql("ATTACH DATABASE ':memory:' AS usr")
    shared.use_database(db)
    yield db
    db.close()


@pytest.mark.unit
class TestThePlug:
    def test_a_query_before_a_service_plugs_its_connection_in_raises(self):
        assert isinstance(shared.database, DatabaseProxy)
        with pytest.raises(AttributeError):
            User.select().count()

    def test_every_table_is_on_the_connection_plugged_in(self, plugged):
        tables = every_table()
        assert len(tables) >= 40
        for table in tables:
            assert table._meta.database.obj is plugged, table

    def test_a_service_s_own_table_on_the_same_base_is_too(self, plugged):
        class OnlyOurs(shared.BaseModel):
            class Meta:
                table_name = "only_ours"
                schema = "usr"

        plugged.create_tables([OnlyOurs])
        OnlyOurs.create()
        assert OnlyOurs.select().count() == 1

    def test_each_table_is_declared_once(self):
        names = [(t._meta.schema, t._meta.table_name) for t in every_table()]
        assert len(names) == len(set(names))
        assert {schema for schema, _ in names} == {"nba", "nfl", "mlb", "usr", "league"}


@pytest.mark.unit
class TestFootball:
    def test_a_line_is_stored_by_the_keys_of_the_sport_and_read_back(self, plugged):
        plugged.execute_sql("ATTACH DATABASE ':memory:' AS nfl")
        for table in (nfl.PlayerWeek, nfl.WeekReport):
            columns = ", ".join(f.column_name for f in table._meta.sorted_fields)
            plugged.execute_sql(f"CREATE TABLE nfl.{table._meta.table_name} ({columns}, PRIMARY KEY (player_id, season, week))")
            assert table._meta.primary_key.field_names == ("player_id", "season", "week")
        defense = {"player_id": defense_id(12), "season": 2026, "week": 16, "team": "KC", "position": DEFENSE}
        nfl.PlayerWeek.insert(**defense, opponent="DEN", game_id=1).execute()
        assert nfl.PlayerWeek.select(nfl.PlayerWeek.player_id, nfl.PlayerWeek.final).tuples().get() == (-16012, False)
        nfl.WeekReport.insert(**defense).execute()
        assert nfl.WeekReport.select(nfl.WeekReport.espn_line, nfl.WeekReport.starter).tuples().get() == (None, None)

    def test_the_status_a_game_starts_with(self):
        assert nfl.Game().status == TO_COME == mlb.Game().status


@pytest.mark.unit
class TestBaseball:
    def test_what_happened_is_kept_by_game(self, plugged):
        # two games in a day are two lines, whichever of them is written first
        plugged.execute_sql("ATTACH DATABASE ':memory:' AS mlb")
        plugged.execute_sql(
            "CREATE TABLE mlb.player_games (player_id, game_id, day, team, line, updated_at, PRIMARY KEY (player_id, game_id))")
        assert mlb.PlayerGame._meta.primary_key.field_names == ("player_id", "game_id")
        for game_id in (2, 1):
            mlb.PlayerGame.insert(player_id=7, game_id=game_id, day=date(2026, 9, 23), team="TOR").execute()
        assert mlb.PlayerGame.select(mlb.PlayerGame.game_id).order_by(mlb.PlayerGame.game_id).tuples()[:] == [(1,), (2,)]

    def test_the_newest_word_on_a_starter_is_what_stands(self):
        database = PostgresqlDatabase(None)
        with mlb.Starter.bind_ctx(database):
            sql, _ = mlb.Starter.latest().sql()
        assert 'SELECT DISTINCT ON ("t1"."game_id", "t1"."player_id")' in sql
        assert sql.endswith('ORDER BY "t1"."game_id", "t1"."player_id", "t1"."said_at" DESC')

    def test_the_draft_list_of_a_day_is_its_seasons_newest_up_to_it(self):
        with mlb.DraftMarket.bind_ctx(PostgresqlDatabase(None)):
            sql, params = mlb.DraftMarket.on(date(2027, 3, 1)).sql()
        assert 'SELECT DISTINCT ON ("t1"."player_id")' in sql
        assert params == [date(2027, 1, 1), date(2027, 3, 1)]
        assert sql.endswith('ORDER BY "t1"."player_id", "t1"."day" DESC')


@pytest.mark.unit
class TestLatestSnapshot:
    """Where the live pipeline last had a game, against what another source says of it."""

    HAVE = LatestSnapshot(2, 3, "PT06M30.00S", 70, 68, datetime(2026, 12, 23, 1, 0))

    @pytest.mark.parametrize("theirs, ahead", [
        ({"game_status": 1}, True),
        ({"game_status": 2, "period": 2, "home_score": 70, "away_score": 68}, True),
        ({"game_status": 2, "period": 3, "home_score": 70, "away_score": 66}, True),
        ({"game_status": 2, "period": 3, "home_score": 70, "away_score": 68, "game_clock": "PT07M00.00S"}, True),
        ({"game_status": 2, "period": 3, "home_score": 70, "away_score": 68, "game_clock": "PT06M00.00S"}, False),
        ({"game_status": 2, "period": 3, "home_score": 70, "away_score": 68, "game_clock": ""}, False),
        ({"game_status": 2, "period": 3, "home_score": 72, "away_score": 68}, False),
        ({"game_status": 3, "period": 4, "home_score": 101, "away_score": 99}, False),
    ])
    def test_ahead_of(self, theirs, ahead):
        assert self.HAVE.ahead_of(theirs) is ahead

    def test_a_game_with_no_score_or_period_yet_counts_as_nil(self):
        before = LatestSnapshot(1, None, None, None, None, datetime(2026, 12, 23))
        assert before.score == 0
        assert before.ahead_of({"game_status": 1}) is False


@pytest.fixture
def keys():
    crypto.set_keys_source(lambda: f"1:{Fernet.generate_key().decode()}")
    crypto._keys()   # one key for the whole test: the source makes a new one each time it is read
    yield
    crypto.set_keys_source(lambda: "")


@pytest.mark.unit
class TestCredentials:
    PUBLIC = {"provider": "yahoo", "yahoo_team_key": "466.l.1.t.2"}

    @pytest.fixture
    def linked(self, plugged, keys):
        # By hand: sqlite can't name another schema in REFERENCES, as the model's own DDL does
        columns = ", ".join(f.column_name for f in ProviderConnection._meta.sorted_fields if f.name != "id")
        plugged.execute_sql(f"CREATE TABLE usr.provider_connections (id INTEGER PRIMARY KEY, {columns})")
        ciphertext, version = crypto.encrypt(json.dumps({"yahoo_access_token": "old", "yahoo_refresh_token": "r"}))
        ProviderConnection.insert(id=7, user=1, provider="yahoo", secret_ciphertext=ciphertext, key_version=version).execute()
        return SimpleNamespace(team_id=1, provider_connection_id=7)

    def test_a_team_with_no_connection_is_answered_as_it_came(self, keys):
        team = SimpleNamespace(team_id=1, provider_connection_id=None)
        assert credentials.hydrate(team, self.PUBLIC) == self.PUBLIC
        assert credentials.update_yahoo_tokens(team, "a", "r", "2026-12-24T00:00:00") is False

    def test_the_store_off_reads_and_writes_nothing(self):
        team = SimpleNamespace(team_id=1, provider_connection_id=7)
        assert credentials.hydrate(team, self.PUBLIC) == self.PUBLIC
        assert credentials.update_yahoo_tokens(team, "a", "r", "2026-12-24T00:00:00") is False

    def test_a_linked_team_s_secrets_are_merged_in(self, linked):
        assert credentials.hydrate(linked, self.PUBLIC) == {
            **self.PUBLIC, "yahoo_access_token": "old", "yahoo_refresh_token": "r",
        }

    def test_a_renewed_token_is_what_the_next_read_gives(self, linked):
        assert credentials.update_yahoo_tokens(linked, "new", "r2", "2026-12-24T00:00:00") is True
        assert credentials.hydrate(linked, self.PUBLIC)["yahoo_access_token"] == "new"
        assert "new" not in ProviderConnection.get_by_id(7).secret_ciphertext

    def test_a_connection_that_is_gone_leaves_the_payload_alone(self, linked):
        ProviderConnection.delete().execute()
        assert credentials.hydrate(linked, self.PUBLIC) == self.PUBLIC


@pytest.mark.unit
class TestNames:
    """Sources write "Nikola Jokić" or "Nikola Jokic": the stored key and every lookup fold both to one."""

    @pytest.fixture
    def players(self, plugged):
        plugged.execute_sql("ATTACH DATABASE ':memory:' AS nba")
        for table in (Player, LivePlayerStats):
            columns = ", ".join(f.column_name for f in table._meta.sorted_fields if f.name != "id")
            plugged.execute_sql(f"CREATE TABLE nba.{table._meta.table_name} (id INTEGER PRIMARY KEY, {columns})")

    def test_a_player_is_stored_under_the_name_every_lookup_asks_for(self, players, monkeypatch):
        monkeypatch.setattr(Player, "in_play", classmethod(lambda cls: cls.id > 0))   # Postgres' own SQL
        Player.upsert_player(203999, "Nikola Jokić")
        assert Player.get_by_id(203999).name_normalized == "nikola jokic"
        for written in ("Nikola Jokić", "nikola jokic", " NIKOLA JOKIC "):
            assert Player.find_by_name(written).id == 203999

        Player.upsert_player(203999, "Nikola Jokić Jr.")
        assert Player.get_by_id(203999).name_normalized == "nikola jokic jr."

    def test_live_lines_are_found_with_and_without_the_accents(self, players):
        Player.upsert_player(1629029, "Luka Dončić")
        night = date(2026, 12, 25)
        LivePlayerStats.create(player=1629029, game_id="0022600400", game_date=night)
        for written in ("Luka Dončić", "Luka Doncic"):
            assert [s.player.id for s in LivePlayerStats.get_live_stats_by_names([written], night)] == [1629029]


@pytest.mark.unit
class TestSavedTeams:
    def test_a_guests_team_is_left_out(self, plugged):
        plugged.execute_sql("CREATE TABLE usr.users (user_id INTEGER PRIMARY KEY, email TEXT)")
        plugged.execute_sql("CREATE TABLE usr.teams (team_id INTEGER PRIMARY KEY, user_id INTEGER)")
        plugged.execute_sql("CREATE TABLE usr.guests (user_id INTEGER PRIMARY KEY, token_hash TEXT)")
        plugged.execute_sql("INSERT INTO usr.teams VALUES (1, 10), (2, 20), (3, 10)")
        assert Guest.select().count() == 0
        assert [t for (t,) in Team.select(Team.team_id).where(of_an_account()).tuples()] == [1, 2, 3]
        plugged.execute_sql("INSERT INTO usr.guests VALUES (20, 'x')")
        assert [t for (t,) in Team.select(Team.team_id).where(of_an_account()).tuples()] == [1, 3]

    def test_a_job_can_ask_for_one_sports_teams(self, plugged):
        plugged.execute_sql("CREATE TABLE usr.leagues (id INTEGER PRIMARY KEY, sport TEXT)")
        plugged.execute_sql("CREATE TABLE usr.teams (team_id INTEGER PRIMARY KEY, league_id INTEGER, league_info TEXT)")
        plugged.execute_sql("INSERT INTO usr.leagues VALUES (1, 'nba'), (2, 'nfl')")
        for team in ((1, 1, "{}"), (2, 2, "{}"), (3, None, '{"league_id": 7}'), (4, None, '{"sport": "nfl"}'),
                     (5, None, '{"sport": "nba"}')):       # 3 to 5: their league was never stored
            plugged.execute_sql("INSERT INTO usr.teams VALUES (?, ?, ?)", team)

        def of(sport):
            return [t for (t,) in Team.select(Team.team_id).where(plays(sport)).order_by(Team.team_id).tuples()]
        assert of(NBA) == [1, 3, 5] and of(NFL) == [2, 4]

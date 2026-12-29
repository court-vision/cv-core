"""A service's role on its connection, and who the statements of a test run as."""

import psycopg2
import pytest
from psycopg2.extensions import TRANSACTION_STATUS_INERROR, TRANSACTION_STATUS_INTRANS

from cv_core.service_role import as_role, owner_for_tests

pytestmark = pytest.mark.unit


class Cursor:
    def __init__(self, db):
        self.db = db

    def execute(self, sql):
        if self.db.failed:
            raise psycopg2.errors.InFailedSqlTransaction()
        self.db.sent.append(sql)


class Connection:
    def __init__(self, db):
        self.db = db

    def get_transaction_status(self):
        return TRANSACTION_STATUS_INERROR if self.db.failed else TRANSACTION_STATUS_INTRANS


class Database:
    """Notes what it is sent, in order. A failed transaction takes only what undoes it."""

    def __init__(self):
        self.sent, self.failed = [], False

    def cursor(self):
        return Cursor(self)

    def connection(self):
        return Connection(self)

    def execute_sql(self, sql, params=None):
        if self.failed and not sql.startswith("ROLLBACK"):
            raise psycopg2.errors.InFailedSqlTransaction()
        self.failed = False
        self.sent.append(sql)
        if "BROKEN" in sql:
            self.failed = True
            raise ValueError(sql)
        return sql.removeprefix("SET ROLE NONE; ")


def file_that_sends(root, name):
    """A function that lives in `name` of the repo and sends what it is given."""
    space = {}
    exec(compile("def send(run, sql):\n    return run(sql)\n", str(root / name), "exec"), space)
    return space["send"]


@pytest.fixture
def repo(tmp_path):
    return {name: file_that_sends(tmp_path, name) for name in ("services/moves.py", "tests/test_moves.py", "db/base.py")}


def test_the_role_goes_beside_the_options_a_connection_has():
    assert as_role("backend") == "-c role=backend"
    assert as_role("backend", "-c statement_timeout=30000") == "-c statement_timeout=30000 -c role=backend"


def test_a_test_sends_as_the_owner_and_the_service_as_its_role(tmp_path, repo):
    db = Database()
    with owner_for_tests(db, "backend", tmp_path):
        assert repo["services/moves.py"](db.execute_sql, "the service's") == "the service's"
        assert repo["tests/test_moves.py"](db.execute_sql, "the test's") == "the test's"
    assert db.sent == ["the service's", "SET ROLE NONE; the test's", "SET ROLE backend"]


def test_a_test_that_calls_the_service_doesn_t_lend_it_its_rights(tmp_path, repo):
    db, test, service = Database(), repo["tests/test_moves.py"], repo["services/moves.py"]
    with owner_for_tests(db, "backend", tmp_path):
        test(lambda sql: service(db.execute_sql, sql), "the service's")
    assert db.sent == ["the service's"]


def test_the_file_every_statement_passes_through_says_nothing(tmp_path, repo):
    db, base = Database(), repo["db/base.py"]
    with owner_for_tests(db, "backend", tmp_path):
        repo["tests/test_moves.py"](lambda sql: base(db.execute_sql, sql), "the test's")
    assert db.sent == ["SET ROLE NONE; the test's", "SET ROLE backend"]


def test_the_error_of_a_statement_is_the_one_a_test_sees(tmp_path, repo):
    db = Database()
    with owner_for_tests(db, "backend", tmp_path), pytest.raises(ValueError, match="BROKEN"):
        repo["tests/test_moves.py"](db.execute_sql, "BROKEN")


def test_a_test_can_undo_a_block_of_its_own_that_failed(tmp_path, repo):
    db, test = Database(), repo["tests/test_moves.py"]
    with owner_for_tests(db, "backend", tmp_path):
        with pytest.raises(ValueError):
            test(db.execute_sql, "BROKEN")
        test(db.execute_sql, "ROLLBACK TO SAVEPOINT s1")
        test(db.execute_sql, "the test's")
    # what undoes it goes alone, and the role is taken again right after it
    assert db.sent[1:] == ["ROLLBACK TO SAVEPOINT s1", "SET ROLE backend", "SET ROLE NONE; the test's", "SET ROLE backend"]


def test_it_leaves_the_connection_as_it_was(tmp_path):
    db = Database()
    with owner_for_tests(db, "backend", tmp_path):
        assert "execute_sql" in vars(db)
    assert "execute_sql" not in vars(db)

    db.execute_sql = traced = lambda sql: sql           # the backend times its statements this way
    with owner_for_tests(db, "backend", tmp_path):
        pass
    assert db.execute_sql is traced

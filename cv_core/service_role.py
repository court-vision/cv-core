"""
A service works in the database as a role of its own, which may write its own tables and no others.

    nba, nfl, league    the data platform writes     `data_platform`
    usr                 the backend writes           `backend`

The backend's migration 0102 makes the roles and says what each may do. A service signs in as it always has and takes its
role as the connection opens, which is one more option on it:

    options=as_role("backend", "-c statement_timeout=30000")

So a write to another service's table is refused, in production and in the tests. The role stops a mistake, not somebody who
means harm: whoever holds the connection can give the role back.

`owner_for_tests` is for a service's own tests. A test fills any table it needs, so what the test itself sends runs as the
owner of the tables, and what the service's code sends runs as it does in production.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg2
from peewee import Database
from psycopg2.extensions import TRANSACTION_STATUS_INERROR


def as_role(role: str, options: str = "") -> str:
    """The connection's `options`, with the role beside what they already said."""
    return f"{options} -c role={role}".strip()


@contextmanager
def owner_for_tests(db: Database, role: str, root: Path, wrappers: tuple[str, ...] = ("db/base.py",)) -> Iterator[None]:
    """While this is on, a statement that a test sends runs as the owner, on the connection that otherwise works as `role`.

    Who sent it is the nearest of the repo's own files (`root`) on the way to it. `wrappers` are the files that every
    statement passes through, which say nothing about that.
    """
    home, tests = f"{root}/", f"{root}/tests/"
    skipped = {f"{home}{wrapper}" for wrapper in wrappers}
    patched, was = "execute_sql" in vars(db), db.execute_sql

    def sent_by_a_test() -> bool:
        frame = sys._getframe(2)
        while frame is not None:
            name = frame.f_code.co_filename
            if name.startswith(home) and name not in skipped:
                return name.startswith(tests)
            frame = frame.f_back
        return False

    def execute_sql(sql: str, *args, **kwargs):
        if not sent_by_a_test():
            return was(sql, *args, **kwargs)
        # A transaction that has failed takes nothing but its own undoing (a nested `atomic` sends that as a statement)
        failed = db.connection().get_transaction_status() == TRANSACTION_STATUS_INERROR
        try:
            return was(sql if failed else f"SET ROLE NONE; {sql}", *args, **kwargs)
        finally:
            try:
                db.cursor().execute(f"SET ROLE {role}")
            except psycopg2.Error:
                pass        # the connection is gone, or a transaction has failed and what undoes it undoes the switch too

    db.execute_sql = execute_sql
    try:
        yield
    finally:
        if patched:
            db.execute_sql = was
        else:
            del db.execute_sql

"""
The database both services share: the tables, each defined once, and the plug for a service's own
connection.

The backend and the data platform connect in their own way (pool sizes, timeouts, which threads hold
a connection), so nothing here opens one. The models are bound to `database`, a stand-in, and each
service hands it the connection it made, once, when its `db/base.py` is imported:

    from cv_core.db import BaseModel, use_database

    db = PooledPostgresqlExtDatabase(...)
    use_database(db)

From then on `Player.select()`, `database.atomic()` and `db.atomic()` are all on that connection. A
query before that raises, rather than reaching some other database.

`cv_core.db.models` holds the tables. A table that only one service reads or writes stays in that
service, on the same `BaseModel`.
"""

from __future__ import annotations

from peewee import Database, DatabaseProxy, Model

database = DatabaseProxy()


class BaseModel(Model):
    class Meta:
        database = database


def use_database(db: Database) -> None:
    """Bind every table to this service's connection."""
    database.initialize(db)

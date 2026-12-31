# cv-core

Shared utilities for the Court Vision backend and data-platform. Before this
package, 9,000+ lines were duplicated between the two repos and ~1,000 of them
had already drifted — including a fantasy-points formula that existed in five
copies and an NBA-day rule open-coded ~20 times in two timezones
(`docs/PRODUCTION_READINESS.md` item 5).

The rule: anything both services need is written here, once. No file is copied from one repo to
the other, so nothing checks that copies agree.

## What's here

| Module | What |
|---|---|
| `cv_core.nba_calendar` | The NBA game date (6 AM Eastern) and ESPN's fantasy day (3 AM Eastern, `fantasy_day`, `fantasy_day_start`): one definition each |
| `cv_core.season` | Season keys ("2026-27"), derivation and validation, and `current_season`: the season the running service is in (its settings, plugged in with `set_season_source`) |
| `cv_core.db` | The database both services share: `BaseModel`, `use_database` (a service plugs its own connection in) and `cv_core.db.models`, one file per table. `cv_core.db.credentials` reads a team's encrypted provider credentials and saves a renewed Yahoo token, `cv_core.db.league_copy` puts our copy of a fantasy league back together as ESPN answers it, and says when it was last checked and who may see it, `cv_core.db.saved_teams` leaves guests' teams out of a job that goes through every team (`of_an_account`) |
| `cv_core.service_role` | The role a service works as in the database (`as_role`), which may write its own tables and no others, and `owner_for_tests`, which lets a service's tests fill any table while its code runs as it does in production |
| `cv_core.pipeline_auth` | `verify_pipeline_token`, the bearer token guard on the routes other services call |
| `cv_core.status` | `ApiStatus` — the response-envelope status vocabulary |
| `cv_core.errors` | Error codes and the error-envelope helpers |
| `cv_core.logging` | structlog setup, `get_logger`, correlation-id contextvars |
| `cv_core.correlation_middleware` | X-Correlation-ID Starlette middleware |
| `cv_core.crypto` | Fernet envelope encryption for stored provider credentials |
| `cv_core.resilience` | `@with_retry`, circuit breakers, the retryable error classes |
| `cv_core.scoring_vocab` | What a stat is (`StatDef`), how a rate is worked out from counts (`Ratio`, `rate_of`), and basketball's: its stats, provider stat-id maps, `DEFAULT_POINT_WEIGHTS`, standard 9-cat |
| `cv_core.league_scoring` | A league's scoring as plain data (`resolve_league_scoring`: format, points weights, categories, win mode, a team's preview, roto for the draft room). The backend wraps it in its scoring strategies; the data platform sends it with the move ledger |
| `cv_core.transformers` | `calculate_fantasy_points` (the weight table folded over a box score — the one copy), `normalize_name` (a player's name as we compare it, without case or accents: what `nba.players.name_normalized` holds), `minutes_to_int` |
| `cv_core.espn_vocab` | ESPN's lineup slots, team codes (`normalize_nba_abbrev`), stat ids, injury sets (`OUT_STATUSES`, `IR_STATUSES`, `MAY_SIT_STATUSES`, `ESPN_INJURY_STATUSES`), an injury report's status in ESPN's words (`report_status`), scoring types, whose team a league payload's team is (`find_espn_team`, `normalize_swid`), and the JSON walkers |
| `cv_core.season_calendar` | The fantasy-week calendar: the generated `schedule{yy}-{yy}.json` and `matchupsPerDay{yy}-{yy}.json` files as package data (`cv_core/calendars/`), and the week and season math over them (`iter_weeks`, `week_containing`, `season_bounds`, `season_day`, ...). Backend's `scripts/build_season_calendar.py` writes the files here, so a regenerated calendar is one cv-core release |
| `cv_core.sports` | The sports a league can play: `sport_of(league)` answers a `Sport` (its slots and, in baseball, whether a hitter or a pitcher scores in each, its positions, pro teams, stats, default scoring, ESPN's code, its season's calendar and the day a lineup is filed under). `sports/scoring.py` reads what an ESPN league pays, and what a side has in a category matchup, into a sport's stats; `python -m cv_core.sports` prints them all as JSON for the features service. Football's and baseball's calendar files are written by `scripts/build_nfl_calendar.py` and `scripts/build_mlb_calendar.py` |
| `cv_core.schedule_service` | The same calendar for the season the service is in and today's fantasy day (`get_current_matchup`, `get_season_bounds`, `get_nba_today`, ...) |
| `cv_core.availability` | What an availability verdict (nba.player_availability) says about the chance a player plays his next game: `NEXT_GAME_CHANCE` (out 0, doubtful 0.05, questionable 0.15, ESPN's day-to-day 0.5, probable 0.9, set by hand), `capped`, and `verdict_game`/`game_caps` (which game a standing verdict speaks for). The backend applies it where it reads the live prices |
| `cv_core.alert_channels` | The kinds of alert a user picks a way for (`KINDS`) and the ways (off, email, push, both). `check_channels` for writes, `parse_channels` for stored values, and `channel_for`: the way one alert would go (the team's pick for the kind, else the account's, else the account's one `delivery` choice, else email), for a job that asks before it does work nobody would hear of |
| `cv_core.notifications` | What every alert says (lineup suggestions, auto-lineup, daily actions, pickups, stream lanes, late scratches), as an `Alert`: its title, the line a push shows, the email's text, the page a tap opens. Nothing is sent from here: each service hands its alerts to the notification service (gofer's `notifier`) |
| `cv_core.flows` | How a message to the durable flows is declared (`Message`, `Words`, `Command`) and sent (`request`: the address at Restate's ingress, the body, and the signature the flows service checks). What each message holds stays in the service it belongs to |
| `cv_core.jev` | The client for Jev, TypeSafe's decision model on OpenRouter (`JevClient.decide`): typed questions about one state, answered with probabilities. Never raises; a failed call says why. data-platform asks it about injury news, the backend about a check-in's close calls |
| `cv_core.yahoo_helpers` | Yahoo team-key parsing and the team-abbreviation map (canonical `PHI`/`PHX`) |

## What's deliberately NOT here

- **A table only one service has a model of** stays in that service's `db/models`, on the same
  `cv_core.db.BaseModel`. It moves here when the other service needs a model of it too (a count in
  a data-quality check's SQL does not).
- **Migrations.** The schema is the backend's (`backend/migrations`); a model here describes it.
- **The connection.** `db/base.py` is each service's own: pool sizes, timeouts and which threads hold
  a connection are different (`run_db` in the backend, `run_in_db_thread` in data-platform).
- **Extractors** live in data-platform; the backend keeps only the two live calls of its `nba_api`
  client.
- **`settings`, `health`, `middleware`** are deliberately different per service.
- **Messages between services** — their shapes live in the code of the service that serves them,
  and the type registry (`court-vision/typestry`) generates the other side's types.

## Tables

A service makes its connection in `db/base.py` and plugs it in; every table is then on it:

```python
from cv_core.db import BaseModel, use_database

db = PooledPostgresqlExtDatabase(...)
use_database(db)
```

Import a table from where it is: `from cv_core.db.models.nba.players import Player`.

**A new table that both services use**

1. Backend: a migration in `backend/migrations`.
2. Here: the model in `cv_core/db/models/` (one of a sport's schema in its folder, `nba/`, `nfl/` or
   `mlb/`, exported from its `__init__.py`), its name in the list in `cv_core/db/models/__init__.py`, and a version bump.
3. Backend: pin the cv-core commit in the migration's pull request.
4. Data-platform: pin the same commit in its own pull request.

Merge them in the order cv-core, backend, data-platform. The backend applies its migrations as it
starts, so the table is there before data-platform reads it.

**A new column** goes the same way, in the same order: peewee selects every column a model names, so
a service must not run a model that is ahead of the database. A new column has a default or allows
NULL, because the other service still writes the table without it for a while.

**A column to remove** goes the other way: first a cv-core release without it, pinned by both services
and live; then the migration that drops it.

The backend's integration tests check every model here against the database its migrations make.

**Which schema.** Its name says who writes it: `nba` for the NBA's facts, `nfl` for football's, `mlb` for baseball's and
`league` for facts about fantasy leagues (the data platform), `usr` for people, their teams and what was done for them (the
backend), `ops` for what we measure (moxie).
A new table has its rights by itself. A write from the other side is refused by Postgres, so ask the service it belongs to.
The few that still cross, such as a renewed Yahoo sign-in, are in the backend's migration 0102, each with its reason.

## Consuming

Both services pin an exact release tag by tarball URL (public repo — no auth,
no git binary needed in Docker builds; `railway up` tarballs a single-repo
checkout, so path dependencies are impossible):

```
cv-core @ https://github.com/court-vision/cv-core/archive/refs/tags/v0.20.0.tar.gz   # or archive/<commit>.tar.gz
```

## Releasing

1. PR into `main` here; CI must pass (pytest on 3.12 and 3.13).
2. Tag: `git tag v0.x.y && git push origin v0.x.y`.
3. Bump the pin in each consumer's `requirements.txt` (separate PRs; either order, except when a
   table changed: see Tables).

Consumers pin an exact tag, or an exact commit when a change goes out as one chain of pull requests
(a merge commit keeps the pinned commit on `main`; the next bump moves to the tag). Never a branch.
One rule with teeth: the
`cryptography` floor here and the `==` pins in **both** consumers must move
together — the two services decrypt the same `usr.provider_connections` rows.

## The `int()` in `calculate_fantasy_points`

Load-bearing. Every `fpts` column ever written truncated; the weights are
exact binary floats over integer stats, so the sum is exact and truncation is
deterministic. `tests/test_fantasy_points.py` pins the function against the
literal formula — not against the weight table it reads — so the table cannot
drift from what five hand-written copies used to compute.

# cv-core

Shared utilities for the Court Vision backend and data-platform. Before this
package, 9,000+ lines were duplicated between the two repos and ~1,000 of them
had already drifted — including a fantasy-points formula that existed in five
copies and an NBA-day rule open-coded ~20 times in two timezones
(`docs/PRODUCTION_READINESS.md` item 5).

## What's here

| Module | What |
|---|---|
| `cv_core.nba_calendar` | The NBA game date (6 AM Eastern) and ESPN's fantasy day (3 AM Eastern, `fantasy_day`, `fantasy_day_start`): one definition each |
| `cv_core.season` | Season keys ("2026-27"), derivation and validation |
| `cv_core.status` | `ApiStatus` — the response-envelope status vocabulary |
| `cv_core.errors` | Error codes and the error-envelope helpers |
| `cv_core.logging` | structlog setup, `get_logger`, correlation-id contextvars |
| `cv_core.correlation_middleware` | X-Correlation-ID Starlette middleware |
| `cv_core.crypto` | Fernet envelope encryption for stored provider credentials |
| `cv_core.resilience` | `@with_retry`, circuit breakers, `ResilientHTTPClient` |
| `cv_core.scoring_vocab` | Canonical stat vocabulary, provider stat-id maps, `DEFAULT_POINT_WEIGHTS`, standard 9-cat |
| `cv_core.league_scoring` | A league's scoring as plain data (`resolve_league_scoring`: format, points weights, categories, win mode, a team's preview, roto for the draft room). The backend wraps it in its scoring strategies; the data platform sends it with the move ledger |
| `cv_core.transformers` | `calculate_fantasy_points` (the weight table folded over a box score — the one copy), `normalize_name`, `minutes_to_int` |
| `cv_core.espn_vocab` | ESPN's lineup slots, team codes (`normalize_nba_abbrev`), stat ids, injury sets (`OUT_STATUSES`, `IR_STATUSES`, `MAY_SIT_STATUSES`, `ESPN_INJURY_STATUSES`), an injury report's status in ESPN's words (`report_status`), scoring types, and the JSON walkers |
| `cv_core.season_calendar` | The fantasy-week calendar: the generated `schedule{yy}-{yy}.json` and `matchupsPerDay{yy}-{yy}.json` files as package data (`cv_core/calendars/`), and the week and season math over them (`iter_weeks`, `week_containing`, `season_bounds`, `season_day`, ...). Backend's `scripts/build_season_calendar.py` writes the files here, so a regenerated calendar is one cv-core release |
| `cv_core.availability` | What an availability verdict (nba.player_availability) says about the chance a player plays his next game: `NEXT_GAME_CHANCE` (out 0, doubtful 0.05, questionable 0.15, ESPN's day-to-day 0.5, probable 0.9, set by hand), `capped`, and `verdict_game`/`game_caps` (which game a standing verdict speaks for). The backend applies it where it reads the live prices |
| `cv_core.web_push` | One web push to one browser subscription (`send_push`, over pywebpush): signs with the app's VAPID key, encrypts the payload, says whether the subscription is gone (404/410). `notification_payload` is what the app's service worker shows; `vapid_public_key` derives the browser's key from the one configured private key; `generate_vapid_keys` for the setup; `is_push_endpoint` takes only the browser vendors' push services (nothing else is posted to). Both services send alerts by it |
| `cv_core.alert_channels` | Which way each alert reaches its owner: the seven alert kinds (`KINDS`) and `channel_for` (the team's pick for the kind, else the account's, else the account's one `delivery` choice, else email; `off` sends nothing). `check_channels` for writes, `parse_channels` for stored values. Both services send alerts by it |
| `cv_core.notifications` | The alert sender, one copy for both services: what every alert says (lineup suggestions, auto-lineup, daily actions, pickups, stream lanes, late scratches, Dime pausing), the push each becomes, the channel it goes by (`alert_channels`), email through Resend and push through `web_push`. A service hands it its settings and an `AlertStore` (its preference and device tables, since models stay out of cv-core) in its own thin `services/notification_service.py` |
| `cv_core.catalog` | Every message that crosses a service on its way through Restate (the durable flows), typed once in `catalog.yaml`: pydantic models, typed commands and steps, JSON Schemas, and Go structs in `go/catalog`. See [The catalog](#the-catalog) |
| `cv_core.yahoo_helpers` | Yahoo team-key parsing and the team-abbreviation map (canonical `PHI`/`PHX`) |

## What's deliberately NOT here

- **Peewee models** — every model inherits each repo's own `db.base.BaseModel`,
  and the two repos' DB runtimes are genuinely different (bounded executor +
  `run_db` in backend; `run_in_db_thread` in data-platform). Sharing models
  needs a `DatabaseProxy` refactor → v2.
- **`credential_service`** — imports the models.
- **Extractors** — the backend's copies are stale forks of data-platform's;
  reconcile before sharing.
- **`settings`, `db/base`, `health`, `middleware`** — deliberately different
  per service.
- The remaining byte-identical duplicates (models, extractor bases, misc) are
  watched by `data-platform/scripts/check_backend_mirror.py`, which fails when
  they drift.

## The catalog

`cv_core/catalog/catalog.yaml` is where a message between the backend, the flows service and
cron-runner's clocks is written down: its fields, what each one means, an example, and the door,
handler or step it goes through. The code each side uses is generated from it.

```
pip install -e ".[dev]"
python -m cv_core.catalog.generate
```

| Output | Who uses it |
|---|---|
| `cv_core/catalog/messages.py` | The Python services: a pydantic model per message (`SchedulePickup`), a typed handle per command (`PICKUP_SCHEDULE`) and per step (`PICKUP_WRITE_STEP`, with its route). Import from `cv_core.catalog.messages` |
| `go/catalog/catalog_gen.go` | The Go services: a struct per message, a type per kind of id (a `TeamID` is not an `ESPNPlayerID`), constants for the words and handlers, a function per step's route |
| `cv_core/catalog/catalog.json`, `go/catalog/catalog.json` | The whole catalog as data, with a JSON Schema (2020-12) per message: tests, and anything that draws it |

Each message's example goes through its model, its JSON Schema and its Go struct in the tests, so
the two languages can't read it differently.

**Changing a message.** Its two ends deploy at different times, and Restate keeps messages in its
journal across a deploy, so one end is often reading what an older or newer end wrote.

- A message only gains fields, and a new one is `optional` or has a `default`.
- Anything else is a new message, or a new handler (`fire_v2`), beside the old one. A handler that
  runs other steps is a new handler too: a call in flight replays its journal against the steps it
  recorded.
- What nothing new uses is marked `retired`, and deleted once nothing in flight uses it.
- `python -m cv_core.catalog.changes old.json` names every change an older end can't take. CI runs
  it against the pull request's base. What is `planned` may change freely.
- Readers deploy first. A new word in a set (an outcome) is refused by a Python service that
  doesn't have it yet, and a Go service that passes a message on drops the fields it doesn't know,
  so a new field on a pickup's answer reaches the backend once flows has it. For the same reason a
  reader isn't rolled back past a word that has been sent: the journal still holds it.

## Consuming

Both services pin an exact release tag by tarball URL (public repo — no auth,
no git binary needed in Docker builds; `railway up` tarballs a single-repo
checkout, so path dependencies are impossible):

```
cv-core @ https://github.com/court-vision/cv-core/archive/refs/tags/v0.5.1.tar.gz
```

The Go services take `go/` as a module, pinned in `go.mod` to a commit of `main` (the repo's tags
name the Python release; a module in a folder would need tags of its own):

```
go get github.com/court-vision/cv-core/go@<commit>
```

## Releasing

1. PR into `main` here; CI must pass (pytest on 3.12 and 3.13).
2. Tag: `git tag v0.x.y && git push origin v0.x.y`.
3. Bump the pin in each consumer's `requirements.txt` (separate PRs; either
   order — v1 modules carry no cross-service wire contract).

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

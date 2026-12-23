"""
cv-core — utilities shared by the Court Vision backend and data-platform.

Everything here is pure with respect to the services: no database, no
settings object, no FastAPI app. What is deliberately NOT here (and why) is
recorded in the README — in short: Peewee models (they bind to each repo's
own db runtime), credential_service (imports models), extractors (they live in
data-platform), and each service's settings/db/health/middleware (deliberately
different). What stays duplicated is watched by data-platform's mirror-drift
guard.
"""

__all__ = [
    "alert_channels",
    "availability",
    "correlation_middleware",
    "crypto",
    "errors",
    "espn_vocab",
    "flows",
    "league_scoring",
    "logging",
    "nba_calendar",
    "notifications",
    "resilience",
    "scoring_vocab",
    "season",
    "season_calendar",
    "status",
    "transformers",
    "web_push",
    "yahoo_helpers",
]

"""
cv-core — utilities shared by the Court Vision backend and data-platform.

Nothing here opens a database connection, reads a settings object or builds a
FastAPI app: a service plugs its own in (`db.use_database`,
`season.set_season_source`, `crypto.set_keys_source`). What both services need
is here once and never copied between them. What is deliberately NOT here (and
why) is recorded in the README: in short, tables only one service uses,
extractors, and each service's settings/db/health/middleware.
"""

__all__ = [
    "alert_channels",
    "availability",
    "correlation_middleware",
    "crypto",
    "db",
    "errors",
    "espn_vocab",
    "flows",
    "league_scoring",
    "logging",
    "nba_calendar",
    "notifications",
    "pipeline_auth",
    "resilience",
    "schedule_service",
    "scoring_vocab",
    "season",
    "season_calendar",
    "status",
    "transformers",
    "web_push",
    "yahoo_helpers",
]

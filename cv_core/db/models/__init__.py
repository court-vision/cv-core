"""
Every table both services read or write (cv_core.db says how they are bound).

    users, provider_connections, leagues, teams, notifications    the accounts and their teams (`usr`)
    guests                                                        who is here without an account (`usr`)
    league_copies                                                 our live copy of each fantasy league (`league`)
    lineup_snapshots, move_outcomes                               what a team's roster did (`league`)
    stats/daily_matchup_score                                     a matchup's score by day (`league`)
    pipeline_run, nba/                                            the NBA's facts and what is made of them (`nba`)
    nfl/                                                          football's facts (`nfl`)
    mlb/                                                          baseball's facts (`mlb`)

A schema's name says who writes it: the data platform writes `nba`, `nfl`, `mlb` and `league`, the backend writes `usr`.
Postgres refuses the rest, because each service works as a role of its own (the backend's migration 0102, which also
lists the few writes that still cross).

The schema itself is the backend's: a table changes by a migration there (backend/migrations), and the
model here follows it. The README says in which order.
"""

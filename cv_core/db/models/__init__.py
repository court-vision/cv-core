"""
Every table both services read or write (cv_core.db says how they are bound).

    users, provider_connections, leagues, teams, notifications    the accounts and their teams (`usr`)
    guests                                                        who is here without an account (`usr`)
    league_copies                                                 our live copy of each league (`usr`)
    lineup_snapshots, move_outcomes                               what a team's roster did (`usr`)
    stats/daily_matchup_score                                     a matchup's score by day (`stats_s2`)
    pipeline_run, nba/                                            the league's facts and what is made of them (`nba`)
    nfl/                                                          football's facts (`nfl`)

The schema itself is the backend's: a table changes by a migration there (backend/migrations), and the
model here follows it. The README says in which order.
"""

"""
Generated from catalog.yaml by `python -m cv_core.catalog.generate`. Do not edit.
"""

from datetime import date
from typing import Annotated, Any, Literal, Optional

from pydantic import AwareDatetime, Field

from cv_core.catalog.base import Command, Message, Step

# a Court Vision user (usr.users.id)
UserId = Annotated[int, Field(gt=0)]
# a team someone saved in Court Vision (usr.teams.team_id), not an NBA team
TeamId = Annotated[int, Field(gt=0)]
# a player in ESPN's numbering, not the NBA's (nba.players.id)
EspnPlayerId = Annotated[int, Field(gt=0)]
# a day of the season in ESPN's count (its scoringPeriodId)
EspnDayId = Annotated[int, Field(gt=0)]


# What a step did about a pickup. An answer, never an error, so nothing retries a step that gave one.
PickupOutcome = Literal[
    "stored",       # write: the row is in (this call's, or an earlier run of it)
    "duplicate",    # write: that player already has a pending pickup on the team
    "refused",      # write: the player to drop holds an active stream lane
    "conflict",     # write: the id is another pickup's, or one the table's sequence never handed out
    "cancelled",    # cancel: it was pending, and now it is off
    "not_pending",  # cancel: it had already ended
    "in_progress",  # cancel: an attempt has its move out with no answer yet, so it can't be called back
    "not_found",    # cancel, attempt: no such pickup of this team's that the flow times
    "attempted",    # attempt: this call ran the attempt (the row says how it went)
    "waiting",      # attempt: not due yet, or another attempt holds it
    "settled",      # attempt: it had already ended
]


class SchedulePickup(Message):
    """A pickup the backend has checked against the board and the pool, to store and to make at its time."""

    # whose pickup it is
    user_id: UserId
    # the team it is for
    team_id: TeamId
    # the free agent to add
    add_player_id: EspnPlayerId
    # the player to release; none when a seat is open
    drop_player_id: Optional[EspnPlayerId] = None
    # the add's name, for the emails and the desk
    add_name: str
    # the add's NBA team, abbreviated
    add_team: Optional[str] = None
    # the drop's name
    drop_name: Optional[str] = None
    # the drop's NBA team, abbreviated
    drop_team: Optional[str] = None
    # the day the pickup is for
    scoring_period_id: EspnDayId
    # that day on the calendar
    nba_date: date
    # when the first attempt is made
    not_before_at: AwareDatetime
    # the day's first tip, after which it has expired; none: until the day passes
    deadline_at: Optional[AwareDatetime] = None
    # whether Dime scheduled it
    made_by_autopilot: bool = False


class CancelPickup(Message):
    """Call a pickup off, if it is this team's and nothing is making it right now."""

    # the team the caller owns
    team_id: TeamId


class PickupRefusal(Message):
    """Why a pickup wasn't stored, for the desk to show."""

    # the API's code for it
    error_code: str
    # the sentence the desk shows
    message: str
    # what the desk needs to explain it
    data: Optional[dict[str, Any]] = None


class PickupAnswer(Message):
    """What a step or a command answers about one pickup."""

    # what happened
    outcome: PickupOutcome
    # the pickup as the desk shows it (the backend's ScheduledPickup)
    pickup: Optional[dict[str, Any]] = None
    # when the next attempt is due, while it is pending: the flow's timer
    due_at: Optional[AwareDatetime] = None
    # duplicate, refused, conflict: why
    error: Optional[PickupRefusal] = None


class NightState(Message):
    """Where a night stands, as one live-stats tick found it. A state, not a change: every tick says all of
    it again until tomorrow's slate, so a push that got lost is made up by the next one. Planned for
    step 4 (game night): nothing sends it yet."""

    # the slate's date
    night: date
    # every game of the night that is final with its box score stored, not only the new ones
    final_games: list[str]
    # whether that is all of them
    slate_final: bool


# Store the pickup and time its first attempt.
PICKUP_SCHEDULE = Command("Pickup", "schedule", SchedulePickup, PickupAnswer)
# Call it off and drop its timer.
PICKUP_CANCEL = Command("Pickup", "cancel", CancelPickup, PickupAnswer)
# Store the checked row under its id. Run again, it answers the row it stored.
PICKUP_WRITE_STEP = Step(
    "Pickup", "write", "backend", "/v1/internal/flows/pickups/{key}/write",
    SchedulePickup, PickupAnswer, ("stored", "duplicate", "refused", "conflict"),
)
# Cancel the row, if it is the team's and pending.
PICKUP_CANCEL_STEP = Step(
    "Pickup", "cancel", "backend", "/v1/internal/flows/pickups/{key}/cancel",
    CancelPickup, PickupAnswer, ("cancelled", "not_pending", "in_progress", "not_found"),
)
# Make one attempt, as the executor makes one, and email the owner once it settles.
PICKUP_ATTEMPT_STEP = Step(
    "Pickup", "attempt", "backend", "/v1/internal/flows/pickups/{key}/attempt",
    None, PickupAnswer, ("attempted", "waiting", "settled", "not_found"),
)

# Every step, for a service to check its routes against.
STEPS: tuple[Step, ...] = (
    PICKUP_WRITE_STEP,
    PICKUP_CANCEL_STEP,
    PICKUP_ATTEMPT_STEP,
)

__all__ = [
    "UserId",
    "TeamId",
    "EspnPlayerId",
    "EspnDayId",
    "PickupOutcome",
    "SchedulePickup",
    "CancelPickup",
    "PickupRefusal",
    "PickupAnswer",
    "NightState",
    "PICKUP_SCHEDULE",
    "PICKUP_CANCEL",
    "PICKUP_WRITE_STEP",
    "PICKUP_CANCEL_STEP",
    "PICKUP_ATTEMPT_STEP",
    "STEPS",
]

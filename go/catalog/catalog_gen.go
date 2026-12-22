// Code generated from cv_core/catalog/catalog.yaml by `python -m cv_core.catalog.generate`. DO NOT EDIT.

package catalog

import (
	"encoding/json"
	"time"
)

// UserID is a Court Vision user (usr.users.id).
type UserID int

// TeamID is a team someone saved in Court Vision (usr.teams.team_id), not an NBA team.
type TeamID int

// ESPNPlayerID is a player in ESPN's numbering, not the NBA's (nba.players.id).
type ESPNPlayerID int

// ESPNDayID is a day of the season in ESPN's count (its scoringPeriodId).
type ESPNDayID int

// PickupOutcome: What a step did about a pickup. An answer, never an error, so nothing retries a step that
// gave one.
type PickupOutcome string

const (
	// write: the row is in (this call's, or an earlier run of it)
	PickupOutcomeStored PickupOutcome = "stored"

	// write: that player already has a pending pickup on the team
	PickupOutcomeDuplicate PickupOutcome = "duplicate"

	// write: the player to drop holds an active stream lane
	PickupOutcomeRefused PickupOutcome = "refused"

	// write: the id is another pickup's, or one the table's sequence never handed out
	PickupOutcomeConflict PickupOutcome = "conflict"

	// cancel: it was pending, and now it is off
	PickupOutcomeCancelled PickupOutcome = "cancelled"

	// cancel: it had already ended
	PickupOutcomeNotPending PickupOutcome = "not_pending"

	// cancel: an attempt has its move out with no answer yet, so it can't be called back
	PickupOutcomeInProgress PickupOutcome = "in_progress"

	// cancel, attempt: no such pickup of this team's that the flow times
	PickupOutcomeNotFound PickupOutcome = "not_found"

	// attempt: this call ran the attempt (the row says how it went)
	PickupOutcomeAttempted PickupOutcome = "attempted"

	// attempt: not due yet, or another attempt holds it
	PickupOutcomeWaiting PickupOutcome = "waiting"

	// attempt: it had already ended
	PickupOutcomeSettled PickupOutcome = "settled"
)

// SchedulePickup: A pickup the backend has checked against the board and the pool, to store and to make at
// its time.
type SchedulePickup struct {
	// whose pickup it is
	UserID UserID `json:"user_id"`

	// the team it is for
	TeamID TeamID `json:"team_id"`

	// the free agent to add
	AddPlayerID ESPNPlayerID `json:"add_player_id"`

	// the player to release; none when a seat is open
	DropPlayerID *ESPNPlayerID `json:"drop_player_id,omitempty"`

	// the add's name, for the emails and the desk
	AddName string `json:"add_name"`

	// the add's NBA team, abbreviated
	AddTeam *string `json:"add_team,omitempty"`

	// the drop's name
	DropName *string `json:"drop_name,omitempty"`

	// the drop's NBA team, abbreviated
	DropTeam *string `json:"drop_team,omitempty"`

	// the day the pickup is for
	ScoringPeriodID ESPNDayID `json:"scoring_period_id"`

	// that day on the calendar (YYYY-MM-DD)
	NBADate string `json:"nba_date"`

	// when the first attempt is made
	NotBeforeAt time.Time `json:"not_before_at"`

	// the day's first tip, after which it has expired; none: until the day passes
	DeadlineAt *time.Time `json:"deadline_at,omitempty"`

	// whether Dime scheduled it
	MadeByAutopilot bool `json:"made_by_autopilot"`
}

// CancelPickup: Call a pickup off, if it is this team's and nothing is making it right now.
type CancelPickup struct {
	// the team the caller owns
	TeamID TeamID `json:"team_id"`
}

// PickupRefusal: Why a pickup wasn't stored, for the desk to show.
type PickupRefusal struct {
	// the API's code for it
	ErrorCode string `json:"error_code"`

	// the sentence the desk shows
	Message string `json:"message"`

	// what the desk needs to explain it
	Data json.RawMessage `json:"data,omitempty"`
}

// PickupAnswer: What a step or a command answers about one pickup.
type PickupAnswer struct {
	// what happened
	Outcome PickupOutcome `json:"outcome"`

	// the pickup as the desk shows it (the backend's ScheduledPickup)
	Pickup json.RawMessage `json:"pickup,omitempty"`

	// when the next attempt is due, while it is pending: the flow's timer
	DueAt *time.Time `json:"due_at,omitempty"`

	// duplicate, refused, conflict: why
	Error *PickupRefusal `json:"error,omitempty"`
}

// NightState: Where a night stands, as one live-stats tick found it. A state, not a change: every tick
// says all of it again until tomorrow's slate, so a push that got lost is made up by the next one. Planned
// for step 4 (game night): nothing sends it yet.
type NightState struct {
	// the slate's date (YYYY-MM-DD)
	Night string `json:"night"`

	// every game of the night that is final with its box score stored, not only the new ones
	FinalGames []string `json:"final_games"`

	// whether that is all of them
	SlateFinal bool `json:"slate_final"`
}

// PickupObject is the object's name in Restate: One scheduled pickup, from the desk's command to its
// outcome.
const PickupObject = "Pickup"

// Pickup's handlers.
const (
	// Store the pickup and time its first attempt. A command.
	PickupScheduleHandler = "schedule"

	// Call it off and drop its timer. A command.
	PickupCancelHandler = "cancel"

	// Make one attempt, and time the next while the pickup is pending. A timer: only the object calls it.
	PickupFireHandler = "fire"
)

// PickupHandlers is every one of them, for the service that serves the object to check itself against.
var PickupHandlers = []string{PickupScheduleHandler, PickupCancelHandler, PickupFireHandler}

// PickupWritePath is the write step's route on the backend. Store the checked row under its id. Run again,
// it answers the row it stored.
func PickupWritePath(key string) string {
	return "/v1/internal/flows/pickups/" + key + "/write"
}

// PickupCancelPath is the cancel step's route on the backend. Cancel the row, if it is the team's and
// pending.
func PickupCancelPath(key string) string {
	return "/v1/internal/flows/pickups/" + key + "/cancel"
}

// PickupAttemptPath is the attempt step's route on the backend. Make one attempt, as the executor makes
// one, and email the owner once it settles.
func PickupAttemptPath(key string) string {
	return "/v1/internal/flows/pickups/" + key + "/attempt"
}

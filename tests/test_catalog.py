"""
The catalog: one file, and the code both sides of a message use.

What these hold: the generated files match catalog.yaml; every message's example means the same to
its pydantic model, its JSON Schema and (go/catalog/catalog_test.go) its Go struct; a mistake in the
file is named, not generated; and a change that an end still on the old catalog can't take is caught.
"""

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

from cv_core.catalog import generate, messages
from cv_core.catalog.changes import breaks

SOURCE = yaml.safe_load(generate.SOURCE.read_text())
CATALOG = generate.read(copy.deepcopy(SOURCE))
MESSAGES = sorted(CATALOG["messages"])


def example(name):
    return copy.deepcopy(CATALOG["messages"][name]["example"])


def schema_takes(name, body):
    return Draft202012Validator(CATALOG["messages"][name]["schema"],
                                format_checker=FormatChecker(["date"])).is_valid(body)


def model_takes(name, body):
    try:
        getattr(messages, name).model_validate(body)
    except ValidationError:
        return False
    return True


@pytest.mark.unit
class TestTheGeneratedFiles:
    def test_each_matches_the_yaml(self):
        for path, text in generate.outputs(CATALOG).items():
            assert path.read_text() == text, f"{path.name} is behind: run python -m cv_core.catalog.generate"

    def test_check_says_which_file_is_behind(self, monkeypatch, tmp_path, capsys):
        monkeypatch.setattr(generate, "GO", tmp_path)
        assert generate.main(["--check"]) == 1
        assert "catalog_gen.go is behind" in capsys.readouterr().err

    def test_the_generator_runs_over_a_file_it_cant_import(self, tmp_path):
        shutil.copytree(generate.HERE.parent, tmp_path / "cv_core", ignore=shutil.ignore_patterns("__pycache__"))
        written = tmp_path / "cv_core" / "catalog" / "messages.py"
        written.write_text("<<<<<<< HEAD\n")
        subprocess.run([sys.executable, "-m", "cv_core.catalog.generate"], cwd=tmp_path, check=True, capture_output=True)
        assert written.read_text() == generate.python(CATALOG)


@pytest.mark.unit
class TestTheMessages:
    @pytest.mark.parametrize("name", MESSAGES)
    def test_the_example_comes_through_the_model_unchanged(self, name):
        got = getattr(messages, name).model_validate(example(name))
        assert json.loads(got.model_dump_json(exclude_none=True)) == example(name)

    @pytest.mark.parametrize("name", MESSAGES)
    def test_the_schema_and_the_model_take_the_same_bodies(self, name):
        fields = CATALOG["messages"][name]["fields"]
        assert schema_takes(name, example(name)) and model_takes(name, example(name))
        for field, f in fields.items():
            left_out = {k: v for k, v in example(name).items() if k != field}
            may = bool(f.get("optional")) or "default" in f
            assert (schema_takes(name, left_out), model_takes(name, left_out)) == (may, may), field
            nulled = {**example(name), field: None}
            may = bool(f.get("optional"))
            assert (schema_takes(name, nulled), model_takes(name, nulled)) == (may, may), field
            wrong = {**example(name), field: [[]]}
            assert not schema_takes(name, wrong) and not model_takes(name, wrong), field

    def test_an_id_is_above_zero(self):
        body = {**example("SchedulePickup"), "team_id": 0}
        assert not schema_takes("SchedulePickup", body) and not model_takes("SchedulePickup", body)

    def test_a_time_needs_its_offset(self):
        assert not model_takes("SchedulePickup", {**example("SchedulePickup"), "not_before_at": "2026-12-22T00:02:00"})

    def test_a_word_outside_the_set_is_refused(self):
        body = {**example("PickupAnswer"), "outcome": "stord"}
        assert not schema_takes("PickupAnswer", body) and not model_takes("PickupAnswer", body)

    def test_a_field_from_a_newer_catalog_is_ignored(self):
        body = {**example("CancelPickup"), "why": "changed my mind"}
        assert schema_takes("CancelPickup", body)
        assert messages.CancelPickup.model_validate(body) == messages.CancelPickup(team_id=24)


@pytest.mark.unit
class TestTheHandles:
    def test_a_command_is_a_handler_whose_door_is_command(self):
        got = {(c.object, c.handler, c.takes.__name__, c.answers.__name__)
               for c in vars(messages).values() if isinstance(c, messages.Command)}
        assert got == {(obj, handler, h["takes"], h["answers"]) for obj, o in CATALOG["objects"].items()
                       for handler, h in o["handlers"].items() if h["door"] == "command"}

    def test_every_step_is_in_steps(self):
        assert {(s.object, s.name, s.path) for s in messages.STEPS} == {
            (obj, step, s["path"]) for obj, o in CATALOG["objects"].items() for step, s in o["steps"].items()}


def edited(edit):
    source = copy.deepcopy(SOURCE)
    edit(source)
    return source


@pytest.mark.unit
class TestAMistakeIsNamed:
    @pytest.mark.parametrize("edit, says", [
        (lambda c: c["messages"]["CancelPickup"]["fields"]["team_id"].update(of="tema"), "CancelPickup.team_id: is of tema"),
        (lambda c: c["messages"]["CancelPickup"]["fields"]["team_id"].pop("says"), "CancelPickup.team_id: without says"),
        (lambda c: c["messages"]["CancelPickup"]["fields"]["team_id"].update(optinal=True), "unknown optinal"),
        (lambda c: c["messages"]["CancelPickup"]["example"].clear(), "its example is without team_id"),
        (lambda c: c["messages"]["CancelPickup"]["example"].update(user_id=11), "its example has user_id"),
        (lambda c: c["messages"]["SchedulePickup"]["fields"]["made_by_autopilot"].update(default=True), "empty value"),
        (lambda c: c["messages"]["SchedulePickup"]["fields"]["made_by_autopilot"].update(default=0), "empty value"),
        (lambda c: c["messages"]["SchedulePickup"]["fields"]["team_id"].update(default=0), "empty value"),
        (lambda c: c["messages"]["PickupAnswer"]["fields"].update(
            night={"of": "NightState", "optional": True, "says": "x"}), "only planned"),
        (lambda c: c["objects"]["Pickup"]["handlers"]["cancel"].update(answers="NightState"), "only planned"),
        (lambda c: c["objects"]["Pickup"]["handlers"]["cancel"].update(takes="Nope"), "not a message"),
        (lambda c: c["objects"]["Pickup"]["handlers"]["cancel"].pop("takes"), "a command takes and answers"),
        (lambda c: c["objects"]["Pickup"]["handlers"]["fire"].update(door="clock"), "its door is clock"),
        (lambda c: c["objects"]["Pickup"]["handlers"]["fire"].update(steps=["atempt"]), "names a step"),
        (lambda c: c["objects"]["Pickup"]["handlers"].pop("fire"), "no handler runs attempt"),
        (lambda c: c["objects"]["Pickup"]["steps"]["write"].update(outcomes=["stord"]), "answers stord"),
        (lambda c: c["objects"]["Pickup"]["steps"]["write"].update(path="/pickups/write"), "{key} once"),
        (lambda c: c["types"]["team"].pop("says"), "an id has to say whose"),
    ])
    def test_and_nothing_is_generated(self, edit, says):
        with pytest.raises(generate.CatalogError) as caught:
            generate.read(edited(edit))
        assert says in str(caught.value)

    def test_a_message_that_holds_itself(self):
        source = edited(lambda c: c["messages"]["PickupRefusal"]["fields"].update(
            cause={"of": "PickupRefusal", "optional": True, "says": "x"}))
        with pytest.raises(generate.CatalogError, match="holds itself"):
            generate.python(generate.read(source))


@pytest.mark.unit
class TestWhatAnOlderEndCantTake:
    def found(self, edit, base=None):
        return breaks(generate.read(edited(base or (lambda c: None))), generate.read(edited(edit)))

    @pytest.mark.parametrize("edit", [
        lambda c: None,
        lambda c: c["messages"]["CancelPickup"]["fields"].update(why={"of": "text", "optional": True, "says": "x"}),
        lambda c: c["messages"]["CancelPickup"]["fields"].update(quiet={"of": "bool", "default": False, "says": "x"}),
        lambda c: c["messages"]["CancelPickup"]["fields"]["team_id"].update(says="another sentence"),
        lambda c: c["words"]["PickupOutcome"]["values"].update(postponed="attempt: x"),
        lambda c: c["messages"]["NightState"]["fields"]["slate_final"].update(of="text"),   # only planned
        lambda c: (c["messages"].pop("NightState"), c["clocks"].clear()),
        lambda c: (c["messages"]["NightState"].pop("planned"), c["clocks"]["live_stats"].pop("planned")),   # built
        lambda c: (c["types"]["nba_game"].update({"is": "id"}),                             # used by it alone
                   c["messages"]["NightState"]["example"].update(final_games=[22600412])),
    ])
    def test_a_change_it_can(self, edit):
        assert self.found(edit) == []

    def rename(c):
        fields = c["messages"]["SchedulePickup"]["fields"]
        fields["day"] = fields.pop("scoring_period_id")
        body = c["messages"]["SchedulePickup"]["example"]
        body["day"] = body.pop("scoring_period_id")

    def require(c):
        c["messages"]["CancelPickup"]["fields"]["user_id"] = {"of": "user", "says": "x"}
        c["messages"]["CancelPickup"]["example"]["user_id"] = 11

    def words_to_message(c):
        c["words"].pop("PickupOutcome")
        c["messages"]["PickupOutcome"] = {
            "says": "x", "fields": {"value": {"of": "text", "says": "x"}}, "example": {"value": "stored"}}
        c["messages"]["PickupAnswer"]["example"]["outcome"] = {"value": "stored"}
        for step in c["objects"]["Pickup"]["steps"].values():
            step["outcomes"] = []

    def new_step(c):
        c["objects"]["Pickup"]["steps"]["email"] = {**c["objects"]["Pickup"]["steps"]["attempt"], "path": "/v1/{key}/email"}
        c["objects"]["Pickup"]["handlers"]["fire"]["steps"] = ["attempt", "email"]

    @pytest.mark.parametrize("edit, says", [
        (rename, ["SchedulePickup.scoring_period_id is gone", "SchedulePickup.day is new and required"]),
        (require, ["CancelPickup.user_id is new and required"]),
        (lambda c: c["messages"]["SchedulePickup"]["fields"]["add_player_id"].update(of="team"), ["`of` was espn_player"]),
        (lambda c: c["messages"]["PickupAnswer"]["fields"]["pickup"].pop("optional"), ["`optional` was True"]),
        (lambda c: c["types"]["date"].update({"is": "time"}), ["type date: `is` was date"]),
        (lambda c: c["types"]["pickup"].update({"is": "string"}), ["type pickup: `is` was id"]),   # an object's key
        (lambda c: (c["words"]["PickupOutcome"]["values"].pop("conflict"),
                    c["objects"]["Pickup"]["steps"]["write"]["outcomes"].remove("conflict")),
         ["PickupOutcome no longer has conflict", "step write no longer answers conflict"]),
        (words_to_message, ["PickupOutcome is no longer a set of words", *[f"step {s} no longer answers" for s in
                                                                         ("write", "cancel", "attempt")]]),
        (lambda c: c["objects"]["Pickup"]["steps"]["attempt"]["outcomes"].remove("waiting"),
         ["step attempt no longer answers waiting"]),
        (lambda c: c["objects"]["Pickup"].update(planned="step 9"), ["Pickup: `planned` was None, now step 9"]),
        (new_step, ["Pickup.fire runs other steps"]),
        (lambda c: c["objects"]["Pickup"]["steps"]["write"].update(path="/v2/{key}/write"), ["step write: `path` was"]),
        (lambda c: (c["objects"]["Pickup"]["handlers"].pop("fire"), c["objects"]["Pickup"]["steps"].pop("attempt")),
         ["Pickup.fire is gone", "step attempt is gone"]),
        (lambda c: c["objects"].clear(), ["Pickup is gone"]),
    ])
    def test_a_change_it_cant(self, edit, says):
        found = self.found(edit)
        assert len(found) == len(says) and all(s in line for s, line in zip(says, found)), found

    def test_what_was_retired_may_go(self):
        def retire(c):
            c["objects"]["Pickup"]["handlers"]["fire"]["retired"] = "2027-01-04, fire_v2 took over"
            c["objects"]["Pickup"]["steps"]["attempt"]["retired"] = "2027-01-04, with fire"

        def drop(c):
            c["objects"]["Pickup"]["handlers"].pop("fire")
            c["objects"]["Pickup"]["steps"].pop("attempt")

        assert self.found(drop, base=retire) == []

    def test_and_so_may_a_clock_and_a_message_with_its_words(self):
        def retire(c):
            c["words"]["Mood"] = {"says": "x", "values": {"calm": "x"}}
            c["messages"]["NightMood"] = {"says": "x", "fields": {"mood": {"of": "Mood", "says": "x"}},
                                          "example": {"mood": "calm"}, "retired": "2027-01-04, nobody asked"}
            c["clocks"]["mood"] = {"says": "x", "service": "data-platform", "path": "/mood", "answers": "NightMood",
                                   "retired": "2027-01-04, with its message"}

        assert self.found(lambda c: None, base=retire) == []


@pytest.mark.unit
def test_the_changes_command_compares_with_the_current_catalog(tmp_path, capsys):
    from cv_core.catalog import changes

    older = copy.deepcopy(CATALOG)
    older["messages"]["CancelPickup"]["fields"]["user_id"] = {"of": "user", "says": "x"}
    path = Path(tmp_path / "older.json")
    path.write_text(json.dumps(older))
    assert changes.main([str(path)]) == 1
    assert "CancelPickup.user_id is gone" in capsys.readouterr().err
    assert changes.main([str(changes.CURRENT)]) == 0

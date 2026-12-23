from typing import Annotated, Literal, Optional

import pytest
from pydantic import TypeAdapter, ValidationError

from cv_core.flows import Command, Message, Words, request, signature

pytestmark = pytest.mark.unit


class Ping(Message):
    """Ask it something."""

    n: int
    """how many"""
    why: Optional[str] = None


class Pong(Message):
    n: int


PING = Command("Echo", "ping", Ping, Pong, "Say it back.")


def test_the_signature_is_the_one_the_flows_service_checks():
    """The vector gofer's internal/flows/command_test.go and the backend's test_pickup_flow.py hold."""
    assert signature("test-token", "Pickup", 9, "schedule", b'{"team_id":21}') == (
        "v1=03903f207ee5db7781af610ab5a164328a66a9777e9ab93fc6b4ed8c490729b7")


def test_a_request_carries_the_body_it_signed():
    got = request("http://restate:8080/", "test-token", PING, 7, Ping(n=2), idempotency_key="k1")
    assert got.url == "http://restate:8080/Echo/7/ping"
    assert got.body == b'{"n":2,"why":null}'
    assert got.headers == {"content-type": "application/json", "idempotency-key": "k1",
                           "x-cv-command": signature("test-token", "Echo", 7, "ping", got.body)}


def test_one_nobody_waits_on_goes_to_send_with_the_same_signature():
    waits = request("http://restate:8080", "t", PING, "nba", Ping(n=1), idempotency_key="k")
    sent = request("http://restate:8080", "t", PING, "nba", Ping(n=1), idempotency_key="k", wait=False)
    assert sent.url == waits.url + "/send"
    assert (sent.body, sent.headers) == (waits.body, waits.headers)


def test_a_key_is_one_piece_of_the_path_and_is_signed_as_it_is():
    got = request("http://restate:8080", "t", PING, "east/west#1", Ping(n=1), idempotency_key="k")
    assert got.url == "http://restate:8080/Echo/east%2Fwest%231/ping"
    assert got.headers["x-cv-command"] == signature("t", "Echo", "east/west#1", "ping", got.body)


def test_a_message_ignores_what_it_does_not_know_and_refuses_what_is_missing():
    assert Ping.model_validate({"n": 1, "later": True}) == Ping(n=1)
    with pytest.raises(ValidationError):
        Ping.model_validate({"why": "no number"})


def test_the_schema_says_what_a_field_and_a_word_are():
    assert Ping.model_json_schema()["properties"]["n"]["description"] == "how many"
    word = Annotated[Literal["on", "off"], Words({"on": "it runs", "off": "it waits"})]
    assert TypeAdapter(word).json_schema()["x-enum-descriptions"] == ["it runs", "it waits"]
    assert TypeAdapter(Annotated[Literal["on"], Words({"on": "it runs"})]).json_schema()["x-enum-descriptions"] == ["it runs"]
    with pytest.raises(KeyError):
        TypeAdapter(Annotated[Literal["on", "off"], Words({"on": "it runs"})]).json_schema()


def test_a_set_of_words_can_annotate_a_parameter():
    """FastAPI puts a parameter's annotation in a set."""
    word = Annotated[Literal["on", "off"], Words({"on": "it runs", "off": "it waits"})]
    assert len({word, word}) == 1

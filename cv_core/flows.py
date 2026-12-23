"""What the backend and the data platform share of the durable flows on Restate (Backboard row
`restate-flows`): how a message is declared, and how one is sent to a flow.

A flow is an object of the flows service (court-vision/gofer, `internal/flows`). A service tells it
something by posting to Restate's ingress, which saves the call and runs it:

    POST {ingress}/{Object}/{key}/{handler}         wait for the answer
    POST {ingress}/{Object}/{key}/{handler}/send    once Restate has it, don't wait
         idempotency-key: <the call's key>          the same key again returns the first answer
         x-cv-command: v1=<signature>               see `signature`

What each message holds is not here: a message lives in the code of the service that sends or serves
it (its `schemas/flows.py`), and the type registry (court-vision/typestry) writes the flows service's
Go types from that. This is what those files are written with. Nothing here does any I/O: each service
sends with its own HTTP client.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Any, Mapping
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict
from pydantic.annotated_handlers import GetJsonSchemaHandler
from pydantic_core import CoreSchema

SIGNATURE_HEADER = "x-cv-command"


class Message(BaseModel):
    """A field a reader doesn't know is ignored, so a writer may gain an optional one before every
    reader has it; one with a wrong or missing value is refused. A string under a field is its
    description in the contract."""

    model_config = ConfigDict(extra="ignore", frozen=True, use_attribute_docstrings=True)


@dataclass(frozen=True)
class Words:
    """What each word of a Literal means, for the contract (`x-enum-descriptions`, in the words' order).
    Writing the contract fails on a word that has no meaning here."""

    says: Mapping[str, str] = field(hash=False)     # a dict: FastAPI hashes what a parameter is annotated with

    def __get_pydantic_json_schema__(self, core: CoreSchema, handler: GetJsonSchemaHandler) -> dict[str, Any]:
        schema = handler(core)
        words = schema["enum"] if "const" not in schema else [schema["const"]]      # a Literal of one word
        schema["x-enum-descriptions"] = [self.says[word] for word in words]
        return schema


@dataclass(frozen=True)
class Command[In: Message, Out: Message]:
    """A handler of the flows service that a service calls through Restate's ingress, at
    /{object}/{key}/{handler}."""

    object: str
    handler: str
    takes: type[In]
    answers: type[Out]
    says: str


@dataclass(frozen=True)
class Request:
    """A command as it goes over the wire."""

    url: str
    body: bytes
    headers: dict[str, str]


def signature(token: str, obj: str, key: str | int, handler: str, body: bytes) -> str:
    """The signature that goes with a command: the HMAC-SHA256, under the pipeline token the services
    share, of "{object}/{key}/{handler}", a newline and the body exactly as sent.

    Restate's ingress takes calls from anything on the private network, so the flows service runs a
    command only with it (gofer's internal/flows/command.go checks it; both are tested on one vector).
    """
    mac = hmac.new(token.encode(), digestmod=hashlib.sha256)
    mac.update(f"{obj}/{key}/{handler}\n".encode())
    mac.update(body)
    return "v1=" + mac.hexdigest()


def request(ingress_url: str, token: str, command: Command, key: str | int, message: Message, *,
            idempotency_key: str, wait: bool = True) -> Request:
    """`command` with `message` to its object under `key`, signed and ready to post. The signature is over the
    key as it is, which is how the flow reads it back from Restate."""
    body = message.model_dump_json().encode()
    url = f"{ingress_url.rstrip('/')}/{command.object}/{quote(str(key), safe='')}/{command.handler}"
    return Request(url if wait else f"{url}/send", body, {
        "content-type": "application/json",
        "idempotency-key": idempotency_key,
        SIGNATURE_HEADER: signature(token, command.object, key, command.handler, body),
    })

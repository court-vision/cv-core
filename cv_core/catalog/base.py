"""
What the generated messages stand on (cv_core.catalog.messages): the base model, and the typed
handles for a command and a step.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from pydantic import BaseModel, ConfigDict


class Message(BaseModel):
    """A message of the catalog. A field a reader doesn't know is ignored, so a writer may gain an
    optional one before every reader has it; one with a wrong or missing value is refused."""

    model_config = ConfigDict(extra="ignore", frozen=True)


@dataclass(frozen=True)
class Command[In: Message, Out: Message]:
    """A handler the backend calls through Restate's ingress, at /{object}/{key}/{handler}."""

    object: str
    handler: str
    takes: type[In]
    answers: type[Out]


@dataclass(frozen=True)
class Step[Out: Message]:
    """One call a flow makes: POST `path` on `service`, answered in the envelope's `data`."""

    object: str
    name: str
    service: str
    path: str                            # {key} is the object's key
    takes: Optional[type[Message]]       # None: an empty body
    answers: type[Out]
    outcomes: tuple[str, ...]            # the answers' `outcome`s this step gives

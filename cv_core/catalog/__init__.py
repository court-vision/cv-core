"""
The catalog: every message that crosses a service on its way through Restate, typed once.

catalog.yaml is the source, written by hand; generate.py writes the pydantic models re-exported
here, the Go structs cron-runner uses, and catalog.json. The README's "The catalog" section has the
rules for changing one.
"""

from cv_core.catalog.base import Command, Message, Step  # noqa: F401
from cv_core.catalog.messages import *  # noqa: F401,F403

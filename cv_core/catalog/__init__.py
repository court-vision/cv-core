"""
The catalog: every message that crosses a service on its way through Restate, typed once.

catalog.yaml is the source, written by hand; generate.py writes messages.py (the pydantic models and
the typed commands and steps, which a service imports from there), the Go structs cron-runner uses,
and catalog.json. The README's "The catalog" section has the rules for changing one.

Nothing is imported here: the generator has to run when messages.py is missing or holds a merge
conflict.
"""

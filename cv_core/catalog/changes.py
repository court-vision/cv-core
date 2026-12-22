"""
What a change to the catalog would break for the side that hasn't deployed yet.

    python -m cv_core.catalog.changes <an older catalog.json>     exit 1 and a line for each

The two ends of a message deploy at different times, and Restate keeps commands and answers in its
journal across a deploy, so at any moment one end may be reading what an older or newer end wrote.
That holds up as long as a message only gains fields that may be left out, and as long as a handler
still runs the steps its journal recorded. Anything else is a new message or a new handler beside the
old one, which is marked `retired` once nothing new uses it and deleted once nothing in flight does.
CI runs this against the pull request's base.

What is only `planned` may change freely: nothing sends it yet.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional

CURRENT = Path(__file__).resolve().parent / "catalog.json"


def _live(entries: dict[str, Any]) -> Iterator[tuple[str, Any]]:
    return ((name, e) for name, e in entries.items() if not e.get("planned"))


def _gone(what: str, entry: dict[str, Any]) -> list[str]:
    return [] if entry.get("retired") else [f"{what} is gone: mark it retired first, and delete it once nothing in "
                                            "flight uses it"]


def _differs(what: str, old: dict[str, Any], new: dict[str, Any], parts: tuple[str, ...]) -> list[str]:
    return [f"{what}: `{part}` was {old.get(part)}, now {new.get(part)}" for part in parts
            if old.get(part) != new.get(part)]


def _lost(what: str, verb: str, old: Iterable[str], new: Iterable[str]) -> list[str]:
    lost = [v for v in old if v not in new]
    return [f"{what} no longer {verb} {', '.join(lost)}"] if lost else []


def breaks(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Every change from `old` to `new` that an end still on `old` (or a journal it wrote) can't take."""
    out: list[str] = []
    # The types and words that both ends still use. What is live never holds what is only planned.
    used = {f["of"] for name, m in _live(old["messages"]) if name in new["messages"] for f in m["fields"].values()} | {
        o["key"] for name, o in _live(old["objects"]) if name in new["objects"]}
    for name, t in old["types"].items():
        if name in used and name in new["types"]:       # a field or key that names another type says so below
            out += _differs(f"type {name}", t, new["types"][name], ("is",))
    for name, w in old["words"].items():
        if name in used and name not in new["words"]:   # a message may have taken the name, so no field says so
            out.append(f"{name} is no longer a set of words")
        elif name in used:
            out += _lost(name, "has", w["values"], new["words"][name]["values"])

    for name, m in _live(old["messages"]):
        now = new["messages"].get(name)
        if now is None:
            out += _gone(name, m)
            continue
        out += _differs(name, m, now, ("planned",))
        for field, f in m["fields"].items():
            if field not in now["fields"]:
                out.append(f"{name}.{field} is gone")
            else:
                out += _differs(f"{name}.{field}", f, now["fields"][field], ("of", "list", "optional", "default"))
        for field, f in now["fields"].items():
            if field not in m["fields"] and not f.get("optional") and "default" not in f:
                out.append(f"{name}.{field} is new and required: what is already written doesn't have it")

    for name, o in _live(old["objects"]):
        now = new["objects"].get(name)
        if now is None:
            if not all(h.get("retired") for h in o["handlers"].values()):
                out += _gone(name, {})
            continue
        out += _differs(name, o, now, ("key", "planned"))
        for handler, h in o["handlers"].items():
            what = f"{name}.{handler}"
            if handler not in now["handlers"]:
                out += _gone(what, h)
                continue
            out += _differs(what, h, now["handlers"][handler], ("door", "takes", "answers"))
            if h["steps"] != now["handlers"][handler]["steps"]:
                out.append(f"{what} runs other steps: a call in flight replays its journal against them, so this is "
                           "a new handler under a new name")
        for step, s in o["steps"].items():
            what = f"{name}'s step {step}"
            if step not in now["steps"]:
                out += _gone(what, s)
            else:
                out += _differs(what, s, now["steps"][step], ("service", "path", "takes", "answers"))
                out += _lost(what, "answers", s.get("outcomes") or (), now["steps"][step].get("outcomes") or ())

    for name, c in _live(old["clocks"]):
        if name not in new["clocks"]:
            out += _gone(f"clock {name}", c)
        else:
            out += _differs(f"clock {name}", c, new["clocks"][name], ("service", "path", "answers", "planned"))
    return out


def main(argv: Optional[list[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m cv_core.catalog.changes <an older catalog.json>", file=sys.stderr)
        return 2
    found = breaks(json.loads(Path(args[0]).read_text()), json.loads(CURRENT.read_text()))
    for line in found:
        print(line, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

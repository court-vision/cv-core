"""
Writes the code each side of a message uses, from catalog.yaml.

    python -m cv_core.catalog.generate            write the files
    python -m cv_core.catalog.generate --check    exit 1 if one is behind the YAML (CI)

    cv_core/catalog/messages.py     pydantic models, and the typed commands and steps (backend, data-platform)
    cv_core/catalog/catalog.json    the whole catalog as data, with a JSON Schema per message
    go/catalog/catalog_gen.go       structs, words and paths (cron-runner's flows and clocks)
    go/catalog/catalog.json         the same data, for Go tests

Needs PyYAML (the `dev` extra); nothing that runs in a service imports this module.
"""

from __future__ import annotations

import json
import re
import sys
import textwrap
from pathlib import Path
from typing import Any, Iterable, Optional

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "catalog.yaml"
GO = HERE.parent.parent / "go" / "catalog"

NAME = re.compile(r"[A-Z][A-Za-z0-9]*")
FIELD = re.compile(r"[a-z][a-z0-9]*(_[a-z0-9]+)*")

# What a type `is`: its Python, Go and JSON Schema forms, and the only default Go reads the same (a
# Go field left out of a message holds its type's zero value, so any other default would be lost).
PRIMITIVES: dict[str, dict[str, Any]] = {
    "string": {"py": "str", "go": "string", "schema": {"type": "string"}, "zero": ""},
    "bool": {"py": "bool", "go": "bool", "schema": {"type": "boolean"}, "zero": False},
    "id": {"py": "int", "go": "int", "schema": {"type": "integer", "exclusiveMinimum": 0}},
    "date": {"py": "date", "go": "string", "schema": {"type": "string", "format": "date"}},
    "time": {"py": "AwareDatetime", "go": "time.Time", "schema": {"type": "string", "format": "date-time"}},
    "object": {"py": "dict[str, Any]", "go": "json.RawMessage", "schema": {"type": "object"}},
}


class CatalogError(ValueError):
    """catalog.yaml says something the generator can't write code for."""


# ------------------------------- the source, read and checked ------------------------------- #


def _need(ok: Any, where: str, why: str) -> None:
    if not ok:
        raise CatalogError(f"{where}: {why}")


def _keys(where: str, got: Any, allowed: Iterable[str], required: Iterable[str] = ("says",)) -> None:
    _need(isinstance(got, dict), where, "is not a mapping")
    unknown, missing = sorted(set(got) - set(allowed)), sorted(set(required) - set(got))
    _need(not unknown, where, f"unknown {', '.join(unknown)}")
    _need(not missing, where, f"without {', '.join(missing)}")


def read(source: dict[str, Any]) -> dict[str, Any]:
    """The catalog as plain data (what catalog.json holds): every name resolved, and the parts that
    refer to each other checked. Raises CatalogError with the place and the reason."""
    _keys("catalog", source, ("types", "words", "messages", "objects", "clocks"), ("types", "messages"))
    types, words, messages = source["types"], source.get("words") or {}, source["messages"]
    for name, t in types.items():
        _keys(f"type {name}", t, ("is", "says"), ("is",))
        _need(FIELD.fullmatch(name), f"type {name}", "is not lower_case")
        _need(t["is"] in PRIMITIVES, f"type {name}", f"is {t['is']}, not one of {', '.join(PRIMITIVES)}")
        _need(t["is"] != "id" or t.get("says"), f"type {name}", "an id has to say whose")
    for name, w in words.items():
        _keys(f"words {name}", w, ("says", "values"), ("says", "values"))
        _need(all(FIELD.fullmatch(v) for v in w["values"]), f"words {name}", "a value is not lower_case")
    for name in [*words, *messages]:
        _need(NAME.fullmatch(name), name, "is not a CamelCase name")
    _need(not set(words) & set(messages), "catalog", "a message and a set of words share a name")

    out: dict[str, Any] = {"types": types, "words": words, "messages": {}, "objects": {}, "clocks": {}}
    for name, m in messages.items():
        out["messages"][name] = _message(name, m, types, words, messages)
    for name, m in out["messages"].items():
        m["schema"] = _schema(name, out)

    def uses(where: str, spec: dict[str, Any], planned: bool) -> None:
        for part in ("takes", "answers"):
            used = spec.get(part)
            _need(used is None or used in messages, where, f"{part} {used}, which is not a message")
            _need(planned or used is None or not messages[used].get("planned"), where,
                  f"is live and {part} {used}, which is only planned")

    for name, o in (source.get("objects") or {}).items():
        _keys(f"object {name}", o, ("says", "key", "handlers", "steps", "planned"), ("says", "key", "handlers", "steps"))
        _need(NAME.fullmatch(name), f"object {name}", "is not a CamelCase name")
        _need(o["key"] in types, f"object {name}", f"its key is {o['key']}, which is not a type")
        planned = bool(o.get("planned"))
        for step, s in o["steps"].items():
            where = f"step {name}.{step}"
            _keys(where, s, ("says", "service", "path", "takes", "answers", "outcomes", "retired"),
                  ("says", "service", "path", "answers"))
            uses(where, s, planned)
            _need(s["path"].startswith("/") and s["path"].count("{key}") == 1, where, "its path needs {key} once")
            field = out["messages"][s["answers"]]["fields"].get("outcome")
            known = words.get(field["of"], {}).get("values", {}) if field else {}
            strange = sorted(set(s.get("outcomes") or ()) - set(known))
            _need(not strange, where, f"answers {', '.join(strange)}, which {s['answers']} can't say")
        for handler, h in o["handlers"].items():
            where = f"handler {name}.{handler}"
            _keys(where, h, ("says", "door", "takes", "answers", "steps", "retired"), ("says", "door", "steps"))
            _need(h["door"] in ("command", "timer"), where, f"its door is {h['door']}, not command or timer")
            _need(h["door"] != "command" or ("takes" in h and "answers" in h), where, "a command takes and answers")
            uses(where, h, planned)
            _need(set(h["steps"]) <= set(o["steps"]), where, "names a step the object doesn't have")
        unused = set(o["steps"]) - {s for h in o["handlers"].values() for s in h["steps"]}
        _need(not unused, f"object {name}", f"no handler runs {', '.join(sorted(unused))}")
        out["objects"][name] = o
    for name, c in (source.get("clocks") or {}).items():
        _keys(f"clock {name}", c, ("says", "service", "path", "answers", "planned", "retired"),
              ("says", "service", "path", "answers"))
        uses(f"clock {name}", c, bool(c.get("planned")))
        out["clocks"][name] = c
    return out


def _message(name: str, m: dict[str, Any], types: dict, words: dict, messages: dict) -> dict[str, Any]:
    _keys(name, m, ("says", "fields", "example", "planned", "retired"), ("says", "fields", "example"))
    fields: dict[str, Any] = {}
    for field, f in m["fields"].items():
        where = f"{name}.{field}"
        _keys(where, f, ("of", "says", "optional", "default", "list"), ("of", "says"))
        _need(FIELD.fullmatch(field), where, "is not lower_case")
        _need(f["of"] in types or f["of"] in words or f["of"] in messages, where,
              f"is of {f['of']}, which is not a type, a set of words or a message")
        _need(not (f["of"] in messages and messages[f["of"]].get("planned") and not m.get("planned")), where,
              f"is of {f['of']}, which is only planned")
        if "default" in f:
            _need(not f.get("optional") and not f.get("list"), where, "has a default, so it can't be optional or a list")
            zero = PRIMITIVES[types[f["of"]]["is"]].get("zero") if f["of"] in types else None
            _need(zero is not None and type(f["default"]) is type(zero) and f["default"] == zero, where,
                  "its default has to be its type's empty value (Go reads a field left out as that)")
        fields[field] = f
    missing = [k for k, f in fields.items() if k not in m["example"] and not f.get("optional") and "default" not in f]
    _need(not missing, name, f"its example is without {', '.join(missing)}")
    strange = [k for k in m["example"] if k not in fields]
    _need(not strange, name, f"its example has {', '.join(strange)}, which it doesn't")
    return {**m, "fields": fields}


def _schema(name: str, catalog: dict[str, Any]) -> dict[str, Any]:
    """The JSON Schema (2020-12) of a message, with the messages and words it uses under $defs."""
    defs: dict[str, Any] = {}

    def of(used: str) -> dict[str, Any]:
        if used in catalog["types"]:
            return dict(PRIMITIVES[catalog["types"][used]["is"]]["schema"])
        if used not in defs:
            defs[used] = {}   # taken, so a message that holds itself ends here
            defs[used] = ({"enum": list(catalog["words"][used]["values"])} if used in catalog["words"]
                          else shape(used))
        return {"$ref": f"#/$defs/{used}"}

    def shape(used: str) -> dict[str, Any]:
        fields = catalog["messages"][used]["fields"]
        properties = {}
        for field, f in fields.items():
            one = {"type": "array", "items": of(f["of"])} if f.get("list") else of(f["of"])
            properties[field] = {"anyOf": [one, {"type": "null"}]} if f.get("optional") else one
        return {"type": "object", "properties": properties,
                "required": [k for k, f in fields.items() if not f.get("optional") and "default" not in f]}

    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": name, **shape(name)}
    return {**schema, "$defs": defs} if defs else schema


# ------------------------------- Python ------------------------------- #


def _camel(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_"))


def _sentence(says: str) -> str:
    says = " ".join(says.split())
    return says if says.endswith((".", "?", "!")) else says + "."


def _doc(spec: dict[str, Any]) -> str:
    """What an entry says, and whether it's in use."""
    if spec.get("planned"):
        return f"{_sentence(spec['says'])} Planned for {spec['planned']}: nothing sends it yet."
    if spec.get("retired"):
        return f"{_sentence(spec['says'])} Retired: {_sentence(spec['retired'])}"
    return _sentence(spec["says"])


def _uses(catalog: dict[str, Any], name: str) -> set[str]:
    return {f["of"] for f in catalog["messages"][name]["fields"].values()}


def _ordered(catalog: dict[str, Any]) -> list[str]:
    """The messages, each after the ones it holds (Python reads a class body once, top down)."""
    done: list[str] = []

    def add(name: str, above: tuple[str, ...]) -> None:
        _need(name not in above, name, "holds itself")
        for used in catalog["messages"][name]["fields"].values():
            if used["of"] in catalog["messages"]:
                add(used["of"], (*above, name))
        if name not in done:
            done.append(name)

    for name in catalog["messages"]:
        add(name, ())
    return done


def _used_types(catalog: dict[str, Any], *, ids: bool = False) -> list[str]:
    used = {of for name in catalog["messages"] for of in _uses(catalog, name)}
    return [t for t, spec in catalog["types"].items() if t in used and (not ids or spec["is"] == "id")]


def python(catalog: dict[str, Any]) -> str:
    ids = _used_types(catalog, ids=True)

    def hint(of: str) -> str:
        if of in catalog["words"] or of in catalog["messages"]:
            return of
        return f"{_camel(of)}Id" if of in ids else PRIMITIVES[catalog["types"][of]["is"]]["py"]

    body: list[str] = []
    for of in ids:
        body += _comment("#", catalog["types"][of]["says"], ""), f"{_camel(of)}Id = Annotated[int, Field(gt=0)]"
    body += ["", ""]
    for name, w in catalog["words"].items():
        body += [_comment("#", _sentence(w["says"]), ""), f"{name} = Literal["]
        body += [f'    "{v}",{_pad(v, w["values"])}  # {says}' for v, says in w["values"].items()]
        body += ["]", "", ""]
    for name in _ordered(catalog):
        m = catalog["messages"][name]
        doc = textwrap.wrap(_doc(m), 100, break_on_hyphens=False)
        body += [f"class {name}(Message):", '    """' + "\n    ".join(doc) + '"""', ""]
        for field, f in m["fields"].items():
            of = f"list[{hint(f['of'])}]" if f.get("list") else hint(f["of"])
            tail = ""
            if f.get("optional"):
                of, tail = f"Optional[{of}]", " = None"
            elif "default" in f:
                tail = f" = {f['default']!r}"
            body += [_comment("#", f["says"], "    "), f"    {field}: {of}{tail}"]
        body += ["", ""]
    commands, steps = [], []
    for obj, o in catalog["objects"].items():
        for handler, h in o["handlers"].items():
            if h["door"] == "command":
                commands += [_comment("#", _doc(h), ""),
                             f"{_const(obj, handler)} = Command({_q(obj)}, {_q(handler)}, {h['takes']}, {h['answers']})"]
        for step, s in o["steps"].items():
            const = f"{_const(obj, step)}_STEP"
            steps += [const]
            outcomes = "".join(f"{_q(o)}, " for o in s.get("outcomes") or ())
            commands += [_comment("#", _doc(s), ""), f"{const} = Step(",
                         f"    {_q(obj)}, {_q(step)}, {_q(s['service'])}, {_q(s['path'])},",
                         f"    {s.get('takes')}, {s['answers']}, ({outcomes.rstrip() if outcomes.count(',') == 1 else outcomes[:-2]}),",
                         ")"]
    names = [f"{_camel(of)}Id" for of in ids] + [*catalog["words"], *_ordered(catalog)]
    names += [_const(obj, handler) for obj, o in catalog["objects"].items()
              for handler, h in o["handlers"].items() if h["door"] == "command"] + steps + ["STEPS"]
    body += [*commands, "", "# Every step, for a service to check its routes against.",
             "STEPS: tuple[Step, ...] = (", *(f"    {c}," for c in steps), ")", "",
             "__all__ = [", *(f"    {_q(n)}," for n in names), "]"]

    text = "\n".join(body)
    typing = [n for n in ("Annotated", "Any", "Literal", "Optional") if re.search(rf"\b{n}\b", text)]
    pydantic = [n for n in ("AwareDatetime", "Field") if re.search(rf"\b{n}\b", text)]
    head = ['"""', "Generated from catalog.yaml by `python -m cv_core.catalog.generate`. Do not edit.", '"""', "",
            *(["from datetime import date"] if re.search(r"\bdate\b(?!_)", text) else []),
            *([f"from typing import {', '.join(typing)}"] if typing else []), "",
            *([f"from pydantic import {', '.join(pydantic)}", ""] if pydantic else []),
            "from cv_core.catalog.base import Command, Message, Step", "", ""]
    return "\n".join(head) + text + "\n"


def _q(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def _pad(value: str, values: Iterable[str]) -> str:
    return " " * (max(map(len, values)) - len(value))


def _const(obj: str, name: str) -> str:
    return f"{re.sub(r'(?<!^)(?=[A-Z])', '_', obj)}_{name}".upper()


def _comment(mark: str, says: str, indent: str) -> str:
    lines = textwrap.wrap(" ".join(says.split()), 104 - len(indent), break_on_hyphens=False)
    return "\n".join(f"{indent}{mark} {line}" for line in lines)


# ------------------------------- Go ------------------------------- #

INITIALISMS = {"id": "ID", "nba": "NBA", "espn": "ESPN", "api": "API"}


def _go_name(name: str) -> str:
    return "".join(INITIALISMS.get(part, part.capitalize()) for part in name.split("_"))


def go(catalog: dict[str, Any]) -> str:
    ids = _used_types(catalog, ids=True)

    def hint(of: str) -> str:
        if of in catalog["words"] or of in catalog["messages"]:
            return of
        return f"{_go_name(of)}ID" if of in ids else PRIMITIVES[catalog["types"][of]["is"]]["go"]

    body: list[str] = []
    for of in ids:
        body += [_comment("//", f"{_go_name(of)}ID is {catalog['types'][of]['says']}.", ""),
                 f"type {_go_name(of)}ID int", ""]
    for name, w in catalog["words"].items():
        body += [_comment("//", f"{name}: {_sentence(w['says'])}", ""), f"type {name} string", "", "const ("]
        for i, (v, says) in enumerate(w["values"].items()):
            body += [*([""] if i else []), _comment("//", says, "\t"), f'\t{name}{_go_name(v)} {name} = "{v}"']
        body += [")", ""]
    for name, m in catalog["messages"].items():
        body += [_comment("//", f"{name}: {_doc(m)}", ""), f"type {name} struct {{"]
        for i, (field, f) in enumerate(m["fields"].items()):
            of = hint(f["of"])
            tag = field
            if f.get("list"):
                of = f"[]{of}"
            if f.get("optional"):
                tag += ",omitempty"
                if not of.startswith("[]") and of != "json.RawMessage":   # these are nil when left out already
                    of = f"*{of}"
            says = f["says"] + (" (YYYY-MM-DD)" if catalog["types"].get(f["of"], {}).get("is") == "date" else "")
            body += [*([""] if i else []), _comment("//", says, "\t"), f'\t{_go_name(field)} {of} `json:"{tag}"`']
        body += ["}", ""]
    for obj, o in catalog["objects"].items():
        body += [_comment("//", f"{obj}Object is the object's name in Restate: {_sentence(o['says'])}", ""),
                 f'const {obj}Object = "{obj}"', "", f"// {obj}'s handlers.", "const ("]
        for i, (handler, h) in enumerate(o["handlers"].items()):
            door = {"command": "A command.", "timer": "A timer: only the object calls it."}[h["door"]]
            body += [*([""] if i else []), _comment("//", f"{_doc(h)} {door}", "\t"),
                     f'\t{obj}{_go_name(handler)}Handler = "{handler}"']
        body += [")", "",
                 _comment("//", f"{obj}Handlers is every one of them, for the service that serves the object to check "
                                "itself against.", ""),
                 f"var {obj}Handlers = []string{{" +
                 ", ".join(f"{obj}{_go_name(handler)}Handler" for handler in o["handlers"]) + "}", ""]
        for step, s in o["steps"].items():
            func = f"{obj}{_go_name(step)}Path"
            before, after = s["path"].split("{key}")
            call = f'"{before}" + key + "{after}"' if after else f'"{before}" + key'
            body += [_comment("//", f"{func} is the {step} step's route on the {s['service']}. {_doc(s)}", ""),
                     f"func {func}(key string) string {{", f"\treturn {call}", "}", ""]
    text = "\n".join(body).rstrip("\n")
    needs = [f'"{package}"' for package, name in (("encoding/json", "json."), ("time", "time.Time")) if name in text]
    imports = [f"import {needs[0]}", ""] if len(needs) == 1 else \
        ["import (", *(f"\t{package}" for package in needs), ")", ""] if needs else []
    return "\n".join(["// Code generated from cv_core/catalog/catalog.yaml by `python -m cv_core.catalog.generate`. "
                      "DO NOT EDIT.", "", "package catalog", "", *imports, text, ""])


# ------------------------------- files ------------------------------- #


def outputs(catalog: dict[str, Any]) -> dict[Path, str]:
    data = json.dumps(catalog, indent=2, ensure_ascii=False) + "\n"
    return {HERE / "messages.py": python(catalog), HERE / "catalog.json": data,
            GO / "catalog_gen.go": go(catalog), GO / "catalog.json": data}


def load(path: Path = SOURCE) -> dict[str, Any]:
    import yaml

    return read(yaml.safe_load(path.read_text()))


def main(argv: Optional[list[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args not in ([], ["--check"]):
        print("usage: python -m cv_core.catalog.generate [--check]", file=sys.stderr)
        return 2
    try:
        files = outputs(load())
    except CatalogError as exc:
        print(f"catalog.yaml: {exc}", file=sys.stderr)
        return 1
    behind = [p for p, text in files.items() if not p.exists() or p.read_text() != text]
    if args:
        for p in behind:
            print(f"{p.name} is behind catalog.yaml: run `python -m cv_core.catalog.generate`", file=sys.stderr)
        return 1 if behind else 0
    for p in behind:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(files[p])
        print(f"wrote {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

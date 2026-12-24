"""Executable application contracts. All evaluation is in memory."""

import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, TypeAlias

from fjell_schema import Record, identity, parent, snapshot

Row: TypeAlias = list[Any]
Answers: TypeAlias = dict[str, list[Row]]
MAX = 9007199254740991


class ContractError(ValueError):
    def __init__(self, code: str = "CONTRACT"):
        super().__init__(code)
        self.code = code


def _check(ok: object, code: str = "CONTRACT") -> None:
    if not ok:
        raise ContractError(code)


def _integer(x: Any) -> bool:
    return (type(x) is int or (type(x) is float and x.is_integer())) and abs(x) <= MAX


def _list(rows: Any, width: int) -> bool:
    return isinstance(rows, list) and all(
        isinstance(r, list)
        and len(r) == width
        and all(
            x is None
            or isinstance(x, bool)
            or _integer(x)
            or (isinstance(x, str) and not re.search(r"[\x00\ud800-\udfff]", x))
            for x in r
        )
        for r in rows
    )


def _token(row: Row) -> str:
    return json.dumps(
        [int(x) if _integer(x) else x for x in row], separators=(",", ":"), ensure_ascii=False
    )


@dataclass(frozen=True)
class _Path:
    steps: list[str]
    terminal: str


def _path(d: Record, kt: str, raw: Any, amount: bool = False) -> _Path:
    _check(isinstance(raw, str))
    *steps, terminal = raw.split(".")
    _check(len(steps) <= 8)
    for step in steps:
        spec = d["items"][kt]
        if step == "^" and spec["parents"]:
            kt = spec["parents"][0]
        elif step.startswith("@") and step[1:] in spec["refs"]:
            kt = spec["refs"][step[1:]]
        else:
            raise ContractError()
    f = d["items"][kt]["fields"].get(terminal)
    _check(
        (f and f["type"] == "integer" and not f.get("nullable"))
        if amount
        else (f or terminal in ["$pk", "$id", "$deleted"])
    )
    return _Path(steps, terminal)


@dataclass(frozen=True)
class _Rule:
    name: str
    source: str
    op: str
    paths: list[_Path]
    value: _Path | None
    expected: list[Row]


def _compile(d: Record, raw: Any) -> list[_Rule]:
    _check(
        isinstance(raw, dict)
        and raw.keys() == {"format", "domain", "version", "checks"}
        and raw["format"] == "fjell.contract/1"
        and raw["domain"] == d["name"]
        and _integer(raw["version"])
        and raw["version"] == d["version"]
        and isinstance(raw["checks"], list)
        and 0 < len(raw["checks"]) <= 128
    )
    used: set[str] = set()
    out: list[_Rule] = []
    for c in raw["checks"]:
        _check(
            isinstance(c, dict)
            and c.keys()
            == {"name", "op", "from", "columns", "expected"}
            | ({"value"} if c.get("op") == "sum" else set())
        )
        name, op, kt, cols, expected = (
            c["name"],
            c["op"],
            c["from"],
            c["columns"],
            c["expected"],
        )
        _check(
            isinstance(name, str)
            and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", name)
            and name not in used
            and isinstance(kt, str)
            and kt in d["items"]
        )
        used.add(name)
        _check(
            op in ["count", "sum", "rows"]
            and isinstance(cols, list)
            and len(cols) <= 32
            and (op != "rows" or cols)
            and all(isinstance(p, str) for p in cols)
            and len(set(cols)) == len(cols)
        )
        _check(_list(expected, len(cols) + int(op != "rows")))
        if op != "rows":
            _check(
                all(_integer(row[-1]) and (op != "count" or row[-1] >= 0) for row in expected)
            )
        out.append(
            _Rule(
                name,
                kt,
                op,
                [_path(d, kt, p) for p in cols],
                _path(d, kt, c["value"], True) if op == "sum" else None,
                expected,
            )
        )
    return out


def _lookup(row: Record, path: _Path, index: dict[str, Record]) -> Any:
    for s in path.steps:
        key = parent(row["key"]) if s == "^" else row["refs"][s[1:]]["key"]
        row = index[identity(key)]
    if path.terminal == "$pk":
        return row["key"]["pk"]
    if path.terminal == "$id":
        return identity(row["key"])
    if path.terminal == "$deleted":
        return row["events"]["deleted"]["at"] is not None
    return row[path.terminal]


def facts(d: Record, raw: Any, contract: Any) -> Answers:
    """Compute a multiset for each named question, including any tombstones."""
    rules = _compile(d, contract)
    rows = snapshot(d, raw)
    index = {identity(r["key"]): r for r in rows}
    answers: Answers = {}
    for rule in rules:
        out: list[Row] = []
        groups: dict[str, int] = {} if rule.paths else {"[]": 0}
        for row in rows:
            if row["key"]["kt"] != rule.source:
                continue
            values = [_lookup(row, p, index) for p in rule.paths]
            if rule.op == "rows":
                out.append(values)
            else:
                token = _token(values)
                groups[token] = groups.get(token, 0) + (
                    int(_lookup(row, rule.value, index)) if rule.value else 1
                )
        for token, n in groups.items():
            _check(abs(n) <= MAX, "OVERFLOW")
            out.append([*json.loads(token), n])
        answers[rule.name] = sorted(out, key=_token)
    return answers


def verify(d: Record, contract: Any, answers: Any) -> Record:
    """Validate even independently obtained answers. No values in the report."""
    rules = _compile(d, contract)
    _check(isinstance(answers, dict) and answers.keys() == {c.name for c in rules}, "ANSWER")
    checks = []
    for c in rules:
        actual = answers[c.name]
        _check(_list(actual, len(c.paths) + int(c.op != "rows")), "ANSWER")
        a, b = Counter(map(_token, c.expected)), Counter(map(_token, actual))
        checks.append(
            {
                "name": c.name,
                "ok": a == b,
                "missing": (a - b).total(),
                "unexpected": (b - a).total(),
            }
        )
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


def audit(d: Record, raw: Any, contract: Any) -> Record:
    return verify(d, contract, facts(d, raw, contract))


def compare(d: Record, before: Any, after: Any) -> Record:
    """Independent full-record comparison, ignoring array order at the root."""

    def index(raw: Any) -> dict[str, Record]:
        return {identity(r["key"]): r for r in snapshot(d, raw)}

    a, b = index(before), index(after)
    both = a.keys() & b.keys()
    changed = sum(a[t] != b[t] for t in both)
    return {
        "ok": a == b,
        "added": len(b.keys() - a.keys()),
        "removed": len(a.keys() - b.keys()),
        "changed": changed,
        "unchanged": len(both) - changed,
    }

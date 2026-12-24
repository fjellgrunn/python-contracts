import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fjell_schema import Invalid, domain, identity

from fjell_contracts import ContractError, audit, compare, facts, verify


def load(n):
    return json.loads((Path(__file__).parents[1] / "fixtures" / (n + ".json")).read_text())


d = domain(load("cup"))
before = load("cup-items")
rows = load("cup-transfer")
rules = load("cup-contract")
ledger = domain(load("ledger"))
entries = load("ledger-items")
lr = load("ledger-contract")


def test_transfer():
    assert facts(d, before, rules) == facts(d, rows, rules)
    assert audit(d, rows, rules)["ok"]
    assert compare(d, before, rows) == dict(
        ok=False, added=1, removed=0, changed=1, unchanged=26
    )
    assert compare(d, rows, before)["removed"] == 1
    assert compare(d, rows, rows[::-1])["ok"]


def test_historical_sql():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(
            "create table reg(id text primary key,club text,player text,ended text);create table app(match_id text,reg text,goals int);"
        )
        for r in rows:
            if r["key"]["kt"] == "registration":
                db.execute(
                    "insert into reg values(?,?,?,?)",
                    (
                        identity(r["key"]),
                        r["key"]["loc"][1]["lk"],
                        identity(r["refs"]["player"]["key"]),
                        r["end"],
                    ),
                )
            if r["key"]["kt"] == "appearance":
                db.execute(
                    "insert into app values(?,?,?)",
                    (
                        r["key"]["loc"][0]["lk"],
                        identity(r["refs"]["registration"]["key"]),
                        r["goals"],
                    ),
                )
        answers = facts(d, rows, rules)
        answers["score"] = [
            list(row)
            for row in db.execute(
                "select match_id, club, sum(goals) from app join reg on app.reg=reg.id group by match_id,club"
            )
        ]
        assert verify(d, rules, answers)["ok"]
        answers["score"] = [
            list(row)
            for row in db.execute(
                "select match_id,today.club,sum(goals) from app join reg then_reg on app.reg=then_reg.id join reg today on today.player=then_reg.player and today.ended is null group by match_id,today.club"
            )
        ]
        result = verify(d, rules, answers)
        assert result["checks"][0] == {
            "name": "score",
            "ok": False,
            "missing": 2,
            "unexpected": 2,
        }
        assert "Mina" not in str(result)


def test_wrong_scorer():
    data = load("cup-transfer")
    a, b, *_ = [r for r in data if r["key"]["kt"] == "appearance"]
    a["goals"], b["goals"] = 0, 1
    assert [c["ok"] for c in audit(d, data, rules)["checks"]] == [True, False, True]
    assert compare(d, rows, data)["changed"] == 2


def test_answer_types():
    a = facts(ledger, entries, lr)
    assert a["balances"] == [["acct-7", "USD", -3550]]
    assert facts(ledger, [], lr)["entries"] == [[0]]
    a["postings"].reverse()
    assert verify(ledger, lr, a)["ok"]
    a["postings"][1][0] = False
    assert not verify(ledger, lr, a)["ok"]
    a["postings"][1] = a["postings"][0]
    assert verify(ledger, lr, a)["checks"][1]["unexpected"] == 1
    with pytest.raises(ContractError, match="ANSWER"):
        verify(ledger, lr, {})
    with pytest.raises(Invalid):
        audit(ledger, entries[:-1], lr)


@pytest.mark.parametrize(
    "diff",
    [
        {"value": "currency"},
        {"value": "@lost.name"},
        {"columns": ["^.^.^.$id", "currency"]},
        {"op": "avg"},
        {"columns": ["$id", "$id"]},
        {"expected": [[1]]},
    ],
)
def test_atomic_rejection(diff):
    c = load("ledger-contract")
    c["checks"][0].update(diff)
    with pytest.raises(ContractError):
        facts(ledger, [], c)


def test_overflow():
    c = load("ledger-contract")
    c["checks"][1]["columns"] = ["$id", "$deleted", "$pk", "currency"]
    assert facts(ledger, entries, c)["postings"][0][1] is False
    data = load("ledger-items")
    data[2]["amountMinor"] = 9007199254740991
    data[3]["amountMinor"] = 1
    with pytest.raises(ContractError, match="OVERFLOW"):
        audit(ledger, data, lr)


def test_portable_group_order_and_integral_answers():
    changed = load("ledger-items")
    expenses = [r for r in changed if r["key"]["kt"] == "entry"]
    expenses[0]["category"] = "🚲"
    expenses[1]["category"] = "\ue000"
    ordered = [["\ue000", -2300], ["🚲", -1250]]
    rule = lr | {
        "checks": [
            {
                "name": "groups",
                "op": "sum",
                "from": "entry",
                "columns": ["category"],
                "value": "amountMinor",
                "expected": ordered,
            }
        ]
    }
    assert facts(ledger, changed, rule)["groups"] == ordered
    assert facts(ledger, changed[::-1], rule)["groups"] == ordered
    other = load("ledger-items")
    other[2]["key"]["pk"] = -0.0
    other[2]["amountMinor"] = -1250.0
    got = facts(ledger, other, lr)
    assert type(got["postings"][0][0]) is int
    assert type(got["postings"][0][-1]) is int
    assert verify(ledger, lr, got)["ok"]
    assert compare(ledger, entries, other)["ok"]

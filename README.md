# fjell-contracts · Python

Compare a candidate snapshot and observed API results with independent expectations. Distinguish a changed record from a changed query response.

[Source release 0.1.0](https://github.com/fjellgrunn/python-contracts/tree/1318a917e36d4bb5a64c1a18084a320f49326063) · [Tests](tests) · [Integration checks](docs/playbooks.md)

## Check query results

Group entries by account and currency. Check both the posting count and the total amount in minor units. Swapping the parents of equal-value postings can preserve every total. An independent check of each posting and its parent detects that change.

**Public API** · `facts`, `verify`, `audit`, `compare`

## Install in an application

Use Python 3.11 or later with Git. Run this in a virtual environment.

```sh
python -m pip install 'fjell-contracts @ git+https://github.com/fjellgrunn/python-contracts@1318a917e36d4bb5a64c1a18084a320f49326063'
```

[API reference](https://getfjell.com/contracts.html?language=python) · [Diagram](https://getfjell.com/diagrams.html?language=python#flow-contracts) · [Dependencies](https://getfjell.com/architecture.html?language=python#part-contracts)

**Source release 0.1.0** · [Specification](https://github.com/fjellgrunn/specification) · [Conformance](https://github.com/fjellgrunn/conformance) · [Playbook](docs/playbooks.md) · [Agent guide](AGENTS.md) · [TypeScript](https://github.com/fjellgrunn/contracts) · [Rust](https://github.com/fjellgrunn/rust-contracts)

## Run locally

Python 3.11+ and pip in a fresh virtual environment. Git is required for pinned source dependencies. Run at the repository root.

```sh
python -m pip install -e ".[dev]"
ruff check src tests && ruff format --check src tests
mypy src && python -m pytest && python examples/demo.py && python -m build
```

```python
from fjell_contracts import audit, compare, verify
storage = compare(d, source_rows, restored_rows)
computed = audit(d, restored_rows, contract)
actual = verify(d, contract, answers_from_api)
```
See [the working example](examples/demo.py).

## Read the fixtures

[Ledger](fixtures/ledger-contract.json) verifies the account balance in minor units grouped by account and currency, individual postings and the count. Compare the [domain](fixtures/ledger.json) with the contract before changing a query.

[Historical references](fixtures/cup-contract.json) compares [27 starting Items](fixtures/cup-items.json) with [28 after a change](fixtures/cup-transfer.json). One record is closed and one added. All three historical results must remain unchanged. In the negative example, changing the reference preserves the total but produces two missing tuples and two unexpected tuples.

## Contract version 1

A contract pins `format: "fjell.contract/1"`, application `domain` and `version`.
It contains 1–128 uniquely named checks. Each check has `from` (source kind),
`name`, `op`, `columns` and `expected`. A sum also has `value`. Each path
follows at most eight edges. Use `^` for the immediate parent, `@label` for a
named reference, then a field or `$pk`, `$id` (complete identity token) or
`$deleted`. Separate steps with periods. All source rows, including tombstones,
participate. Bound and authorize the complete input before calling.

| Operation | Columns (≤ 32) | Answer tuples |
| --- | --- | --- |
| `rows` | One or more distinct paths | Selected values with duplicates retained |
| `count` | Grouping paths | Group values then count |
| `sum` | Grouping paths | Group values then sum of a non-null integer path |

Ungrouped counts and sums return zero on empty input. Grouped aggregates on
empty input return no groups. Totals outside the safe integer range fail.
`facts` returns named row arrays sorted by compact JSON UTF-8 bytes for
display. `verify` compares typed multisets, independent of order. `audit`
evaluates and verifies together. `compare` counts full snapshots by typed
key and content. A success in one does not imply a success in the other.
Reports contain names and counts only. Treat raw facts as sensitive.

These are explicit application acceptance criteria. Review expected tuples
independently. Deriving both sides from the same potentially incorrect reader
can conceal an error.

The synthetic Cup and Ledger records are adapted from [example-team](https://github.com/fjellgrunn/example-team/tree/785acd728d555d5a5e91841f5bb22b3ba64e72cc/fixtures) under Apache-2.0.

# Fjell Contracts playbook · Python

1. Freeze a small closed snapshot and independently review the expected facts.
2. Run `compare` on the full snapshots. Investigate every change even when the
   business answer is unchanged. Record planned changes separately.
3. Run `verify` on the actual result. Substitute a current relationship for the historical key in a test join. Check the incorrect projection fails, even when the SQL query succeeds. See the [SQLite test](https://github.com/fjellgrunn/python-contracts/blob/main/tests/test_contracts.py).
4. Swap two reference assignments while preserving a total. Require the row-level check to fail and the total check to pass. Preserve the original fixtures. Add a separate fixture for each requirement.

## Verify in a clean checkout

```sh
python -m pip install -e ".[dev]"
ruff check src tests && ruff format --check src tests
mypy src && python -m pytest && python examples/demo.py && python -m build
```

Record the revision and versions used. Keep real customer records and connection
strings out of reports. When the expected behavior changes, add a small failing
fixture to [Conformance](https://github.com/fjellgrunn/conformance) and name the affected guarantee.

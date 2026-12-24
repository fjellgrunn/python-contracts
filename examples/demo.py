import json
from pathlib import Path

from fjell_schema import domain

from fjell_contracts import audit, compare, facts


def load(n):
    return json.loads((Path(__file__).parents[1] / "fixtures" / (n + ".json")).read_text())


d = domain(load("cup"))
rows = load("cup-transfer")
rules = load("cup-contract")
print(
    json.dumps(
        {
            "storage": compare(d, load("cup-items"), rows),
            "score": facts(d, rows, rules)["score"],
            "history": audit(d, rows, rules),
        },
        indent=2,
    )
)

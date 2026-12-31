"""Scores the reader on the official test file. The cases are split in two by a hash of their names.

uv run python scripts/suite.py data/cts.json            the half used while writing
uv run python scripts/suite.py data/cts.json --final    also the half set aside
"""

import hashlib
import json
import sys

from pathwhy.find import find, written
from pathwhy.parse import BadPath, parse


def aside(case):
    return hashlib.sha256(case["name"].encode()).digest()[0] % 2 == 0


def right(case):
    try:
        q = parse(case["selector"])
    except BadPath:
        return bool(case.get("invalid_selector"))
    if case.get("invalid_selector"):
        return False
    got = find(q, case["document"])
    dump = lambda x: json.dumps(x, sort_keys=True)  # noqa: E731
    results, paths = (case["results"], case["results_paths"]) if "results" in case else ([case["result"]], [case["result_paths"]])
    return any(dump([v for _, v in got]) == dump(r) and [written(p) for p, _ in got] == p_ for r, p_ in zip(results, paths))


if __name__ == "__main__":
    cases = json.load(open(sys.argv[1]))["tests"]
    for name, part in (("while writing", False), ("set aside", True))[: 2 if "--final" in sys.argv else 1]:
        some = [c for c in cases if aside(c) == part]
        wrong = [c for c in some if not right(c)]
        valid = [c for c in some if not c.get("invalid_selector")]
        print(f"{name}: {len(some) - len(wrong)} of {len(some)} right ({len(valid)} valid, {len(some) - len(valid)} to refuse)")
        for c in wrong:
            print("  wrong:", c["name"], repr(c["selector"]))

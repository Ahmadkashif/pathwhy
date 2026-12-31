"""Plants one mistake in a working address and asks which step is wrong. Both the mistakes and the tool have one author.

uv run python scripts/plant.py data/docs/dev
"""

import collections
import difflib
import json
import random
import re
import sys
from dataclasses import replace
from pathlib import Path

from pathwhy.find import find, kids, walk
from pathwhy.parse import Compare, Filter, Index, Literal, Name, Query, Step, Wild
from pathwhy.why import show, why


def name(k):
    return Step((Name(k),))


def working(doc, r):
    """A random address that finds something: names, [*], [n] and simple tests."""
    steps, v = [], doc
    for _ in range(r.randint(2, 6)):
        if isinstance(v, dict) and v:
            k = r.choice(list(v))
            steps.append(name(k))
            v = v[k]
        elif isinstance(v, list) and v:
            i = r.randrange(len(v))
            plain = [k for k, x in v[i].items() if isinstance(x, (str, int, float)) and not isinstance(x, bool) and x != ""] if isinstance(v[i], dict) else []
            way = r.random()
            if plain and way < 0.35:
                k = r.choice(plain)
                steps.append(Step((Filter(Compare(Query((name(k),), False), "==", Literal(v[i][k]))),)))
            else:
                steps.append(Step((Wild(),) if way < 0.75 else (Index(i),)))
            v = v[i]
        else:
            break
    return tuple(steps)


def typo(s, r):
    i = r.randrange(1, len(s)) if len(s) > 1 else 0
    way = r.randrange(3)
    if way == 0:
        return s[:i] + s[i + 1 :]
    if way == 1:
        return s[:i] + r.choice("aeiorstnl") + s[i + 1 :]
    return s[: i - 1] + s[i] + s[i - 1] + s[i + 1 :] if i else s + s


def restyle(s):
    if "_" in s or "-" in s:
        a, *b = re.split("[_-]", s)
        return a + "".join(x[:1].upper() + x[1:] for x in b)
    t = re.sub(r"([a-z0-9])([A-Z])", lambda m: m[1] + "_" + m[2].lower(), s)
    return t if t != s else s[:1].swapcase() + s[1:]


def plant(steps, doc, r):
    """(kind of mistake, which step, the broken steps)"""
    at = [i for i, s in enumerate(steps)]
    names = [i for i in at if isinstance(steps[i].selectors[0], Name)]
    tests = [i for i in at if isinstance(steps[i].selectors[0], Filter)]
    stars = [i for i in at if isinstance(steps[i].selectors[0], Wild) and i + 1 < len(steps)]
    places = [i for i in at if isinstance(steps[i].selectors[0], Index)]
    options = [("a typing slip in a name", names), ("a name in another style", names), ("a neighbour's name", names), ("a missing level", [i for i in names if i + 1 < len(steps)]), ("an extra level", at),
               ("[*] left out", stars), ("a place past the end", places), ("text for a number, or a number for text", tests), ("a typing slip inside a test", tests), ("a test value in other capitals", tests)]  # fmt: skip
    kind, where = r.choice([o for o in options if o[1]])
    i = r.choice(where)
    s = steps[i]
    swap = lambda new: (*steps[:i], new, *steps[i + 1 :])  # noqa: E731
    if kind == "a typing slip in a name":
        return kind, i, swap(name(typo(s.selectors[0].name, r)))
    if kind == "a name in another style":
        return kind, i, swap(name(restyle(s.selectors[0].name)))
    if kind == "a neighbour's name":
        near = [k for _, v in walk(Query(steps[:i]), doc, doc)[-1][:50] if isinstance(v, dict) for k in v if k != s.selectors[0].name]
        return (kind, i, swap(name(r.choice(near)))) if near else None
    if kind in ("a missing level", "[*] left out"):
        return kind, i, (*steps[:i], *steps[i + 1 :])
    if kind == "an extra level":
        return kind, i, (*steps[:i], name(r.choice(["data", "items", "result", "value"])), *steps[i:])
    if kind == "a place past the end":
        n = max(len(v) for _, v in walk(Query(steps[:i]), doc, doc)[-1] if isinstance(v, list))
        return (kind, i, swap(Step((Index(n),)))) if s.selectors[0].i == n - 1 else None
    test = s.selectors[0].test
    x = test.right.value
    if kind.startswith("text for"):
        new = replace(test, right=Literal(str(x) if not isinstance(x, str) else float(x) if re.fullmatch(r"[1-9]\d*\.\d+", x) else int(x))) if not isinstance(x, str) or re.fullmatch(r"[1-9]\d{0,14}(\.\d+)?", x) else None
    elif kind.startswith("a typing"):
        new = replace(test, left=Query((name(typo(test.left.steps[0].selectors[0].name, r)),), False))
    else:
        new = replace(test, right=Literal(x.swapcase())) if isinstance(x, str) and x.swapcase() != x else None
    return (kind, i, swap(Step((Filter(new),)))) if new else None


def simple(query, doc):
    """The baseline: take the first step that finds nothing. Offer [*] on a list, or else the closest name."""
    stages = walk(query, doc, doc)
    j = next(i for i in range(len(query.steps)) if not stages[i + 1])
    step, before = query.steps[j], stages[j]
    s = step.selectors[0]
    if any(isinstance(v, list) for _, v in before) and isinstance(s, Name):
        return j, Query((*query.steps[:j], Step((Wild(),)), *query.steps[j:]))
    if isinstance(s, Name):
        close = difflib.get_close_matches(s.name, {k: 0 for _, v in before for k in (v if isinstance(v, dict) else ())}, 1, 0)
        if close:
            return j, Query((*query.steps[:j], name(close[0]), *query.steps[j + 1 :]))
    if isinstance(s, Index):
        n = max([len(v) for _, v in before if isinstance(v, list)] or [1])
        return j, Query((*query.steps[:j], Step((Index(n - 1),)), *query.steps[j + 1 :]))
    return j, None


def cases(doc, each, seed):
    """At most `each` cases of every kind, so that no kind of mistake dominates."""
    r, seen, out, had = random.Random(seed), set(), [], collections.Counter()
    for _ in range(20_000):
        steps = working(doc, r)
        if len(steps) < 2:
            continue
        got = plant(steps, doc, r)
        if not got:
            continue
        kind, i, broken = got
        text = show(Query(broken))
        if had[kind] == each or text in seen or find(Query(broken), doc):
            continue
        had[kind] += 1
        seen.add(text)
        out.append((kind, i, Query(steps), Query(broken)))
    return out


def score(folder, each=40, seed=0, show_wrong=0):
    table, wrong = {}, []
    for f in sorted(Path(folder).glob("*.json")):
        doc = json.loads(f.read_text())
        for kind, i, good, broken in cases(doc, each, seed):
            want = {p for p, _ in find(good, doc)}
            a = why(broken, doc)
            j, q = simple(broken, doc)
            hits = [{p for p, _ in c.nodes} == want for c in a.changes]
            row = {"cases": 1, "pathwhy step": bool(a.changes) and a.changes[0].step == i, "pathwhy first": hits[:1] == [True], "pathwhy top 3": any(hits),
                   "simple step": j == i, "simple first": q is not None and {p for p, _ in find(q, doc)} == want}  # fmt: skip
            for k in ("all", kind, f"in {f.stem}"):
                t = table.setdefault(k, collections.Counter())
                t.update({x: int(y) for x, y in row.items()})
            if not any(hits):
                wrong.append((kind, show(good), show(broken), [(round(c.cost, 2), show(c.query)) for c in a.changes]))
    for w in random.Random(1).sample(wrong, min(show_wrong, len(wrong))):
        print(w)
    return {k: dict(v) for k, v in table.items()}


if __name__ == "__main__":
    if "--save" in sys.argv:  # --save FILE KEY
        file, key = sys.argv[-2:]
        old = json.loads(Path(file).read_text()) if Path(file).exists() else {}
        table = score(sys.argv[1])
        Path(file).write_text(json.dumps(old | {key: table}, indent=1) + "\n")
        print(table["all"])
        sys.exit()
    for k, v in score(sys.argv[1], show_wrong=int(sys.argv[2]) if len(sys.argv) > 2 else 0).items():
        n = v["cases"]
        print(f"{k:<42}{n:>5}  " + "  ".join(f"{x} {v[x] / n:.0%}" for x in v if x != "cases"))

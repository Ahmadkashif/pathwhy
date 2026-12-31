"""Says at which step an address stopped finding anything, and which single change would make it work."""

import difflib
import re
from dataclasses import dataclass, replace

from .find import NOTHING, advance, everything, holds, kids, value_of, walk, written
from .parse import Call, Compare, Filter, Index, Literal, Logic, Name, Query, Slice, Step, Wild, _NAME

KINDS = {"an object": "objects", "a list": "lists", "a number": "numbers"}
MANY = 400  # nodes looked at when searching for a change, so that big documents stay quick


def text_of(s):
    """A string as the standard writes it, in single quotes."""
    return written((s,))[2:-1]


def show(x):
    """An address, or a part of one, written out again."""
    if isinstance(x, Query):
        return ("$" if x.root else "@") + "".join(map(show, x.steps))
    if isinstance(x, Step):
        only = x.selectors[0] if len(x.selectors) == 1 else None
        dots = ".." if x.down else "."
        if isinstance(only, Wild) and x.down:
            return "..*"
        if isinstance(only, Name) and _NAME.fullmatch(only.name):
            return dots + only.name
        return (".." if x.down else "") + "[" + ", ".join(map(show, x.selectors)) + "]"
    if isinstance(x, Name):
        return text_of(x.name)
    if isinstance(x, Index):
        return str(x.i)
    if isinstance(x, Slice):
        return f"{'' if x.start is None else x.start}:{'' if x.end is None else x.end}" + ("" if x.step is None else f":{x.step}")
    if isinstance(x, Wild):
        return "*"
    if isinstance(x, Filter):
        return "?" + show(x.test)
    if isinstance(x, Literal):
        return text_of(x.value) if isinstance(x.value, str) else {True: "true", False: "false", None: "null"}[x.value] if x.value is None or isinstance(x.value, bool) else repr(x.value)
    if isinstance(x, Call):
        return f"{x.name}({', '.join(map(show, x.args))})"
    if isinstance(x, Compare):
        return f"{show(x.left)} {x.op} {show(x.right)}"
    if x.op == "not":
        return f"!{show(x.parts[0])}" if isinstance(x.parts[0], (Query, Call)) else f"!({show(x.parts[0])})"
    return (" && " if x.op == "and" else " || ").join(f"({show(p)})" if isinstance(p, Logic) and p.op != "not" else show(p) for p in x.parts)


def plain(name):
    return re.sub(r"[\W_]", "", name).lower()


def distance(a, b):
    """0.1 for the same name in another style, up to 1 for a name that has nothing in common."""
    if plain(a) == plain(b):
        return 0.1
    if sorted(plain(a)) == sorted(plain(b)):
        return 0.3  # letters in another order
    r = difflib.SequenceMatcher(None, plain(a), plain(b)).ratio()
    return 1.1 - r if r >= 0.6 else 1.0


def kind(v):
    if isinstance(v, dict):
        return "an object"
    if isinstance(v, list):
        return "a list"
    return "text" if isinstance(v, str) else "null" if v is None else "true or false" if isinstance(v, bool) else "a number"


@dataclass
class Change:
    step: int  # which step to change, counted from 0
    what: str
    query: Query
    cost: float
    found: int = 0
    nodes: tuple = ()


def _names(nodes):
    """Names in the objects among these nodes, in the order they appear."""
    out = {}
    for _, v in nodes[:MANY]:
        if isinstance(v, dict):
            for k in v:
                out[k] = out.get(k, 0) + 1
    return out


def _closest(name, there, rest=False, most=200):
    """Names by closeness. One that has nothing in common counts only if more steps follow, since those can confirm it."""
    some = ((distance(name, n), i, n) for i, n in enumerate(there) if n != name)
    return sorted(x for x in some if rest or x[0] < 1)[:most]


def _tests(test, items, root):
    """(new test, what changed, cost) for one small change inside a filter."""
    if isinstance(test, Logic):
        for i, p in enumerate(test.parts):
            for new, what, cost in _tests(p, items, root):
                yield Logic(test.op, (*test.parts[:i], new, *test.parts[i + 1 :])), what, cost
        return
    if isinstance(test, Query):
        yield from _paths(test, items, root)
        return
    if isinstance(test, Call):
        for i, a in enumerate(test.args):
            if isinstance(a, Query):
                for new, what, cost in _paths(a, items, root):
                    yield Call(test.name, (*test.args[:i], new, *test.args[i + 1 :])), what, cost
        return
    for side, other in (("left", "right"), ("right", "left")):
        a, b = getattr(test, side), getattr(test, other)
        if isinstance(a, Query):
            for new, what, cost in _paths(a, items, root):
                yield replace(test, **{side: new}), what, cost
        if isinstance(a, Literal):
            seen = {}
            for _, v in items[:20_000]:
                x = value_of(b, v, root)
                if isinstance(x, (str, int, float, bool)) or x is None:
                    seen.setdefault((type(x).__name__, x), x)
            for x in seen.values():
                if isinstance(a.value, str) != isinstance(x, str) and str(a.value).lower() == str(x).lower():
                    yield replace(test, **{side: Literal(x)}), f"The value there is {kind(x)}, so write {show(Literal(x))} and not {show(a)}.", 0.15
                elif isinstance(a.value, str) and isinstance(x, str) and x != a.value and test.op == "==":
                    d = distance(a.value, x)
                    if d < 1:
                        yield replace(test, **{side: Literal(x)}), f"No item there has {show(a)}, but one has {show(Literal(x))}.", d + 0.05


def _paths(q, items, root):
    """Changes to a path that stands inside a filter."""
    if q.root:
        return
    for i, step in enumerate(q.steps):
        if len(step.selectors) != 1 or not isinstance(step.selectors[0], Name) or step.down:
            continue
        here = [n for _, v in items[:MANY] for n in walk(Query(q.steps[:i], False), v, root)[-1]]
        name = step.selectors[0].name
        there = _names(here)
        if name in there:
            continue
        for d, _, n in _closest(name, there):
            yield Query((*q.steps[:i], replace(step, selectors=(Name(n),)), *q.steps[i + 1 :]), False), f"Inside the test there is no {name!r}, but there is {n!r}.", d + 0.02


def _changes(steps, j, before, root):
    """(new steps, what changed, cost) for one change at step j. `before` are the nodes that step starts from."""
    step, head, tail = steps[j], steps[:j], steps[j + 1 :]
    said = show(step)
    lists = [n for n in before[:MANY] if isinstance(n[1], list) and n[1]]
    single = step.selectors[0] if len(step.selectors) == 1 else None
    every = Step((Wild(),))
    if isinstance(single, Name):
        if lists and not step.down:
            yield (*head, every, *steps[j:]), f"A list stands here, so go into its items first with [*].", 0.12
        if step.down:
            before = [n for b in before[:20] for _, n in zip(range(3000), everything(b))]
        there = _names(before)
        if single.name not in there or not step.down:
            for d, _, n in _closest(single.name, there, bool(tail)):
                yield (*head, replace(step, selectors=(Name(n),)), *tail), f"There is no {single.name!r} here, but there is {n!r}." if single.name not in there else f"{single.name!r} is here but leads nowhere. {n!r} does.", d + (0.25 if single.name in there else 0)
        if not step.down and single.name not in there:
            for d, _, n in _closest(single.name, _names([x for b in lists for x in kids(b[1])]), bool(tail)):
                yield (*head, every, replace(step, selectors=(Name(n),)), *tail), f"A list stands here. Its items have {n!r}, not {single.name!r}.", d + 0.3
    if isinstance(single, Index):
        if lists:
            longest = max(len(v) for _, v in lists)
            if not -longest <= single.i < longest:
                last = longest - 1 if single.i >= 0 else 0
                yield (*head, replace(step, selectors=(Index(last),)), *tail), f"The list has {longest} item{'s' * (longest != 1)}, counted from 0, so {'the last is' if single.i >= 0 else 'the first is'} [{last}].", 0.12
            yield (*head, every, *tail), f"Look at every item, not only at {said}.", 0.45
        there = _names(before)
        if str(single.i) in there:
            yield (*head, replace(step, selectors=(Name(str(single.i)),)), *tail), f"An object stands here, and {str(single.i)!r} is one of its names, so it needs quotes.", 0.1
    if isinstance(single, Slice) and lists:
        yield (*head, every, *tail), f"The slice {said} takes nothing from this list. [*] takes every item.", 0.4
    if isinstance(single, Filter):
        items = [((*p, k), x) for p, v in (before[:MANY] if not step.down else [n for b in before[:20] for _, n in zip(range(3000), everything(b))]) for k, x in kids(v)][:20_000]
        for new, what, cost in _tests(single.test, items, root):
            yield (*head, replace(step, selectors=(Filter(new),)), *tail), what, cost
        deeper = [n for _, n in zip(range(MANY), ((p2, x2) for p, x in items for p2, x2 in [(((*p, k)), y) for k, y in kids(x)])) if holds(single.test, n[1], root)]
        if deeper and not step.down:
            yield (*head, every, *steps[j:]), "The test fits one level further down.", 0.3
    if tail and not step.down:
        yield (*head, *tail), f"Leave out {said}.", 0.6
    # a level is missing: look a little further down for what this step wants
    if not step.down and isinstance(single, (Name, Index)):
        seen = {}
        for base, v in before[:50]:
            for _, (path, x) in zip(range(3000), everything(((), v))):
                if 1 <= len(path) <= 3 and select_one(single, x):
                    way = tuple(Step((Wild(),) if isinstance(k, int) else (Name(k),)) for k in path)
                    seen.setdefault(way, None)
            if len(seen) > 12:
                break
        for way in list(seen)[:12]:
            if way == (every,):
                continue  # already offered above
            yield (*head, *way, *steps[j:]), f"{said} isn't here. It is further in, under {''.join(map(show, way))}.", 0.25 + 0.1 * len(way)


def select_one(selector, v):
    if isinstance(selector, Name):
        return isinstance(v, dict) and selector.name in v
    return isinstance(v, list) and -len(v) <= selector.i < len(v)


@dataclass
class Answer:
    query: Query
    stages: list  # the nodes after each step, beginning with the document
    empty: int | None  # the first step that finds nothing, counted from 0
    changes: list

    @property
    def found(self):
        return self.stages[-1]


def why(query, document, most=3):
    """Walks the address. When it finds nothing, tries one change at a time and keeps those that lead somewhere."""
    stages = walk(query, document, document)
    empty = next((i for i, _ in enumerate(query.steps) if not stages[i + 1]), None)
    if empty is None:
        return Answer(query, stages, None, [])
    best = {}
    for j in range(empty, -1, -1):
        for steps, what, cost in _changes(query.steps, j, stages[j], document):
            cost += 0.08 * (empty - j)
            nodes = stages[j]
            for s in steps[j:]:
                nodes = advance(s, nodes, document)
                if not nodes:
                    break
            if not nodes:
                continue
            q = Query(tuple(steps))
            key = tuple(sorted({p for p, _ in nodes}, key=repr)[:2000])
            if key not in best or cost < best[key].cost:
                best[key] = Change(j, what, q, cost, len(nodes), nodes)
    return Answer(query, stages, empty, sorted(best.values(), key=lambda c: (c.cost, -c.step, show(c.query)))[:most])


def here(nodes, most=8):
    """In plain words, what stands where a step begins."""
    if not nodes:
        return "nothing"
    kinds = {}
    for _, v in nodes:
        kinds[kind(v)] = kinds.get(kind(v), 0) + 1
    if len(nodes) == 1:
        v = nodes[0][1]
        if isinstance(v, list):
            return f"a list of {len(v)}" + (f", and its items are {' or '.join(sorted({KINDS.get(kind(x), kind(x)) for x in v[:MANY]}))}" if v else "")
        if isinstance(v, dict):
            return f"an object with {', '.join(repr(k) for k in list(v)[:most])}{' and more' if len(v) > most else ''}" if v else "an empty object"
        return kind(v) + ", which has nothing inside"
    names = _names(nodes)
    out = " and ".join(f"{n:,} {KINDS.get(k, k) if n > 1 else k.split()[-1]}" for k, n in kinds.items())
    return out + (f". Names inside: {', '.join(repr(k) for k in list(names)[:most])}{' and more' if len(names) > most else ''}" if names else "")


def _parts(test):
    return [p for x in test.parts for p in _parts(x)] if isinstance(test, Logic) and test.op == "and" else [test]


def notes(step, nodes, root):
    """For a step with a test: how many items pass each part, and what values stand there."""
    if len(step.selectors) != 1 or not isinstance(step.selectors[0], Filter):
        return []
    if step.down:
        nodes = [n for b in nodes for n in everything(b)]
    items = [x for _, v in nodes for _, x in kids(v)]
    if not items:
        return ["There are no items to test here."]
    out = []
    parts = _parts(step.selectors[0].test)
    for p in parts:
        line = f"{show(p)}: true for {sum(holds(p, x, root) for x in items):,} of {len(items):,} items."
        if isinstance(p, Compare):
            for a, b in ((p.left, p.right), (p.right, p.left)):
                if not isinstance(a, Query) or a.root:
                    continue
                values = [v for x in items if (v := value_of(a, x, root)) is not NOTHING]
                if not values:
                    line += f" No item has {show(a)}."
                    continue
                seen = list(dict.fromkeys(show(Literal(v)) if v is None or isinstance(v, (str, int, float)) else kind(v) for v in values))
                line += f" {show(a)} is there {len(values):,} times, as {', '.join(x if len(x) < 60 else x[:56] + '...' for x in seen[:4])}{' and more' if len(seen) > 4 else ''}."
                if isinstance(b, Literal) and p.op[0] in "<>" and {kind(v) for v in values}.isdisjoint({kind(b.value)}):
                    line += f" That is {' or '.join(sorted({kind(v) for v in values}))}, and {show(b)} is {kind(b.value)}. The two are never larger or smaller than each other."
        out.append(line)
    if len(parts) > 1:
        out.append(f"All parts together: true for {sum(holds(step.selectors[0].test, x, root) for x in items):,}.")
    return out

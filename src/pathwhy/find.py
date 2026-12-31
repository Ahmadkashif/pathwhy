"""Walks a document along an address, the way RFC 9535 says."""

import re
import sys
import unicodedata
from functools import cache

from .parse import Call, Compare, Filter, Index, Literal, Logic, Name, Query, Slice, Wild


class _Nothing:
    def __repr__(self):
        return "nothing"


NOTHING = _Nothing()


def kids(v):
    if isinstance(v, dict):
        return list(v.items())
    return list(enumerate(v)) if isinstance(v, list) else []


def everything(node):
    """The node itself and all that is below it, parents first."""
    stack = [node]
    while stack:
        path, v = stack.pop()
        yield path, v
        stack += [((*path, k), x) for k, x in reversed(kids(v))]


def bounds(s, n):
    step = 1 if s.step is None else s.step
    if step == 0:
        return range(0)
    lo, hi = (0, n) if step > 0 else (-1, n - 1)

    def clamp(x, default):
        x = default if x is None else x + n if x < 0 else x
        return min(max(x, lo), hi)

    return range(clamp(s.start, 0 if step > 0 else n - 1), clamp(s.end, n) if step > 0 or s.end is not None else -1, step)


def select(selector, node, root):
    path, v = node
    if isinstance(selector, Name):
        return [((*path, selector.name), v[selector.name])] if isinstance(v, dict) and selector.name in v else []
    if isinstance(selector, Index):
        if not isinstance(v, list) or not -len(v) <= selector.i < len(v):
            return []
        i = selector.i % len(v)
        return [((*path, i), v[i])]
    if isinstance(selector, Slice):
        return [((*path, i), v[i]) for i in bounds(selector, len(v))] if isinstance(v, list) else []
    if isinstance(selector, Wild):
        return [((*path, k), x) for k, x in kids(v)]
    return [((*path, k), x) for k, x in kids(v) if holds(selector.test, x, root)]


def advance(step, nodes, root):
    if step.down:
        return [n for node in nodes for below in everything(node) for s in step.selectors for n in select(s, below, root)]
    return [n for node in nodes for s in step.selectors for n in select(s, node, root)]


def walk(query, value, root):
    """The nodes after each step, beginning with the start itself."""
    stages = [[((), value)]]
    for step in query.steps:
        stages.append(advance(step, stages[-1], root))
    return stages


def find(query, document):
    return walk(query, document, document)[-1]


def nodes(query, here, root):
    return walk(query, root if query.root else here, root)[-1]


def value_of(x, here, root):
    if isinstance(x, Literal):
        return x.value
    if isinstance(x, Query):
        got = nodes(x, here, root)
        return got[0][1] if got else NOTHING
    if x.name == "length":
        v = value_of(x.args[0], here, root)
        return len(v) if isinstance(v, (str, list, dict)) else NOTHING
    got = nodes(x.args[0], here, root)
    if x.name == "count":
        return len(got)
    return got[0][1] if len(got) == 1 else NOTHING


def holds(test, here, root):
    if isinstance(test, Logic):
        if test.op == "not":
            return not holds(test.parts[0], here, root)
        return (all if test.op == "and" else any)(holds(p, here, root) for p in test.parts)
    if isinstance(test, Compare):
        return compare(value_of(test.left, here, root), test.op, value_of(test.right, here, root))
    if isinstance(test, Query):
        return bool(nodes(test, here, root))
    text, pattern = (value_of(a, here, root) for a in test.args)
    if not isinstance(text, str) or not isinstance(pattern, str):
        return False
    r = regex(pattern)
    return bool(r and (r.fullmatch(text) if test.name == "match" else r.search(text)))


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def same(a, b):
    if a is NOTHING or b is NOTHING:
        return a is b
    if is_number(a) and is_number(b):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(map(same, a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(v, b[k]) for k, v in a.items())
    return a == b


def compare(a, op, b):
    if op == "==":
        return same(a, b)
    if op == "!=":
        return not same(a, b)
    if op in ("<=", ">=") and same(a, b):
        return True
    if not (is_number(a) and is_number(b)) and not (isinstance(a, str) and isinstance(b, str)):
        return False
    return a < b if op[0] == "<" else a > b


@cache
def category(name):
    """The characters in a Unicode category such as Lu, as the inside of a character class."""
    out, start = [], None
    for c in range(sys.maxunicode + 2):
        inside = c <= sys.maxunicode and unicodedata.category(chr(c)).startswith(name)
        if inside and start is None:
            start = c
        elif not inside and start is not None:
            out.append(f"\\U{start:08x}-\\U{c - 1:08x}")
            start = None
    return "".join(out)


@cache
def regex(pattern):
    """An I-Regexp (RFC 9485) as a Python pattern, or None when it isn't a valid one."""
    out, i, inside = [], 0, False
    while i < len(pattern):
        c = pattern[i]
        if c == "\\":
            m = re.match(r"\\([pP])\{(\w+)\}", pattern[i:])
            if m:
                members = category(m[2])
                if inside and m[1] == "P":
                    return None
                out.append(members if inside else f"[{'^' if m[1] == 'P' else ''}{members}]")
                i += len(m[0])
                continue
            if not re.match(r"\\[()*+\-.?\[\\\]^{|}nrt$]", pattern[i:]):
                return None
            out.append(pattern[i : i + 2])
            i += 2
            continue
        if c == "[" and not inside:
            inside = True
        elif c == "]" and inside:
            inside = False
        elif c == "." and not inside:
            c = r"[^\n\r]"
        elif c in "^$" and not inside:
            c = "\\" + c
        elif c == "[" and inside:
            c = "\\["
        out.append(c)
        i += 1
    try:
        return re.compile("".join(out))
    except (re.error, OverflowError):
        return None


def written(path):
    """The normal way to write where a value is, such as $['a'][0]."""
    names = {"\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t", "'": "\\'", "\\": "\\\\"}
    out = "$"
    for k in path:
        if isinstance(k, int):
            out += f"[{k}]"
        else:
            out += "['" + "".join(names.get(c) or (f"\\u{ord(c):04x}" if ord(c) < 32 else c) for c in k) + "']"
    return out

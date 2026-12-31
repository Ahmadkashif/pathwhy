import json
from importlib.resources import files

from .cli import explain
from .find import kids, written
from .parse import BadPath, instead, parse
from .why import here, notes, show, why

DATA = files("pathwhy") / "data"
ADDRESSES = [
    "$.order.lines.product.title",
    "$.order.lines[*].product.titel",
    "$.order.lines[3].status",
    "$.order.customer.postCode",
    "$.order.lines[*].price",
    "$.order.lines[?@.status == 'Sent'].count",
    "$.order.lines[?@.count > '1'].count",
    "$.shipping-label",
    "$.order.lines[(@.length-1)]",
    "$.order.lines[?@.product.price > 100].product.title",
]


def lay_out(v, path=(), indent=0):
    """The document as lines of (text, path) pieces, so that the page can light up any value."""
    at = written(path)
    if isinstance(v, (dict, list)) and v and not (path and all(not isinstance(x, (dict, list)) for _, x in kids(v))):
        ends = "{}" if isinstance(v, dict) else "[]"
        lines = [[at, ends[0]]]
        rows = kids(v)
        out = [(indent, lines)]
        for n, (k, x) in enumerate(rows):
            inner = lay_out(x, (*path, k), indent + 1)
            if isinstance(v, dict):
                inner[0][1].insert(0, [written((*path, k)), json.dumps(k) + ": "])
            if n + 1 < len(rows):
                inner[-1][1].append([at, ","])
            out += inner
        return [*out, (indent, [[at, ends[1]]])]
    if isinstance(v, (dict, list)) and v:
        pieces = [[at, "{" if isinstance(v, dict) else "["]]
        for n, (k, x) in enumerate(kids(v)):
            pieces.append([written((*path, k)), (json.dumps(k) + ": " if isinstance(v, dict) else "") + json.dumps(x, ensure_ascii=False)])
            if n + 1 < len(v):
                pieces.append([at, ", "])
        return [(indent, [*pieces, [at, "}" if isinstance(v, dict) else "]"]])]
    return [(indent, [[at, json.dumps(v, ensure_ascii=False)]])]


def example(text, document):
    try:
        query = parse(text)
    except BadPath as e:
        return {"text": text, "bad": e.why, "at": e.at, "try": instead(e)}
    a = why(query, document)
    last = len(query.steps) if a.empty is None else a.empty + 1
    out = {"text": text, "steps": [{"text": "$", "at": ["$"]}] + [{"text": text[s.start : s.end], "at": [written(p) for p, _ in a.stages[i + 1]]} for i, s in enumerate(query.steps[:last])],
           "rest": [text[s.start : s.end] for s in query.steps[last:]]}  # fmt: skip
    if a.empty is not None:
        out |= {"here": here(a.stages[a.empty]), "notes": notes(query.steps[a.empty], a.stages[a.empty], document),
                "changes": [{"text": show(c.query), "what": c.what, "at": [written(p) for p, _ in c.nodes]} for c in a.changes]}  # fmt: skip
    return out


def run(out):
    document = json.loads((DATA / "order.json").read_text())
    results = json.loads((DATA / "results.json").read_text())
    for text in ADDRESSES[:2]:
        print(f"{text}\n")
        print("\n".join(explain(text, document)[0]) + "\n")
    r = results["first"]["all"]
    n = r["cases"]
    print(f"Recorded test, {n:,} planted mistakes in four public documents:")
    print(f"  first suggestion restores the intended result: pathwhy {r['pathwhy first'] / n:.1%}, closest name at the first empty step {r['simple first'] / n:.1%}")
    page = (DATA / "page.html").read_text()
    data = {"doc": lay_out(document), "examples": [example(t, document) for t in ADDRESSES], "results": results}
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))
    print(f"\nWrote {out / 'index.html'}")

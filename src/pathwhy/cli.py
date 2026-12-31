import argparse
import json
import sys
from pathlib import Path

from .find import written
from .parse import BadPath, instead, parse
from .why import here, notes, show, why


def explain(text, document, values=5):
    """The answer as plain lines, and 0 for found, 1 for nothing, 2 for an address that isn't allowed."""
    try:
        query = parse(text)
    except BadPath as e:
        out = ["Not a valid address:", f"  {text!r}" if any(ord(c) < 32 for c in text) else f"  {text}", "  " + " " * e.at + "^" if not any(ord(c) < 32 for c in text) else "", f"  {e.why}"]
        return [x for x in out if x] + ([f"  Try: {instead(e)}"] if instead(e) else []), 2
    a = why(query, document)
    steps = [text[s.start : s.end].strip() for s in query.steps]
    wide = max([len(s) for s in steps] + [1])
    out = [f"  {'$':<{wide}}  the whole document"]
    for i, s in enumerate(steps):
        n = len(a.stages[i + 1])
        out.append(f"{'x' if i == a.empty else ' '} {s:<{wide}}  {f'{n:,} found' if n else 'nothing found'}")
        if i == a.empty:
            break
    if a.empty is None:
        out.append("")
        for p, v in a.found[:values]:
            line = json.dumps(v, ensure_ascii=False)
            out.append(f"{written(p)}  {line if len(line) < 100 else line[:96] + '...'}")
        if len(a.found) > values:
            out.append(f"and {len(a.found) - values:,} more")
        return out, 0
    step = query.steps[a.empty]
    out += ["", f"Step {a.empty + 1}, {steps[a.empty]}, finds nothing. Before it stands {here(a.stages[a.empty])}."]
    out += ["  " + n for n in notes(step, a.stages[a.empty], document)]
    if a.changes:
        out += ["", "One change that finds something:" if len(a.changes) == 1 else "Changes that find something, likeliest first:"]
        for c in a.changes:
            out += [f"  {show(c.query)}  ({c.found:,} found)", f"      {c.what}"]
    else:
        out += ["", "No single change that I know leads anywhere. The value may simply not be in this document."]
    return out, 1


def main(argv=None):
    top = argparse.ArgumentParser(prog="pathwhy", description="Show why a JSONPath address finds nothing, and which step went wrong.")
    sub = top.add_subparsers(dest="do", required=True)
    s = sub.add_parser("find", help="follow an address through a JSON file, step by step")
    s.add_argument("address", help="in single quotes, such as '$.order.lines[*].count'")
    s.add_argument("file", nargs="?", default="-", help="a JSON file, or - for standard input")
    s.add_argument("--most", type=int, default=5, help="how many values to print (default 5)")
    s = sub.add_parser("demo", help="run on a made-up order and write a page")
    s.add_argument("--out", type=Path, default=Path("demo"))
    a = top.parse_args(argv)
    if a.do == "demo":
        from .demo import run

        run(a.out)
        return 0
    try:
        raw = sys.stdin.buffer.read() if a.file == "-" else Path(a.file).read_bytes()
        document = json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError) as e:
        print(f"Can't read {a.file} as JSON: {e}", file=sys.stderr)
        return 2
    lines, code = explain(a.address, document, max(a.most, 0))
    print("\n".join(lines))
    return code

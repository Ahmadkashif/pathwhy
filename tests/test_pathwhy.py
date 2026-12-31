import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from pathwhy.cli import explain, main
from pathwhy.demo import ADDRESSES
from pathwhy.find import find, written
from pathwhy.parse import BadPath, instead, parse
from pathwhy.why import show, why

ROOT = Path(__file__).parents[1]
DATA = ROOT / "src/pathwhy/data"
ORDER = json.loads((DATA / "order.json").read_text())
CASES = json.loads((ROOT / "tests/suite/cts.json").read_text())["tests"]
sys.path.insert(0, str(ROOT / "scripts"))
from plant import cases, simple  # noqa: E402
from suite import right  # noqa: E402


def first(text, doc=ORDER):
    return show(why(parse(text), doc).changes[0].query)


def test_every_official_case():
    assert len(CASES) == 753
    assert [c["name"] for c in CASES if not right(c)] == []


def test_writing_an_address_out_again_keeps_its_meaning():
    for c in CASES:
        if not c.get("invalid_selector"):
            q = parse(c["selector"])
            assert find(parse(show(q)), c["document"]) == find(q, c["document"]), c["name"]


def test_a_found_place_can_be_looked_up_again():
    for path, value in find(parse("$..*"), ORDER):
        assert find(parse(written(path)), ORDER) == [(path, value)]


@pytest.mark.parametrize(
    "text, step, better",
    [
        ("$.order.lines.product.title", 2, "$.order.lines[*].product.title"),
        ("$.order.lines[*].product.titel", 4, "$.order.lines[*].product.title"),
        ("$.order.customer.postCode", 2, "$.order.customer.post_code"),
        ("$.order.lines[3].status", 2, "$.order.lines[2].status"),
        ("$.order.lines[*].price", 3, "$.order.lines[*].product.price"),
        ("$.data.order.id", 0, "$.order.id"),
        ("$.order.lines[?@.status == 'Sent'].count", 2, "$.order.lines[?@.status == 'sent'].count"),
        ("$.order.lines[?@.count > '1' && @.status == 'sent']", 2, "$.order.lines[?@.count > 1 && @.status == 'sent']"),
        ("$.order.lines[?@.stauts == 'sent']", 2, "$.order.lines[?@.status == 'sent']"),
        ("$..titel", 0, "$..title"),
    ],
)
def test_names_the_step_and_a_change_that_works(text, step, better):
    a = why(parse(text), ORDER)
    assert a.empty == step
    assert show(a.changes[0].query) == better


def test_the_wrong_step_can_be_earlier_than_the_empty_one():
    a = why(parse("$.order.payments[*].product.title"), ORDER)
    assert (a.empty, a.changes[0].step) == (3, 1)
    assert show(a.changes[0].query) == "$.order.lines[*].product.title"


def test_every_change_offered_is_valid_and_finds_what_it_says():
    for doc, seed in ((ORDER, 1), ({"a b": [{"x-1": {"é'": [1, 2]}}, {"x-1": None}], "": {"0": [[]]}}, 2)):
        for _, _, _, broken in cases(doc, 15, seed):
            for c in why(broken, doc).changes:
                assert len(find(parse(show(c.query)), doc)) == c.found > 0


def test_no_change_is_invented():
    a = why(parse("$.order.lines[*].weather"), ORDER)
    assert a.changes == []
    assert "may simply not be in this document" in explain("$.order.lines[*].weather", ORDER)[0][-1]


def test_explains_a_test_that_nothing_passes():
    text = "\n".join(explain("$.order.lines[?@.count > '1' && @.status == 'sent']", ORDER)[0])
    assert "@.count > '1': true for 0 of 3 items" in text
    assert "@.status == 'sent': true for 2 of 3 items" in text
    assert "never larger or smaller" in text


@pytest.mark.parametrize(
    "text, at, better",
    [
        ("order.id", 0, "$.order.id"),
        ("$.shipping-label", 10, "$['shipping-label']"),
        ("$.a-b.c", 3, "$['a-b'].c"),
        ("$.order.[0]", 8, "$.order[0]"),
        ("$.lines.0", 8, "$.lines[0]"),
        ("$[order]", 2, "$['order']"),
        ("$.a[?@.b = 1]", 9, "$.a[?@.b == 1]"),
        ("$.a[?@.b == 1 and @.c == 2]", 14, "$.a[?@.b == 1 && @.c == 2]"),
        ("$.a[(@.length-1)]", 4, ""),
        ("$.a[?@.b =~ 'x']", 9, ""),
    ],
)
def test_refused_addresses_say_where_why_and_what_instead(text, at, better):
    with pytest.raises(BadPath) as e:
        parse(text)
    assert (e.value.at, instead(e.value)) == (at, better)
    assert e.value.why.endswith(".")


def test_every_official_bad_address_is_explained():
    for c in CASES:
        if c.get("invalid_selector"):
            lines, code = explain(c["selector"], {})
            assert code == 2 and len(lines) >= 3


def test_command(tmp_path, capsys):
    f = tmp_path / "o.json"
    f.write_text(json.dumps(ORDER))
    assert main(["find", "$.order.id", str(f)]) == 0
    assert "$['order']['id']  1042" in capsys.readouterr().out
    assert main(["find", "$.order.idd", str(f)]) == 1
    assert main(["find", "$.order.", str(f)]) == 2
    f.write_text("{")
    assert main(["find", "$", str(f)]) == 2
    assert "Can't read" in capsys.readouterr().err


def test_simple_way_is_a_fair_baseline():
    j, q = simple(parse("$.order.lines.product.title"), ORDER)
    assert (j, show(q)) == (2, "$.order.lines[*].product.title")
    assert show(simple(parse("$.order.custmer.name"), ORDER)[1]) == "$.order.customer.name"


def test_demo_page_is_self_contained(tmp_path):
    p = subprocess.run([sys.executable, "-c", f"from pathwhy.cli import main; main(['demo','--out',{str(tmp_path)!r}])"], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    page = (tmp_path / "index.html").read_text()
    assert not re.search(r"https?://|src=|@import|url\(", page)
    assert all(json.dumps(a) in page for a in ADDRESSES) and "made up" in page


def test_readme_numbers_match_the_results():
    readme = (ROOT / "README.md").read_text()
    r = json.loads((DATA / "results.json").read_text())
    a, b = r["first"]["all"], r["after_fix"]["all"]
    for part, whole in ((a["pathwhy first"], a["cases"]), (a["simple first"], a["cases"]), (a["pathwhy top 3"], a["cases"]), (a["pathwhy step"], a["cases"]), (a["simple step"], a["cases"]), (b["pathwhy first"], b["cases"])):
        assert f"{part / whole:.1%}" in readme

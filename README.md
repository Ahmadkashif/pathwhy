# pathwhy

JSONPath is a short way to point at values inside a JSON document, and an address that is slightly wrong usually returns an empty list with no reason. pathwhy follows the address step by step, shows the step where nothing is left, and tests small changes until one finds something.

![The demo page](demo/screenshot.png)

## Quick start

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12.

```sh
uv run pathwhy demo                                      # writes demo/index.html
uv run pathwhy find '$.order.lines.product.title' order.json
some-command | uv run pathwhy find '$.items[0].id'       # reads standard input
```

```
  $         the whole document
  .order    1 found
  .lines    1 found
x .product  nothing found

Step 3, .product, finds nothing. Before it stands a list of 3, and its items are objects.

One change that finds something:
  $.order.lines[*].product.title  (3 found)
      A list stands here, so go into its items first with [*].
```

It ends with 0 when something was found, 1 when nothing was, and 2 when the address or the file can't be read.

## How it works

1. **Read the address** by the rules of [RFC 9535](https://www.rfc-editor.org/rfc/rfc9535.html), the JSONPath standard. An address outside the rules is refused with the place, the reason and, where there is a clear one, a corrected address.
2. **Walk the document** and count the values left after each step.
3. **Find the mistake.** From the step that found nothing back to the first, it tries one change at a time: a close name, `[*]` on a list, a level left out or too many, another place in a list, or a different name or value inside a test. Only changes that find something are kept, and the smallest comes first.
4. **Explain tests.** For a step such as `[?@.count > '1']` it counts how many items pass each part, and says when text is being compared with a number.

It uses only Python's standard library. No language model is used.

## Results

**Following the standard.** All 753 cases of the official [compliance test suite](https://github.com/jsonpath-standard/jsonpath-compliance-test-suite) are right: 483 valid addresses, with values and places, and 270 that must be refused. While writing I ran only half of them. The other half, 385 cases, was run once at the end and all were right. A simple old-style reader without filters gets 263 of the 753.

**Finding the mistake.** I planted one mistake at a time in working addresses, in four public documents that I had not used while building: 1,293 cases of nine kinds. The simple way takes the closest name at the first step that finds nothing, or adds `[*]` on a list.

| | Simple way | pathwhy |
|---|---|---|
| First suggestion finds exactly what the working address found | 41.0% | **93.3%** |
| One of up to three suggestions does | not offered | 96.8% |
| Names the step with the mistake | 86.2% | 96.0% |

- For plain typing slips, another style of name, a missing `[*]` and a place past the end, both ways get every case right. The lead comes from the other five kinds.
- The lead in naming the step comes only from one kind: a wrong name that does exist, so that the address fails later on. Without that kind the simple way names the step slightly more often (1,115 against 1,096 of 1,133).
- The weakest kinds are a neighbour's name (76% first) and a missing level (83%).
- The misses showed that only the first 400 items were looked at inside tests. I raised that limit, and the same cases then gave 94.5%. The table keeps the first score.

## Limits

- **I wrote both the mistakes and the tool.** Real mistakes may be harder, and two mistakes in one address are not handled.
- A suggestion finds something, but it may not be what you meant. Read it before you use it.
- Many libraries have their own additions, such as `=~` or `[(@.length-1)]`. pathwhy says these are outside the standard, even where your library accepts them.
- If an address finds some values but not all that you expected, pathwhy only shows the counts.
- For `match()` and `search()`, patterns are handed to Python after a light check, not a full check against RFC 9485.
- Very large files are read whole into memory.

## Tests

```sh
uv run pytest
uv run python scripts/suite.py tests/suite/cts.json --final
uv run python scripts/plant.py FOLDER                    # planted mistakes in your own JSON files
```

## Data

The test suite is included under its BSD-2 licence. The four documents are not. See [DATA_LICENSES.md](DATA_LICENSES.md). The order in the demo is made up. The code is MIT.

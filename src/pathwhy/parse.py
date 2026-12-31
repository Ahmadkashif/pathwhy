"""Reads a JSONPath address as RFC 9535 defines it, and explains what is wrong with one that it doesn't allow."""

import re
from dataclasses import dataclass

BIGGEST = 2**53 - 1
BLANK = " \t\n\r"
_INT = re.compile(r"-?[1-9][0-9]*|0")
_NUMBER = re.compile(r"(?:-?[1-9][0-9]*|-?0)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_FIRST = r"A-Za-z_\u0080-\ud7ff\ue000-\U0010ffff"
_NAME = re.compile(f"[{_FIRST}][{_FIRST}0-9]*")
_FUNCTION = re.compile(r"([a-z][a-z_0-9]*)(\s*)\(")
_ESCAPES = {"b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "/": "/", "\\": "\\"}
# name: (what it returns, what it takes)
FUNCTIONS = {"length": ("value", ["value"]), "count": ("value", ["nodes"]), "value": ("value", ["nodes"]), "match": ("logical", ["value", "value"]), "search": ("logical", ["value", "value"])}


class BadPath(ValueError):
    """An address the standard doesn't allow: where, why, and if known what to write instead."""

    def __init__(self, text, at, why, instead=""):
        super().__init__(f"{why} (character {at + 1})")
        self.text, self.at, self.why, self.instead = text, at, why, instead


@dataclass(frozen=True)
class Name:
    name: str


@dataclass(frozen=True)
class Index:
    i: int


@dataclass(frozen=True)
class Slice:
    start: int | None
    end: int | None
    step: int | None


@dataclass(frozen=True)
class Wild:
    pass


@dataclass(frozen=True)
class Filter:
    test: object


@dataclass(frozen=True)
class Step:
    """One segment: `down` is True for '..'. start and end say where it stands in the text."""

    selectors: tuple
    down: bool = False
    start: int = 0
    end: int = 0
    tight: bool = True  # no blanks inside the brackets, which a single value in a test needs


@dataclass(frozen=True)
class Query:
    steps: tuple
    root: bool = True

    @property
    def single(self):
        return all(s.tight and not s.down and len(s.selectors) == 1 and isinstance(s.selectors[0], (Name, Index)) for s in self.steps)


@dataclass(frozen=True)
class Literal:
    value: object


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple


@dataclass(frozen=True)
class Compare:
    left: object
    op: str
    right: object


@dataclass(frozen=True)
class Logic:
    op: str  # and, or, not
    parts: tuple


class _Reader:
    def __init__(self, text):
        self.t, self.i = text, 0

    def bad(self, why, instead="", at=None):
        raise BadPath(self.t, self.i if at is None else at, why, instead)

    def peek(self, n=1):
        return self.t[self.i : self.i + n]

    def blank(self):
        while self.i < len(self.t) and self.t[self.i] in BLANK:
            self.i += 1

    def eat(self, s):
        if self.t.startswith(s, self.i):
            self.i += len(s)
            return True
        return False

    # the path itself

    def path(self):
        if not self.t:
            self.bad("The address is empty.", "$")
        if self.t[0] in BLANK:
            self.bad("An address can't begin with a blank.", self.t.strip())
        if not self.eat("$"):
            rest = self.t if self.t[0] in ".[" else "." + self.t
            self.bad("An address begins with $, which stands for the whole document.", "$" + rest)
        steps = self.steps()
        if self.i < len(self.t):
            if self.t[self.i :].strip(BLANK) == "":
                self.bad("An address can't end with a blank.", self.t.strip())
            self.stray()
        return Query(steps)

    def stray(self):
        c = self.t[self.i]
        if c == "-" and self.i and re.match(_NAME, self.t[self.i - 1]):
            start = max(self.t.rfind(".", 0, self.i), 0) + 1
            name = re.match(r"[^.\[\s]*", self.t[start:])[0]
            before = self.t[: start - 1] + ("." if self.t[start - 2 : start - 1] == "." else "")
            self.bad("A name with a hyphen needs brackets and quotes.", f"{before}['{name}']{self.t[start + len(name):]}")
        if c == "(":
            self.bad("Functions work only inside a test, such as [?length(@.name) > 3].")
        if c in "]})":
            self.bad(f"This {c} closes nothing.")
        self.bad(f"{c!r} can't stand here. After a step comes a dot, an opening bracket or the end.")

    def steps(self):
        out = []
        while True:
            back = self.i
            self.blank()
            start = self.i
            if self.eat(".."):
                if self.peek() == "[":
                    out.append(Step(self.brackets(), True, start, self.i))
                elif self.eat("*"):
                    out.append(Step((Wild(),), True, start, self.i))
                else:
                    out.append(Step((Name(self.shorthand("..")),), True, start, self.i))
            elif self.eat("."):
                if self.eat("*"):
                    out.append(Step((Wild(),), False, start, self.i))
                else:
                    out.append(Step((Name(self.shorthand(".")),), False, start, self.i))
            elif self.peek() == "[":
                out.append(Step(self.brackets(), False, start, self.i, self.t[start + 1] not in BLANK and self.t[self.i - 2] not in BLANK))
            else:
                self.i = back
                return tuple(out)

    def shorthand(self, dots):
        m = _NAME.match(self.t, self.i)
        if m:
            self.i = m.end()
            return m[0]
        c = self.peek()
        if not c:
            self.bad(f"The address ends after {dots!r} with no name.", self.t[: self.i - len(dots)])
        if c == "[":
            self.bad("Write either a dot or a bracket, not both.", self.t[: self.i - 1] + self.t[self.i :])
        if c in BLANK:
            self.bad("No blank is allowed after a dot.", self.t[: self.i] + self.t[self.i :].lstrip(BLANK))
        if c in "'\"":
            end = self.t.find(c, self.i + 1)
            self.bad("A quoted name needs brackets.", f"{self.t[: self.i - len(dots) + (len(dots) == 2) * 2]}[{self.t[self.i : end + 1]}]{self.t[end + 1 :]}" if end > 0 else "")
        if c.isdigit():
            number = re.match(r"\w+", self.t[self.i :])[0]
            tail = self.t[self.i + len(number) :]
            inside = number if number.isdigit() else f"'{number}'"
            self.bad("A name that begins with a digit needs brackets. Without quotes it is a place in a list, with quotes it is a name.", f"{self.t[: self.i - 1] if dots == '.' else self.t[: self.i]}[{inside}]{tail}")
        self.bad(f"{c!r} can't begin a name after a dot. Use brackets and quotes.")

    def brackets(self):
        start = self.i
        self.eat("[")
        out = []
        while True:
            self.blank()
            if not self.peek():
                self.bad("This bracket is never closed.", at=start)
            if self.peek() == "]":
                self.bad("There is nothing to select before this ].", "" if out else self.t[: start] + "[*]" + self.t[self.i + 1 :])
            out.append(self.selector())
            self.blank()
            if self.eat("]"):
                return tuple(out)
            if not self.eat(","):
                if not self.peek():
                    self.bad("This bracket is never closed.", self.t + "]", at=start)
                if self.peek() == "=" and isinstance(out[-1], Filter):
                    self.bad("One = doesn't compare. Use ==.", self.t[: self.i] + "=" + self.t[self.i :])
                self.bad(f"{self.peek()!r} can't stand here. Expected a comma or ].")

    def selector(self):
        c = self.peek()
        if c in "'\"":
            return Name(self.string())
        if self.eat("*"):
            return Wild()
        if self.eat("?"):
            self.blank()
            return Filter(self.either())
        if c == ":" or c == "-" or c.isdigit():
            return self.index_or_slice()
        if c == "(":
            self.bad("Scripts in brackets are from the first JSONPath, and the standard leaves them out. For the last item use [-1].")
        m = _NAME.match(self.t, self.i)
        if m:
            self.bad("A name inside brackets needs quotes.", f"{self.t[: self.i]}'{m[0]}'{self.t[m.end() :]}")
        if c == "@":
            self.bad("A test needs a question mark before it.", self.t[: self.i] + "?" + self.t[self.i :])
        self.bad(f"{c!r} can't begin a selector. Expected a quoted name, a number, a slice, * or ?.")

    def integer(self):
        start = self.i
        m = _INT.match(self.t, self.i)
        if not m:
            if self.t.startswith("-0", self.i):
                self.bad("-0 isn't allowed as a place in a list.", self.t[: self.i] + self.t[self.i + 1 :])
            self.bad("Expected a whole number.")
        self.i = m.end()
        if self.peek().isdigit():
            self.bad("A place in a list can't begin with a zero.", self.t[:start] + str(int(re.match(r"\d+", self.t[start:])[0])) + re.sub(r"^\d+", "", self.t[start:]), at=start)
        if self.peek() in (".", "e", "E") and self.peek():
            self.bad("A place in a list must be a whole number.", at=start)
        n = int(m[0])
        if abs(n) > BIGGEST:
            self.bad("This number is outside the range that JSON tools can hold exactly.", at=start)
        return n

    def index_or_slice(self):
        got = [None, None, None]
        if self.peek() != ":":
            got[0] = self.integer()
            back = self.i
            self.blank()
            if self.peek() != ":":
                self.i = back
                return Index(got[0])
        for k in (1, 2):
            if not self.eat(":"):
                break
            self.blank()
            if self.peek() == "-" or self.peek().isdigit():
                got[k] = self.integer()
                back = self.i
                self.blank()
                if self.peek() != ":":
                    self.i = back
        if self.peek() == ":":
            self.bad("A slice has at most two colons.")
        return Slice(*got)

    def string(self):
        q, start = self.peek(), self.i
        self.i += 1
        out = []
        while True:
            c = self.peek()
            if not c:
                self.bad("This quote is never closed.", at=start)
            self.i += 1
            if c == q:
                return "".join(out)
            if ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF:
                self.bad("Control characters and broken characters must be written as an escape, such as \\n or \\u000a.", at=self.i - 1)
            if c != "\\":
                out.append(c)
                continue
            e = self.peek()
            self.i += 1
            if e == q or (e and e in _ESCAPES):
                out.append(_ESCAPES.get(e, e))
            elif e == "u":
                out.append(self.unicode())
            else:
                self.bad(f"\\{e} isn't an escape that the standard knows.", self.t[: self.i - 2] + self.t[self.i - 1 :] if e else "", at=self.i - 2)

    def hex4(self):
        h = self.peek(4)
        if not re.fullmatch(r"[0-9A-Fa-f]{4}", h):
            self.bad("\\u needs exactly four hex digits.", at=self.i - 2)
        self.i += 4
        return int(h, 16)

    def unicode(self):
        a = self.hex4()
        if 0xDC00 <= a <= 0xDFFF:
            self.bad("This is the second half of a character pair, without the first.", at=self.i - 6)
        if 0xD800 <= a <= 0xDBFF:
            if not self.eat("\\u"):
                self.bad("This is the first half of a character pair, without the second.", at=self.i - 6)
            b = self.hex4()
            if not 0xDC00 <= b <= 0xDFFF:
                self.bad("The second half of this character pair is wrong.", at=self.i - 6)
            return chr(0x10000 + ((a - 0xD800) << 10) + b - 0xDC00)
        return chr(a)

    # tests inside ?

    def either(self):
        return self.chain("||", "or", self.both)

    def both(self):
        return self.chain("&&", "and", self.basic)

    def chain(self, sign, op, part):
        parts = [part()]
        while True:
            back = self.i
            self.blank()
            if self.eat(sign):
                self.blank()
                parts.append(part())
            else:
                if self.peek() == sign[0]:
                    self.bad(f"One {sign[0]} doesn't join tests. Use {sign}.", self.t[: self.i] + sign[0] + self.t[self.i :])
                if (m := re.match(r"(and|or)\b", self.t[self.i :], re.I)) and m[0].lower() == op:
                    self.bad(f"Use {sign}, not {m[0]!r}.", self.t[: self.i] + sign + self.t[self.i + len(m[0]) :])
                self.i = back
                return parts[0] if len(parts) == 1 else Logic(op, tuple(parts))

    def basic(self):
        start = self.i
        if self.eat("!"):
            self.blank()
            if self.peek() == "(":
                return Logic("not", (self.parens(),))
            inner, kind = self.operand()
            self.usable(inner, kind, start)
            self.no_compare(start)
            return Logic("not", (inner,))
        if self.peek() == "(":
            return self.parens()
        left, kind = self.operand()
        back = self.i
        self.blank()
        op = next((o for o in ("==", "!=", "<=", ">=", "<", ">") if self.eat(o)), None)
        if op is None:
            if self.peek() == "=" and self.peek(2) != "=~":
                self.bad("One = doesn't compare. Use ==.", self.t[: self.i] + "=" + self.t[self.i :])
            if self.peek(2) == "=~":
                self.bad("=~ isn't in the standard. Use match() for the whole text or search() for a part of it.")
            if m := re.match(r"(in|nin|contains|size|empty|subsetof)\b", self.t[self.i :], re.I):
                self.bad(f"{m[0]!r} isn't in the standard. Some libraries add it.")
            self.i = back
            self.usable(left, kind, start)
            return left
        if self.peek() == "=":
            self.bad(f"{op}= isn't in the standard. Use {op}.", self.t[: self.i] + self.t[self.i + 1 :])
        self.comparable(left, kind, start)
        self.blank()
        at = self.i
        right, kind = self.operand()
        self.comparable(right, kind, at)
        return Compare(left, op, right)

    def no_compare(self, start):
        back = self.i
        self.blank()
        if re.match(r"==|!=|<|>", self.t[self.i :]):
            self.bad("! applies only to the first part here. Put the comparison in round brackets.", at=start)
        self.i = back

    def parens(self):
        start = self.i
        self.eat("(")
        self.blank()
        inner = self.either()
        self.blank()
        if not self.eat(")"):
            self.bad("This round bracket is never closed.", at=start)
        self.no_compare_parens(start)
        return inner

    def no_compare_parens(self, start):
        back = self.i
        self.blank()
        if re.match(r"==|!=|<|>", self.t[self.i :]):
            self.bad("A test in round brackets is yes or no, and can't be compared with a value.", at=start)
        self.i = back

    def usable(self, x, kind, at):
        if kind == "literal":
            self.bad("A value on its own isn't a test. Compare it with something.", at=at)
        if kind == "value":
            self.bad(f"{x.name}() gives a value, not yes or no. Compare it with something.", at=at)

    def comparable(self, x, kind, at):
        if kind == "nodes" and not x.single:
            loose = next((s for s in x.steps if not s.tight), None)
            if loose and all(len(s.selectors) == 1 and not s.down and isinstance(s.selectors[0], (Name, Index)) for s in x.steps):
                self.bad("Inside a test, no blanks are allowed within these brackets.", self.t[: loose.start] + "[" + self.t[loose.start + 1 : loose.end - 1].strip(BLANK) + "]" + self.t[loose.end :], at=loose.start)
            self.bad("This part can find several values, and only one value can be compared.", at=at)
        if kind == "logical":
            self.bad(f"{x.name}() already answers yes or no, so it can't be compared.", at=at)

    def operand(self):
        """(part, kind) where kind is literal, nodes, value or logical."""
        c, start = self.peek(), self.i
        if c and c in "@$":
            self.i += 1
            return Query(self.steps(), c == "$"), "nodes"
        if c and c in "'\"":
            return Literal(self.string()), "literal"
        m = _FUNCTION.match(self.t, self.i)
        if m:
            if m[2]:
                self.bad("No blank is allowed between a function and its bracket.", self.t[: self.i] + m[1] + "(" + self.t[m.end() :])
            return self.call(m[1])
        for word, value in (("true", True), ("false", False), ("null", None)):
            if re.match(word + r"\b", self.t[self.i :]):
                self.i += len(word)
                return Literal(value), "literal"
        m = _NUMBER.match(self.t, self.i)
        if m:
            self.i = m.end()
            if re.match(r"[\w.]", self.peek() or " "):
                self.bad("This number isn't written the way JSON writes numbers.", at=start)
            return Literal(float(m[0]) if re.search(r"[.eE]", m[0]) else int(m[0])), "literal"
        if not c:
            self.bad("The test ends too early.")
        m = re.match(r"\w+", self.t[self.i :])
        if m and m[0].lower() in ("true", "false", "null"):
            self.bad(f"Write {m[0].lower()} in small letters.", self.t[: self.i] + m[0].lower() + self.t[self.i + len(m[0]) :])
        if m and m[0] and not m[0][0].isdigit():
            self.bad("Text needs quotes, and a name inside the item needs @. in front.", self.t[: self.i] + "@." + self.t[self.i :])
        if c == "[" or c == "{":
            self.bad("Lists and objects can't be written in a test. Compare with a path instead.")
        self.bad(f"{c!r} can't begin a part of a test. Expected @, $, a value or a function.")

    def call(self, name):
        start = self.i
        self.i += len(name) + 1
        if name not in FUNCTIONS:
            self.bad(f"The standard has no function called {name}(). It has {', '.join(FUNCTIONS)}.", at=start)
        gives, takes = FUNCTIONS[name]
        args = []
        self.blank()
        while self.peek() != ")":
            at = self.i
            args.append(self.argument(takes[len(args)] if len(args) < len(takes) else None, name, at))
            self.blank()
            if not self.eat(","):
                break
            self.blank()
            if self.peek() == ")":
                self.bad("There is nothing after this comma.")
        if not self.eat(")"):
            self.bad(f"{name}( is never closed.", at=start)
        if len(args) != len(takes):
            self.bad(f"{name}() takes {len(takes)} part{'s' * (len(takes) > 1)}, and got {len(args)}.", at=start)
        return Call(name, tuple(args)), gives

    def argument(self, wants, name, at):
        x, kind = self.operand()
        if wants == "nodes" and kind != "nodes":
            self.bad(f"{name}() takes a path, such as @.items.", at=at)
        if wants == "value" and (kind == "logical" or (kind == "nodes" and not x.single)):
            self.bad(f"{name}() takes one value here, and this part can find several." if kind == "nodes" else f"{name}() takes a value here, not yes or no.", at=at)
        return x


def parse(text):
    return _Reader(text).path()


def instead(problem):
    """The suggested address, but only when the standard allows it."""
    try:
        parse(problem.instead)
        return problem.instead
    except BadPath:
        return ""

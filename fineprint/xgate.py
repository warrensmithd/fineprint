"""The extraction gate: does every extracted row say exactly what the sheet says?

It checks fidelity, not validity. A CAS number that fails its check digit passes this
gate if the sheet printed it that way: copying the supplier's mistake is correct here,
and compute.py flags it later. What fails is any change the model made.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import cas as casmod
from .quantity import QuantityError, parse
from .sheet import QTY_SPAN, Row, section3


@dataclass
class XViolation:
    kind: str
    row: int | None  # index into the extracted rows; None for a row the model missed
    detail: str


@dataclass
class XResult:
    violations: list[XViolation] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # sheet lines no row covers

    @property
    def passed(self) -> bool:
        return not self.violations

    def bad_rows(self) -> set[int]:
        return {v.row for v in self.violations if v.row is not None}


def _norm(s: str) -> str:
    return " ".join(s.replace(" ", " ").split())


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _cells(line: str) -> list[str]:
    return [_norm(c) for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []


def table_lines(text: str) -> list[str]:
    """Composition rows as printed in section 3: table lines that aren't the header or the rule."""
    out = []
    for line in section3(text).splitlines():
        c = _cells(line)
        if len(c) >= 3 and c[0].lower() != "substance" and not set("".join(c)) <= {"-", " "}:
            out.append(_norm(line))
    return out


def check(rows: list[Row], text: str) -> XResult:
    r = XResult()
    sec = _norm(section3(text))
    covered: set[str] = set()
    seen: dict[str, int] = {}
    for i, row in enumerate(rows):
        q = _norm(row.quote)
        label = row.name or f"row {i + 1}"
        if not q or q not in sec:
            r.violations.append(XViolation("quote_not_in_sheet", i, f"{label}: the quoted text \"{row.quote}\" is not in section 3."))
            continue
        covered.add(q)
        cells = _cells(row.quote)
        if cells:
            fields = [("name", row.name, cells[0]), ("CAS", row.cas, cells[1]), ("concentration", row.concentration, cells[2])]
            for what, got, printed in fields:
                if _norm(got) != printed:
                    r.violations.append(XViolation(f"{what.lower()}_changed", i,
                                                   f"{label}: {what} is \"{got}\", but the sheet prints \"{printed}\"."))
        else:
            for what, got in (("name", row.name), ("CAS", row.cas)):
                if _norm(got) not in q:
                    r.violations.append(XViolation(f"{what.lower()}_changed", i, f"{label}: {what} \"{got}\" is not in its quote."))
            # The concentration must be a whole quantity in the quote, operator and all: "0.1 %" inside "<0.1 %" fails.
            spans = [_squash(m[0]) for m in QTY_SPAN.finditer(q)]
            if _squash(row.concentration) not in spans:
                printed = ", ".join(f'"{m[0].strip()}"' for m in QTY_SPAN.finditer(q)) or "nothing"
                r.violations.append(XViolation("concentration_changed", i,
                                               f"{label}: concentration is \"{row.concentration}\", but the sheet prints {printed}."))
        try:
            parse(row.concentration)
        except QuantityError:
            pass  # unreadable text is the supplier's problem; compute.py reports it
        key = _norm(row.quote)
        if key in seen:
            r.violations.append(XViolation("duplicate_row", i, f"{label}: the same line was extracted twice."))
        seen[key] = i

    lines = table_lines(text)
    for line in lines:
        if line not in covered:
            r.missing.append(line)
            r.violations.append(XViolation("row_missing", None, f"A composition row was not extracted: \"{line}\"."))
    if not lines:
        # No table markup (a plain PDF extraction): every concentration printed in section 3 must sit inside a quoted row.
        covered_spans = []
        for qq in covered:
            start = sec.find(qq)
            if start >= 0:
                covered_spans.append((start, start + len(qq)))
        for m in QTY_SPAN.finditer(sec):
            if not any(a <= m.start() and m.end() <= b for a, b in covered_spans):
                r.violations.append(XViolation("row_missing", None,
                                               f"A concentration in section 3, \"{m[0].strip()}\", is in no extracted row."))
    # Belt and braces for sheets without a clean table: every CAS-shaped token must belong to some row.
    got = {_norm(x.cas) for x in rows}
    for tok in casmod.find_all(section3(text)):
        if tok not in got and not any(tok in m for m in r.missing):
            r.violations.append(XViolation("cas_missing", None, f"CAS {tok} appears in section 3 but in no extracted row."))
    return r

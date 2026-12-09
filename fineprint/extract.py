"""The model reads section 3; the extraction gate checks every row; one repair; then stop.

Rows that still fail after the repair are not fixed by code. They are reported as
unresolved, and an unresolved row makes the verdict "can't tell".
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from . import xgate
from .cas import CAS_RE, check_digit
from .llm import LLM
from .reference import cas_for_name, names
from .sheet import Row

SYSTEM = """You copy the composition table (section 3) of a safety data sheet into JSON.
Return only a JSON array. One object per substance row, with these keys:
- "name": the substance name exactly as printed
- "cas": the CAS number exactly as printed, even if it looks wrong; if it is withheld, the words printed instead
- "concentration": the concentration exactly as printed, including any <, ≤, >, ≥, range, unit and decimal comma
- "quote": the full line the row came from, character for character
Rules: copy, never correct, convert, round or complete anything. Include every row, including rows after a page break."""

SIMULATIONS = {
    "drop_operator": "Drops a \"<\" or \"≤\"",
    "convert_unit": "Converts ppm to %",
    "normalize_decimal": "Turns a decimal comma into a point",
    "fix_cas": "Corrects a bad CAS check digit",
    "trust_name": "Replaces the CAS with the one the name implies",
    "skip_row": "Misses the last row",
    "guess_identity": "Guesses a withheld identity",
}


@dataclass
class Attempt:
    raw: str
    rows: list[Row]
    violations: list[xgate.XViolation]


@dataclass
class Extraction:
    rows: list[Row]  # rows that passed the gate
    unresolved: list[str]  # what could not be extracted reliably, in words
    source: str  # "model", "repair" or "partial"
    attempts: list[Attempt] = field(default_factory=list)


def prompt(text: str) -> str:
    return f"Copy section 3 of this sheet.\n\n<sheet>\n{text}\n</sheet>"


def parse_rows(raw: str) -> list[Row]:
    m = re.search(r"\[.*\]", raw, re.S)
    if not m:
        return []
    try:
        data = json.loads(m[0])
    except json.JSONDecodeError:
        return []
    out = []
    for d in data if isinstance(data, list) else []:
        if isinstance(d, dict):
            out.append(Row(str(d.get("name", "")), str(d.get("cas", "")), str(d.get("concentration", "")),
                           str(d.get("quote", ""))))
    return out


def _dump(rows: list[Row]) -> str:
    return json.dumps([vars(r) for r in rows], ensure_ascii=False)


def simulate(kind: str, rows: list[Row]) -> list[Row]:
    """The mistakes real models make when they read a sheet, for demos and tests."""
    out = []
    for r in rows:
        c, q, cas = r.concentration, r.quote, r.cas
        if kind == "drop_operator" and re.match(r"\s*(<=|<|≤)", c):
            c = re.sub(r"^\s*(<=|<|≤)\s*", "", c)
        elif kind == "convert_unit" and "ppm" in c:
            n = re.search(r"\d+", c)[0]
            c = f"{int(n) / 10000:g} %"
        elif kind == "normalize_decimal" and re.search(r"\d,\d", c):
            c = c.replace(",", ".")
        elif kind == "fix_cas" and CAS_RE.fullmatch(cas):
            m = CAS_RE.fullmatch(cas)
            good = f"{m[1]}-{m[2]}-{check_digit(m[1] + m[2])}"
            if good != cas:
                q, cas = q.replace(cas, good), good
        elif kind == "trust_name":
            by_name = cas_for_name(r.name)
            if by_name and by_name != cas and cas in names():
                q, cas = q.replace(cas, by_name), by_name
        elif kind == "guess_identity" and not CAS_RE.fullmatch(cas):
            q, cas = q.replace(cas, "9016-45-9"), "9016-45-9"
        out.append(Row(r.name, cas, c, q))
    if kind == "skip_row" and out:
        out = out[:-1]
    return out


def flow(text: str, simulate_kind: str | None = None, stubborn: bool = False):
    """The extraction loop as a generator: yields (system, user) when it needs the model, receives its text.
    One loop drives the sync CLI and the async browser demo. `stubborn` repeats a simulated mistake in the repair."""
    user = prompt(text)
    raw = yield SYSTEM, user
    rows = parse_rows(raw)
    if simulate_kind:
        rows = simulate(simulate_kind, rows)
        raw = _dump(rows)
    res = xgate.check(rows, text)
    attempts = [Attempt(raw, rows, res.violations)]
    if res.passed:
        return Extraction(rows, [], "model", attempts)

    feedback = "\n".join(f"- {v.detail}" for v in res.violations)
    retry = f"{user}\n\nYour last answer was rejected:\n{feedback}\nCopy the table again, fixing every point."
    raw2 = yield SYSTEM, retry
    rows2 = parse_rows(raw2)
    if simulate_kind and stubborn:
        rows2 = simulate(simulate_kind, rows2)
        raw2 = _dump(rows2)
    res2 = xgate.check(rows2, text)
    attempts.append(Attempt(raw2, rows2, res2.violations))
    if res2.passed:
        return Extraction(rows2, [], "repair", attempts)

    bad = res2.bad_rows()
    good = [r for i, r in enumerate(rows2) if i not in bad]
    return Extraction(good, [v.detail for v in res2.violations], "partial", attempts)


def drive(gen, complete):
    """Run a flow with a synchronous `complete(system, user)`."""
    try:
        req = next(gen)
        while True:
            req = gen.send(complete(*req))
    except StopIteration as done:
        return done.value


def run(text: str, llm: LLM, simulate_kind: str | None = None, stubborn: bool = False) -> Extraction:
    return drive(flow(text, simulate_kind, stubborn), llm.complete)

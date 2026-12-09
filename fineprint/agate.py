"""The answer gate: does the plain-English answer say exactly what code decided?

Checks, all code:
1. Every concentration, threshold and CAS number in the answer appears in the facts.
2. A printed "<", "≤", ">" or "≥" is kept, as a symbol or in words.
3. A range that decides the verdict is given with both ends, not collapsed to one.
4. The answer starts with the verdict: Yes, No or Can't tell, matching code.
5. Every row code could not decide is named.
6. A "can't tell" answer says to ask the supplier.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from .cas import find_all

QTY = re.compile(r"(\d{1,3}(?:,\d{3})+(?![\d,])|\d+(?:[.,]\d+)?)\s*(%|ppm|percent|per cent|mg/kg)", re.I)
THOUSANDS = re.compile(r"^\d{1,3}(?:,\d{3})+$")
# Numbers any answer may use: the whole, and the ppm conversion (1% = 10,000 ppm; 100% = 1,000,000 ppm).
ALWAYS = {Decimal(100), Decimal(1), Decimal(10000), Decimal(1000000)}
HYPOTHETICAL = ("if ", "exactly", "could", "would", "might", "may ")
NUMS = re.compile(r"\d+(?:[.,]\d+)?")
OP_WORDS = ("<", "≤", ">", "≥", "less than", "under ", "at most", "up to", "no more than", "not more than",
            "or less", "or below", "more than", "greater than", "at least", "over ", "or more", "below 0", "above 0")
CANT = re.compile(r"can'?t tell|cannot tell|can not tell|can'?t be (?:determined|told|confirmed)|cannot be (?:determined|confirmed)"
                  r"|not possible to (?:say|tell)|unclear|undetermined|it depends|not enough information", re.I)
LEAD = {"above": "Yes", "below": "No", "cant_tell": "Can't tell"}


@dataclass
class AViolation:
    kind: str
    detail: str


@dataclass
class AResult:
    violations: list[AViolation] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.violations


def _dec(s: str) -> Decimal | None:
    try:
        if THOUSANDS.match(s):  # "10,000" in an English answer is ten thousand
            return Decimal(s.replace(",", ""))
        return Decimal(s.replace(",", "."))
    except InvalidOperation:
        return None


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def stated_verdict(text: str) -> str | None:
    first = (_sentences(text) or [""])[0].replace("’", "'")
    if CANT.search(first):
        return "cant_tell"
    if re.match(r"^\W*yes\b", first, re.I):
        return "above"
    if re.match(r"^\W*no\b", first, re.I):
        return "below"
    return None


def allowed_numbers(packet: dict) -> set[Decimal]:
    blob = json.dumps(packet, ensure_ascii=False)
    blob = re.sub(r"\b\d{2,7}-\d{2}-\d\b", " ", blob)  # CAS numbers are checked separately
    return {d for d in (_dec(n) for n in NUMS.findall(blob)) if d is not None}


def _names_for(row: dict) -> set[str]:
    """Any name a reader would recognize: as printed, its abbreviation in brackets, its CAS, its reference names."""
    from .reference import names

    out = {row["name"].lower()}
    out |= {m.lower() for m in re.findall(r"\(([^()]+)\)", row["name"])}
    if row.get("cas"):
        out.add(row["cas"].lower())
        out |= {a.lower() for a in names().get(row["cas"], [])}
    return {n for n in out if len(n) >= 3}


def check(answer: str, packet: dict) -> AResult:
    r = AResult()
    text = answer.replace("’", "'")
    low = text.lower()
    ok_nums = allowed_numbers(packet) | ALWAYS
    ok_cas = set(find_all(json.dumps(packet)))

    for m in QTY.finditer(text):
        v = _dec(m[1])
        if v is not None and v not in ok_nums and v * Decimal("0.0001") not in ok_nums:
            r.violations.append(AViolation("unsupported_number", f"Answer says '{m[0]}'; the facts give no such value."))
    for c in find_all(text):
        if c not in ok_cas:
            r.violations.append(AViolation("unsupported_cas", f"Answer gives CAS {c}; the sheet does not."))

    rows = packet["decisive"]
    sents = _sentences(text)
    for row in rows:
        printed = row.get("printed") or ""
        op = re.match(r"\s*(<=|>=|<|>|≤|≥)", printed)
        nums = NUMS.findall(printed)
        if op and nums:
            v = _dec(nums[0])
            thr = _dec(row.get("threshold_pct") or "")
            for s in sents:
                vals = {_dec(n) for n in NUMS.findall(s)}
                sl = s.lower()
                if any(h in sl for h in HYPOTHETICAL):
                    continue  # "if it is exactly 0.1%, it would meet the threshold" reasons about a value; it doesn't state one
                if v == thr and "threshold" in sl:
                    continue  # the number is the threshold, not the substance's concentration
                if v in vals and not any(w in sl or w in s for w in OP_WORDS):
                    r.violations.append(AViolation(
                        "operator_dropped", f"Answer gives {row['name']} as {nums[0]} without the '{op[1]}' printed on the sheet: \"{s}\""))
                    break
        if row["status"] == "cant_tell" and not op and len(nums) == 2:
            a, b = (_dec(n) for n in nums)
            said = {_dec(n) for n in NUMS.findall(text)}
            if (a in said) != (b in said):
                r.violations.append(AViolation(
                    "range_collapsed", f"{row['name']} is printed as \"{printed}\"; the answer gives only one end of the range."))

    said = stated_verdict(text)
    want = packet["verdict"]
    if said is None:
        r.violations.append(AViolation("verdict_missing", f"Answer must start with \"{LEAD[want]}\"."))
    elif said != want:
        r.violations.append(AViolation("verdict_contradicted", f"Answer starts \"{LEAD[said]}\", but code decided \"{LEAD[want]}\"."))

    for row in rows:
        if row["status"] == "cant_tell" and row["name"] != "(not extracted)":
            if not any(n in low for n in _names_for(row)):
                r.violations.append(AViolation("undecided_row_omitted", f"Answer doesn't mention {row['name']}, which code could not decide."))
    if want == "cant_tell" and "supplier" not in low:
        r.violations.append(AViolation("supplier_missing", "A \"can't tell\" answer must say to confirm with the supplier."))
    return r

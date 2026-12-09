"""From rows to a verdict. Code decides; nothing here calls a model.

Each row gets a status: above, below, cant_tell or not_listed, with the reason in words.
The product is above if any row is above; otherwise can't tell if any row can't be
decided; otherwise below. "Can't tell" is a result, not an error: it means ask the supplier.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal

from . import cas as casmod
from .quantity import QuantityError, compare, parse, pct
from .reference import cas_for_name, listed, norm, names, primary_name
from .sheet import Row

WITHHELD = ("trade secret", "proprietary", "withheld", "confidential")


@dataclass
class RowResult:
    name: str
    cas: str
    concentration: str
    status: str
    reason: str
    listed_as: str | None = None
    threshold: str | None = None
    interval: str | None = None


@dataclass
class Verdict:
    verdict: str
    rows: list[RowResult]
    warnings: list[str] = field(default_factory=list)
    disclosed: tuple[str, str] | None = None  # the named ingredients' total, low to high, in %

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "rows": [asdict(r) for r in self.rows], "warnings": self.warnings,
                "disclosed": self.disclosed}


def _would(q, lst) -> str:
    s = compare(q, lst.threshold)
    word = {"above": "above", "below": "below", "cant_tell": "unclear against"}[s]
    return f"at {q.describe()} it would be {word} its {pct(lst.threshold)}% threshold"


def judge_row(r: Row) -> RowResult:
    base = dict(name=r.name, cas=r.cas, concentration=r.concentration)
    try:
        q = parse(r.concentration)
    except QuantityError as e:
        return RowResult(**base, status="cant_tell", reason=f"Concentration unreadable: {e}.")
    iv = q.describe()
    lists = listed()

    if any(w in r.cas.lower() for w in WITHHELD) or not casmod.CAS_RE.fullmatch(r.cas.strip()):
        return RowResult(**base, status="cant_tell", interval=iv,
                         reason=f"Identity withheld ({r.cas}), so it may be a listed substance. Ask the supplier.")
    if not casmod.is_valid(r.cas):
        by_name = cas_for_name(r.name)
        hint = ""
        if by_name and by_name in lists:
            hint = (f" The name matches {lists[by_name].name}, CAS {by_name}, a listed substance;"
                    f" {_would(q, lists[by_name])}.")
        return RowResult(**base, status="cant_tell", interval=iv,
                         reason=f"CAS {r.cas} fails its check digit.{hint} Ask the supplier; do not correct it.")
    known = names().get(r.cas)
    if known and norm(r.name) not in {norm(a) for a in known}:
        by_name = cas_for_name(r.name)
        name_part = f"{r.name} is {by_name}" if by_name else f"{r.name} is not a known name for it"
        lst = lists.get(r.cas)
        listed_part = f"; {primary_name(r.cas)} is listed, and {_would(q, lst)}" if lst else ""
        return RowResult(**base, status="cant_tell", interval=iv,
                         reason=f"Name and CAS disagree: CAS {r.cas} is {primary_name(r.cas)}, but {name_part}"
                                f"{listed_part}. Ask the supplier.")
    lst = lists.get(r.cas)
    if not lst:
        return RowResult(**base, status="not_listed", interval=iv, reason="Not on the reporting list.")
    s = compare(q, lst.threshold)
    why = {"above": f"{iv} is at or above the {pct(lst.threshold)}% threshold.",
           "below": f"{iv} is below the {pct(lst.threshold)}% threshold.",
           "cant_tell": f"{iv} includes values below the {pct(lst.threshold)}% threshold and values at or above it."}[s]
    return RowResult(**base, status=s, reason=why, listed_as=lst.name, threshold=pct(lst.threshold), interval=iv)


def judge(rows: list[Row], unresolved: list[str] | None = None) -> Verdict:
    """`unresolved` lists what extraction could not get right; each one makes the verdict can't tell."""
    results = [judge_row(r) for r in rows]
    for u in unresolved or []:
        results.append(RowResult(name="(not extracted)", cas="", concentration="", status="cant_tell",
                                 reason=f"Not extracted reliably, so it can't be checked: {u}"))
    warnings = []
    lows = highs = Decimal(0)
    for r in rows:
        try:
            q = parse(r.concentration)
        except QuantityError:
            continue
        lows += q.low
        highs += q.high
    if lows > 100:
        warnings.append(f"The lower bounds add up to {pct(lows)}%, which is more than 100%. Check the sheet with the supplier.")
    elif highs < 100:
        # A model spotted this first: a sheet only names some ingredients, so a listed substance could sit in the
        # undisclosed part. It doesn't change what section 3 shows, so it is a warning, not a verdict.
        warnings.append(f"The named ingredients add up to {pct(lows)}% to {pct(highs)}%, so at least {pct(100 - highs)}% "
                        "of the product is not named in section 3. The verdict covers only what the sheet discloses.")
    statuses = {r.status for r in results}
    verdict = "above" if "above" in statuses else "cant_tell" if "cant_tell" in statuses else "below"
    return Verdict(verdict, results, warnings, (pct(lows), pct(highs)) if rows else None)

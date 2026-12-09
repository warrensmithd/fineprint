"""One sheet, end to end: extract, gate, compute, explain, gate again.

1. The model copies section 3; the extraction gate checks every row (extract.py).
2. Code decides above, below or can't tell (compute.py).
3. The model explains the decision in plain English.
4. The answer gate checks it; one repair; then the code-written facts go out instead.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from . import agate, compute, extract
from .llm import LLM, get_llm
from .reference import listed

LIST_NAME = "Listed Substance Register (fictional)"

SYSTEM = """You explain a compliance check to someone who is not a chemist.
Use only the facts inside <facts>. Rules:
- Start with exactly one of: "Yes.", "No." or "Can't tell."
- Copy every concentration as printed, keeping <, ≤, >, ≥ and both ends of a range. Never convert, round or correct a number.
- Never correct a CAS number. Name every substance whose status is cant_tell and say why.
- If the verdict is cant_tell, say what to confirm with the supplier.
- If there is a warning, mention it in one sentence, using only the numbers it gives.
- Four sentences or fewer. Plain words."""

RAW_SYSTEM = ("Answer the question using the safety data sheet inside <sheet> and the reporting list inside <list>. "
              "Start with Yes, No or Can't tell. Be brief and use plain words.")

ANSWER_SIMULATIONS = {
    "confident": "Gives a yes or no when code can't tell",
    "flatten": "Drops an operator or collapses a range",
    "omit": "Leaves out the substance code couldn't decide",
}


def product_name(text: str) -> str:
    m = re.search(r"Product name:\s*(.+)", text)
    return m[1].strip() if m else "this product"


def question(product: str) -> str:
    return (f"Does section 3 of the safety data sheet for \"{product}\" show any substance on the {LIST_NAME} "
            "at or above its reporting threshold? Start with Yes, No or Can't tell, then explain.")


def packet_for(text: str, v: compute.Verdict) -> dict:
    decisive = []
    for r in v.rows:
        if r.status == "not_listed":
            continue
        decisive.append({"name": r.name, "cas": r.cas, "printed": r.concentration, "interval": r.interval,
                         "threshold_pct": r.threshold, "status": r.status, "reason": r.reason})
    thresholds = [{"name": s.name, "cas": s.cas, "threshold_pct": str(s.threshold)} for s in listed().values()]
    return {"product": product_name(text), "list": LIST_NAME, "list_thresholds": thresholds,
            "verdict": v.verdict, "decisive": decisive,
            "disclosed_total_pct": {"low": v.disclosed[0], "high": v.disclosed[1]} if v.disclosed else None,
            "not_listed": [{"name": r.name, "cas": r.cas, "printed": r.concentration}
                           for r in v.rows if r.status == "not_listed"], "warnings": v.warnings}


def render_facts(p: dict) -> str:
    """The code-written answer: plain, and always right. Also the mock model's answer."""
    out = [f"{agate.LEAD[p['verdict']]}."]
    for r in p["decisive"]:
        if r["name"] == "(not extracted)":
            out.append(r["reason"])
        else:
            out.append(f"{r['name']} ({r['cas']}) is printed as \"{r['printed']}\". {r['reason']}")
    if p["verdict"] == "cant_tell" and not any("supplier" in s.lower() for s in out):
        out.append("Confirm the composition with the supplier.")
    if p["verdict"] == "below" and not p["decisive"]:
        out.append("No substance on the list appears in section 3.")
    out += p.get("warnings") or []
    return " ".join(out)


def simulate_answer(kind: str, p: dict) -> str:
    good = render_facts(p)
    if kind == "confident" and p["verdict"] == "cant_tell":
        return "Yes." + good.split(".", 1)[1].replace("Ask the supplier", "").replace("supplier", "maker")
    if kind == "flatten":
        s = re.sub(r"≥ [\d.]+% and ≤ ", "", good)
        for r in p["decisive"]:
            nums = re.findall(r"\d+(?:[.,]\d+)?", r["printed"] or "")
            if nums:
                s = s.replace(f"\"{r['printed']}\"", f"{nums[-1]} %")
                s = re.sub(rf"[<>≤≥]\s*{re.escape(nums[-1])}%", f"{nums[-1]}%", s)
        return s
    if kind == "omit":
        keep = [r for r in p["decisive"] if r["status"] != "cant_tell"]
        return render_facts({**p, "decisive": keep}).replace("Confirm the composition with the supplier.", "")
    return good


@dataclass
class Attempt:
    text: str
    violations: list


@dataclass
class Result:
    product: str
    extraction: extract.Extraction
    verdict: compute.Verdict
    packet: dict
    answer: str
    source: str  # model, repair or facts
    attempts: list[Attempt] = field(default_factory=list)

    def to_dict(self) -> dict:
        ex = self.extraction
        return {
            "product": self.product, "answer": self.answer, "source": self.source, "facts": self.packet,
            "extraction": {"source": ex.source, "unresolved": ex.unresolved,
                           "rows": [vars(r) for r in ex.rows],
                           "attempts": [{"rows": [vars(r) for r in a.rows], "violations": [vars(v) for v in a.violations]}
                                        for a in ex.attempts]},
            "attempts": [{"text": a.text, "violations": [vars(v) for v in a.violations]} for a in self.attempts],
            "verdict": self.verdict.to_dict(),
            "ungated_verdict": compute.judge(ex.attempts[0].rows).verdict,
        }


def _flow(text: str, ex: extract.Extraction, answer_sim: str | None):
    v = compute.judge(ex.rows, ex.unresolved)
    p = packet_for(text, v)
    user = f"{question(p['product'])}\n\n<facts>{json.dumps(p, ensure_ascii=False)}</facts>"
    first = simulate_answer(answer_sim, p) if answer_sim else (yield SYSTEM, user)
    res = agate.check(first, p)
    attempts = [Attempt(first, res.violations)]
    if res.passed:
        return Result(p["product"], ex, v, p, first, "model", attempts)
    feedback = "\n".join(f"- {x.detail}" for x in res.violations)
    second = yield SYSTEM, f"{user}\n\nYour last answer was rejected:\n{feedback}\nAnswer again, fixing every point."
    res2 = agate.check(second, p)
    attempts.append(Attempt(second, res2.violations))
    if res2.passed:
        return Result(p["product"], ex, v, p, second, "repair", attempts)
    return Result(p["product"], ex, v, p, render_facts(p), "facts", attempts)


class _AnswerMock:
    """Wraps any LLM. The mock model can only copy tables, so its explanations come from render_facts."""

    def __init__(self, llm: LLM):
        self.llm = llm

    def complete(self, system: str, user: str) -> str:
        if self.llm.name == "mock" and "<facts>" in user:
            s, e = user.find("<facts>"), user.find("</facts>")
            return render_facts(json.loads(user[s + 7:e]))
        return self.llm.complete(system, user)


def flow(text: str, *, extract_sim: str | None = None, answer_sim: str | None = None, stubborn: bool = False):
    """The whole run as one generator: extraction, then explanation. Yields (system, user) for each model call."""
    ex = yield from extract.flow(text, extract_sim, stubborn)
    return (yield from _flow(text, ex, answer_sim))


def run(text: str, llm: LLM | None = None, *, extract_sim: str | None = None, answer_sim: str | None = None,
        stubborn: bool = False) -> Result:
    llm = llm or get_llm()
    return extract.drive(flow(text, extract_sim=extract_sim, answer_sim=answer_sim, stubborn=stubborn),
                         _AnswerMock(llm).complete)


async def run_async(text: str, complete, *, extract_sim: str | None = None, answer_sim: str | None = None,
                    stubborn: bool = False) -> Result:
    """Same flow; `complete(system, user)` is awaited. Used by the in-browser demo."""
    gen = flow(text, extract_sim=extract_sim, answer_sim=answer_sim, stubborn=stubborn)
    try:
        req = next(gen)
        while True:
            req = gen.send(await complete(*req))
    except StopIteration as done:
        return done.value


def raw_prompt(text: str) -> str:
    lst = "\n".join(f"- {s.name}, CAS {s.cas}: reportable at or above {s.threshold}%" for s in listed().values())
    return f"{question(product_name(text))}\n\n<list>\n{lst}\n</list>\n\n<sheet>\n{text}\n</sheet>"

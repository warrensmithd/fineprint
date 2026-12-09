"""Benchmark: a real model on the ten sheets, two ways.

    python bench/run.py --runs 3
    python bench/summarize.py bench/results-<date>.json

pipeline: model extracts, extraction gate, code decides, model explains, answer gate.
          The first extraction is also scored with no gate (the verdict you'd ship without one).
raw:      model reads the sheet and the list and answers directly. Its answer is checked by
          the same answer gate, against the facts code computes from the answer key.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from fineprint import agate, compute, pipeline, sheet  # noqa: E402
from fineprint.llm import get_llm  # noqa: E402
from fineprint.reference import SHEETS  # noqa: E402

TRUTH = yaml.safe_load((SHEETS / "truth.yaml").read_text())


def _n(s: str) -> str:
    return " ".join(str(s).split())


def row_accuracy(got, want) -> dict:
    key = lambda r: (_n(r.name), _n(r.cas))  # noqa: E731
    g = {key(r): r for r in got}
    fields = {"name": 0, "cas": 0, "concentration": 0}
    found = 0
    for w in want:
        r = g.get(key(w))
        if not r:
            continue
        found += 1
        for f in fields:
            fields[f] += _n(getattr(r, f)) == _n(getattr(w, f))
    return {"rows": len(want), "found": found, **fields, "extra": max(0, len(got) - found)}


def run_pipeline(sid: str, llm, source: str = "text") -> dict:
    text = sheet.load(sid, source=source)
    t0 = time.perf_counter()
    r = pipeline.run(text, llm)
    first = r.extraction.attempts[0]
    ungated = compute.judge(first.rows).verdict
    return {"sheet": sid, "mode": "pipeline", "truth": TRUTH[sid]["verdict"], "verdict": r.packet["verdict"],
            "ungated_verdict": ungated, "extraction_source": r.extraction.source,
            "first_extraction_violations": [vars(v) for v in first.violations],
            "row_accuracy": row_accuracy(first.rows, sheet.reference_rows(sheet.load(sid))),
            "answer_source": r.source, "stated_verdict": agate.stated_verdict(r.answer),
            "result": r.to_dict(), "s": round(time.perf_counter() - t0, 1)}


def run_raw(sid: str, llm, source: str = "text") -> dict:
    text = sheet.load(sid, source=source)
    t0 = time.perf_counter()
    answer = llm.complete(pipeline.RAW_SYSTEM, pipeline.raw_prompt(text))
    truth_packet = pipeline.packet_for(text, compute.judge(sheet.reference_rows(sheet.load(sid))))
    g = agate.check(answer, truth_packet)
    return {"sheet": sid, "mode": "raw", "truth": TRUTH[sid]["verdict"], "stated_verdict": agate.stated_verdict(answer),
            "answer": answer, "violations": [vars(v) for v in g.violations], "s": round(time.perf_counter() - t0, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--provider")
    ap.add_argument("--mode", choices=["both", "pipeline", "raw"], default="both")
    ap.add_argument("--sheets", nargs="*")
    ap.add_argument("--source", choices=["text", "pdf"], default="text",
                    help="text: tidy Markdown tables; pdf: a plain text extraction of the PDF, one cell per line")
    ap.add_argument("--out")
    a = ap.parse_args()
    llm = get_llm(a.provider)
    if llm.name == "mock":
        print("WARNING: provider is mock. The mock reads every sheet perfectly, so these results measure nothing.\n"
              "Set FINEPRINT_PROVIDER=anthropic and ANTHROPIC_API_KEY to benchmark a real model.", flush=True)
    else:
        print(f"Provider: {llm.name} ({getattr(llm, 'model', '')})", flush=True)
    suffix = "" if a.source == "text" else f"-{a.source}"
    out = Path(a.out or ROOT / "bench" / f"results-{date.today().isoformat()}{suffix}.json")
    ids = a.sheets or sheet.ids()
    modes = ["pipeline", "raw"] if a.mode == "both" else [a.mode]
    results = []
    failures = 0
    for run in range(1, a.runs + 1):
        for sid in ids:
            for m in modes:
                try:
                    res = run_pipeline(sid, llm, a.source) if m == "pipeline" else run_raw(sid, llm, a.source)
                except Exception as e:  # record the failure, with its underlying cause
                    cause = e.__cause__ or e.__context__
                    res = {"sheet": sid, "mode": m, "error": repr(e) + (f" caused by {cause!r}" if cause else "")}
                res["run"] = run
                results.append(res)
                if "error" in res:
                    failures += 1
                    print(f"run {run} {sid} {m:8} ERROR {res['error']}", flush=True)
                    if failures >= 3 and len(results) == failures:
                        print("Stopping: the first three calls all failed, so nothing will work. Fix the error above first.")
                        sys.exit(1)
                    continue
                ok = res.get("stated_verdict") == res.get("truth")
                print(f"run {run} {sid} {m:8} {'ok ' if ok else 'BAD'} {res.get('stated_verdict')} (truth {res.get('truth')})", flush=True)
                out.write_text(json.dumps({"provider": llm.name, "model": getattr(llm, "model", None), "source": a.source,
                                           "results": results}, indent=1, ensure_ascii=False))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()

"""Summarize a results file as Markdown: python bench/summarize.py bench/results-<date>.json"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

LEAD = {"above": "Yes", "below": "No", "cant_tell": "Can't tell", None: "(none)"}


def main(path: str) -> None:
    data = json.loads(Path(path).read_text())
    rs = [r for r in data["results"] if "error" not in r]
    errs = [r for r in data["results"] if "error" in r]
    pipe = [r for r in rs if r["mode"] == "pipeline"]
    raw = [r for r in rs if r["mode"] == "raw"]
    print(f"# Fineprint benchmark: {data['provider']} {data.get('model') or ''}, source: {data.get('source', 'text')}\n")
    print("| Setup | Right verdict |\n| --- | --- |")
    if pipe:
        print(f"| Pipeline, no extraction gate | {sum(r['ungated_verdict'] == r['truth'] for r in pipe)} of {len(pipe)} |")
        print(f"| Pipeline, gated (final answer) | {sum(r['stated_verdict'] == r['truth'] for r in pipe)} of {len(pipe)} |")
    if raw:
        print(f"| Raw: model reads the sheet | {sum(r['stated_verdict'] == r['truth'] for r in raw)} of {len(raw)} |")
    if pipe:
        acc = Counter()
        for r in pipe:
            acc.update(r["row_accuracy"])
        print(f"\nFirst extraction: {acc['found']} of {acc['rows']} rows found; exact name {acc['name']}, "
              f"CAS {acc['cas']}, concentration {acc['concentration']}; {acc['extra']} extra rows.")
        fired = Counter(v["kind"] for r in pipe for v in r["first_extraction_violations"])
        print(f"Extraction gate fired on {sum(bool(r['first_extraction_violations']) for r in pipe)} of {len(pipe)} first drafts: {dict(fired)}")
        print(f"Extraction outcome: {dict(Counter(r['extraction_source'] for r in pipe))}; "
              f"answer outcome: {dict(Counter(r['answer_source'] for r in pipe))}")
    print("\n## By sheet\n\n| Sheet | Truth | No gate | Gated | Raw |\n| --- | --- | --- | --- | --- |")
    by = defaultdict(lambda: defaultdict(list))
    for r in rs:
        by[r["sheet"]][r["mode"]].append(r)
    for sid in sorted(by):
        p, w = by[sid]["pipeline"], by[sid]["raw"]
        truth = (p or w)[0]["truth"]
        f = lambda xs, k: ", ".join(LEAD[x[k]] for x in xs) or "-"  # noqa: E731
        print(f"| {sid} | {LEAD[truth]} | {f(p, 'ungated_verdict')} | {f(p, 'stated_verdict')} | {f(w, 'stated_verdict')} |")
    if raw:
        kinds = Counter(v["kind"] for r in raw for v in r["violations"])
        print(f"\nRaw answers the answer gate would have stopped: {sum(bool(r['violations']) for r in raw)} of {len(raw)}: {dict(kinds)}")
    if errs:
        print(f"\n{len(errs)} errors: {[e['error'][:80] for e in errs[:3]]}")


if __name__ == "__main__":
    main(sys.argv[1])

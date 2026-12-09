"""Re-grade recorded answers with the current gates. No model calls.

    python bench/rescore.py bench/results-<date>.json

Useful after fixing a false block: the drafts stay the same, only the checks change.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fineprint import agate, compute, pipeline, sheet, xgate  # noqa: E402


def main(path: str) -> None:
    data = json.loads(Path(path).read_text())
    changed = Counter()
    for r in data["results"]:
        if "error" in r:
            continue
        text = sheet.load(r["sheet"], source=data.get("source", "text"))
        if r["mode"] == "raw":
            p = pipeline.packet_for(text, compute.judge(sheet.reference_rows(sheet.load(r["sheet"]))))
            new = [vars(v) for v in agate.check(r["answer"], p).violations]
            changed["raw blocked before"] += bool(r["violations"])
            changed["raw blocked now"] += bool(new)
            r["violations"] = new
            r["stated_verdict"] = agate.stated_verdict(r["answer"])
        else:
            att = r["result"]["extraction"]["attempts"][0]
            rows = [sheet.Row(**x) for x in att["rows"]]
            new = [vars(v) for v in xgate.check(rows, text).violations]
            changed["extraction blocked before"] += bool(r["first_extraction_violations"])
            changed["extraction blocked now"] += bool(new)
            r["first_extraction_violations"] = new
            for a in r["result"]["attempts"]:
                before = bool(a["violations"])
                a["violations"] = [vars(v) for v in agate.check(a["text"], r["result"]["facts"]).violations]
                changed["answer drafts blocked before"] += before
                changed["answer drafts blocked now"] += bool(a["violations"])
    out = Path(path).with_name(Path(path).stem + "-rescored.json")
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    print(dict(changed))
    print(f"wrote {out}")


if __name__ == "__main__":
    main(sys.argv[1])

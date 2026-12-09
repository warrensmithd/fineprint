"""The demo's handlers in plain Python, with no web framework.

The claude.ai artifact runs this file in the browser under Pyodide, and web/dev_server.py
serves it locally for testing. Requests and responses are plain dicts.
"""
from __future__ import annotations

import re

import yaml

from . import extract, pipeline, sheet
from .quantity import pct
from .reference import SHEETS, listed

MAX_TEXT = 20000


class ApiError(Exception):
    """A bad request; the message is safe to show the visitor."""


def config(provider: str) -> dict:
    truth = yaml.safe_load((SHEETS / "truth.yaml").read_text())
    sheets = []
    for sid in sheet.ids():
        text = sheet.load(sid)
        sheets.append({"id": sid, "product": pipeline.product_name(text), "trap": truth[sid].get("trap", ""),
                       "verdict": truth[sid]["verdict"]})
    return {"provider": provider, "sheets": sheets, "list": pipeline.LIST_NAME,
            "listed": [{"name": s.name, "cas": s.cas, "threshold_pct": pct(s.threshold)} for s in listed().values()],
            "extract_simulations": extract.SIMULATIONS, "answer_simulations": pipeline.ANSWER_SIMULATIONS}


def get_sheet(body: dict) -> dict:
    sid, source = body.get("id"), body.get("source", "text")
    if sid not in sheet.ids() or source not in sheet.SOURCES:
        raise ApiError("No such sheet.")
    text = sheet.load(sid, source=source)
    return {"id": sid, "source": source, "text": text, "section3": sheet.section3(text).strip("\n")}


def with_section3(text: str, new: str) -> str:
    """Put an edited section 3 back into the sheet, keeping every other section as it was."""
    m = sheet.SEC3.search(text)
    if not m:
        raise ApiError("This sheet has no section 3.")
    return text[:m.start(1)] + "\n" + new.strip("\n") + "\n\n" + text[m.end(1):]


def _request(body: dict) -> tuple[str, dict]:
    text = get_sheet(body)["text"]
    if body.get("section3") is not None:
        if len(body["section3"]) > MAX_TEXT:
            raise ApiError("Section 3 is too long for the demo.")
        text = with_section3(text, body["section3"])
    ex, ans = body.get("extract_sim") or None, body.get("answer_sim") or None
    if ex and ex not in extract.SIMULATIONS:
        raise ApiError("Unknown extraction mistake.")
    if ans and ans not in pipeline.ANSWER_SIMULATIONS:
        raise ApiError("Unknown answer mistake.")
    return text, {"extract_sim": ex, "answer_sim": ans, "stubborn": bool(body.get("stubborn"))}


def run(body: dict, llm) -> dict:
    text, kw = _request(body)
    out = pipeline.run(text, llm, **kw).to_dict()
    out["provider"] = llm.name
    return out


async def run_async(body: dict, complete, provider: str) -> dict:
    text, kw = _request(body)
    out = (await pipeline.run_async(text, complete, **kw)).to_dict()
    out["provider"] = provider
    return out

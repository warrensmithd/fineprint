"""Reading a sheet's text: finding section 3 and its rows.

`reference_rows` is a plain table reader for the synthetic sheets. It is the answer key
the tests and the mock model use. Real sheets are what the model is for; this reader
only works because these sheets use one table layout.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import cas as casmod

SHEETS = Path(__file__).resolve().parent.parent / "sheets"
SEC3 = re.compile(r"^##?\s*Section 3\b.*?$(.*?)^##?\s*Section 4\b", re.S | re.M | re.I)


@dataclass(frozen=True)
class Row:
    name: str
    cas: str
    concentration: str
    quote: str = ""  # the exact text the row was read from


def load(sheet_id: str, directory: Path | None = None) -> str:
    return ((directory or SHEETS) / "text" / f"{sheet_id}.md").read_text()


def ids(directory: Path | None = None) -> list[str]:
    return sorted(p.stem for p in ((directory or SHEETS) / "text").glob("*.md"))


def section3(text: str) -> str:
    m = SEC3.search(text)
    return m[1] if m else ""


def reference_rows(text: str) -> list[Row]:
    out = []
    for line in section3(text).splitlines():
        if not line.strip().startswith("|"):
            continue  # page headers and footers also use "|", but never start a line with it
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 3 or cells[0] in ("Substance", "---") or set(cells[0]) <= {"-", " "}:
            continue
        out.append(Row(cells[0], cells[1], cells[2], line.strip()))
    return out


def cas_tokens(text: str) -> list[str]:
    """CAS-shaped tokens in section 3, across page breaks: the completeness count."""
    return casmod.find_all(section3(text))

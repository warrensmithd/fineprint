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
SEC3 = re.compile(r"^#*\s*Section 3\b.*?$(.*?)^#*\s*Section 4\b", re.S | re.M | re.I)
SOURCES = {"text": ("text", "md"), "pdf": ("pdftext", "txt")}


@dataclass(frozen=True)
class Row:
    name: str
    cas: str
    concentration: str
    quote: str = ""  # the exact text the row was read from


def load(sheet_id: str, directory: Path | None = None, source: str = "text") -> str:
    """`text` is the tidy Markdown version; `pdf` is a plain text extraction of the PDF."""
    folder, ext = SOURCES[source]
    return ((directory or SHEETS) / folder / f"{sheet_id}.{ext}").read_text()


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


QTY_SPAN = re.compile(r"(?:<=|>=|≤|≥|<|>)?\s*\d+(?:[.,]\d+)?(?:\s*(?:-|–|to)\s*(?:<=|>=|≤|≥|<|>)?\s*\d+(?:[.,]\d+)?)?\s*(?:%|ppm|mg/kg)")


def reference_rows_plain(text: str) -> list[Row]:
    """The answer key for a plain PDF text extraction: name, CAS and concentration on three lines."""
    lines = [l.replace("\f", "").strip() for l in section3(text).splitlines()]
    lines = [l for l in lines if l]
    out, i = [], 0
    while i + 2 < len(lines):
        name, cas, conc = lines[i:i + 3]
        if QTY_SPAN.fullmatch(conc) and name not in ("Substance", "CAS No.", "Concentration"):
            out.append(Row(name, cas, conc, f"{name} {cas} {conc}"))
            i += 3
        else:
            i += 1
    return out


def any_rows(text: str) -> list[Row]:
    return reference_rows(text) or reference_rows_plain(text)


def cas_tokens(text: str) -> list[str]:
    """CAS-shaped tokens in section 3, across page breaks: the completeness count."""
    return casmod.find_all(section3(text))

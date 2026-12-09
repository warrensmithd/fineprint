"""Render the synthetic safety data sheets from spec.yaml, as text and as PDF.

    python sheets/build.py

Writes sheets/text/FP-xx.md (a tidy text version), sheets/pdf/FP-xx.pdf, and
sheets/pdftext/FP-xx.txt (what a plain PDF text extraction gives, which is messier). All suppliers and products are fictional.
"""
from __future__ import annotations

from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
BOILER = {
    4: ("First-aid measures", "Eyes: rinse with water for several minutes. Skin: wash with soap and water. If swallowed: get medical advice."),
    5: ("Fire-fighting measures", "Use dry chemical, foam or carbon dioxide. Do not use a solid water stream."),
    6: ("Accidental release measures", "Ventilate the area. Absorb with inert material and place in a closed container."),
    7: ("Handling and storage", "Keep the container closed. Store in a cool, well-ventilated place."),
    8: ("Exposure controls and personal protection", "Wear protective gloves and eye protection."),
    9: ("Physical and chemical properties", "Liquid. Characteristic odour."),
    10: ("Stability and reactivity", "Stable under normal conditions."),
    11: ("Toxicological information", "See section 2 for the hazard statements."),
    12: ("Ecological information", "No data available."),
    13: ("Disposal considerations", "Dispose of in line with local regulations."),
    14: ("Transport information", "See the shipping documents."),
    15: ("Regulatory information", "This sheet is fictional and was written for a software demonstration."),
    16: ("Other information", "Revision 3. Fictional document; not for use with any real product."),
}


def sections(s: dict) -> list[tuple[int, str, list[str]]]:
    """Each section as (number, title, lines). Section 3 lines are table rows."""
    out = [
        (1, "Identification", [f"Product name: {s['product']}", f"Supplier: {s['supplier']} (fictional)",
                               f"Recommended use: {s['use']}", "Emergency telephone: 000-000-0000 (fictional)"]),
        (2, "Hazard identification", [f"Signal word: {s['signal']}", *s["hazards"]]),
        (3, "Composition and information on ingredients", []),
    ]
    out += [(n, t, [body]) for n, (t, body) in BOILER.items()]
    return out


def table_md(rows: list[list[str]]) -> list[str]:
    return [f"| {n} | {c} | {q} |" for n, c, q in rows]


def to_text(s: dict) -> str:
    lines = [f"# Safety Data Sheet: {s['product']}", "", f"{s['supplier']} (fictional) | Revision 3", ""]
    for n, title, body in sections(s):
        lines += [f"## Section {n}: {title}", ""]
        if n == 3:
            rows = s["rows"]
            split = s.get("page_break_before", len(rows))
            lines += ["| Substance | CAS No. | Concentration |", "| --- | --- | --- |", *table_md(rows[:split])]
            if split < len(rows):
                lines += ["", "Page 1 of 3", "\f", f"Safety Data Sheet: {s['product']} | Revision 3 | Page 2 of 3", "",
                          *table_md(rows[split:])]
            if s.get("note"):
                lines += ["", s["note"]]
            lines.append("")
        else:
            lines += [*body, ""]
    return "\n".join(lines)


def to_pdf(s: dict, path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    # A font with the ≤ and ≥ glyphs; the built-in Helvetica has neither.
    font = "DejaVuSans"
    try:
        pdfmetrics.registerFont(TTFont(font, "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    except Exception:
        font = "Helvetica"
    st = getSampleStyleSheet()
    for k in ("Title", "Normal", "Heading3"):
        st[k].fontName = font
    doc = SimpleDocTemplate(str(path), pagesize=LETTER, title=f"Safety Data Sheet: {s['product']}")
    head = ["Substance", "CAS No.", "Concentration"]
    style = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 9),
                        ("FONTNAME", (0, 0), (-1, -1), font)])
    flow = [Paragraph(f"Safety Data Sheet: {s['product']}", st["Title"]),
            Paragraph(f"{s['supplier']} (fictional) | Revision 3", st["Normal"]), Spacer(1, 12)]
    for n, title, body in sections(s):
        flow.append(Paragraph(f"Section {n}: {title}", st["Heading3"]))
        if n == 3:
            rows, split = s["rows"], s.get("page_break_before", len(s["rows"]))
            flow.append(Table([head, *rows[:split]], style=style))
            if split < len(rows):
                flow += [PageBreak(), Table(rows[split:], style=style)]
            if s.get("note"):
                flow.append(Paragraph(s["note"], st["Normal"]))
        else:
            flow += [Paragraph(b.replace("&", "&amp;"), st["Normal"]) for b in body]
    doc.build(flow)


def pdf_text(path: Path) -> str:
    """What a plain PDF text extraction gives: no table markup, one cell per line, page breaks as form feeds."""
    from pypdf import PdfReader

    return "\f".join(p.extract_text() for p in PdfReader(str(path)).pages)


def main() -> None:
    spec = yaml.safe_load((HERE / "spec.yaml").read_text())
    (HERE / "text").mkdir(exist_ok=True)
    (HERE / "pdf").mkdir(exist_ok=True)
    (HERE / "pdftext").mkdir(exist_ok=True)
    for s in spec:
        (HERE / "text" / f"{s['id']}.md").write_text(to_text(s))
        to_pdf(s, HERE / "pdf" / f"{s['id']}.pdf")
        (HERE / "pdftext" / f"{s['id']}.txt").write_text(pdf_text(HERE / "pdf" / f"{s['id']}.pdf"))
    print(f"built {len(spec)} sheets")


if __name__ == "__main__":
    main()

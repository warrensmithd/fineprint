"""The same sheets as a plain PDF text extraction: no table markup, one cell per line."""
import pytest
import yaml

from fineprint import compute, extract, sheet, xgate
from fineprint.llm import MockLLM
from fineprint.reference import SHEETS

TRUTH = yaml.safe_load((SHEETS / "truth.yaml").read_text())


@pytest.mark.parametrize("sid", sheet.ids())
def test_pdf_text_reaches_the_same_verdict(sid):
    t = sheet.load(sid, source="pdf")
    rows = sheet.reference_rows_plain(t)
    assert xgate.check(rows, t).passed
    assert compute.judge(rows).verdict == TRUTH[sid]["verdict"]


@pytest.mark.parametrize("sid,kind,fires", [
    ("FP-02", "drop_operator", "concentration_changed"),
    ("FP-03", "drop_operator", "concentration_changed"),
    ("FP-06", "normalize_decimal", "concentration_changed"),
    ("FP-09", "skip_row", "row_missing"),
    ("FP-08", "skip_row", "row_missing"),
    ("FP-07", "fix_cas", "quote_not_in_sheet"),
])
def test_gate_catches_mistakes_without_table_markup(sid, kind, fires):
    e = extract.run(sheet.load(sid, source="pdf"), MockLLM(), kind)
    assert fires in {v.kind for v in e.attempts[0].violations}
    assert compute.judge(e.rows, e.unresolved).verdict == TRUTH[sid]["verdict"]


def test_quote_may_join_lines_with_spaces():
    t = sheet.load("FP-09", source="pdf")
    rows = [sheet.Row("Lead", "7439-92-1", "0.08 %", "Lead\n7439-92-1\n0.08 %")] + sheet.reference_rows_plain(t)[:3]
    assert xgate.check(rows, t).passed

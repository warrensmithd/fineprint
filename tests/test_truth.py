"""Code must reproduce the hand-written answer key for every sheet."""
import pytest
import yaml

from fineprint import compute, sheet
from fineprint.reference import SHEETS

TRUTH = yaml.safe_load((SHEETS / "truth.yaml").read_text())


@pytest.mark.parametrize("sid", sorted(TRUTH))
def test_sheet_verdict(sid):
    v = compute.judge(sheet.reference_rows(sheet.load(sid)))
    t = TRUTH[sid]
    assert v.verdict == t["verdict"], [vars(r) for r in v.rows]
    by_cas = {r.cas: r.status for r in v.rows}
    for cas, status in (t.get("rows") or {}).items():
        assert by_cas[cas] == status


def test_every_sheet_has_truth():
    assert sorted(TRUTH) == sheet.ids()


def test_reference_reader_finds_every_cas_token():
    for sid in sheet.ids():
        text = sheet.load(sid)
        rows = sheet.reference_rows(text)
        assert [r.cas for r in rows if r.cas[0].isdigit()] == sheet.cas_tokens(text)


def test_page_break_row_is_found():
    rows = sheet.reference_rows(sheet.load("FP-09"))
    assert [r.cas for r in rows][-1] == "7439-92-1" and len(rows) == 4

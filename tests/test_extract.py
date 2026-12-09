"""The extraction gate catches every simulated reading mistake, and the repair recovers."""
import pytest
import yaml

from fineprint import compute, extract, sheet, xgate
from fineprint.llm import MockLLM
from fineprint.reference import SHEETS
from fineprint.sheet import Row

TRUTH = yaml.safe_load((SHEETS / "truth.yaml").read_text())
M = MockLLM()

# sheet, mistake, the gate check that must fire, and the verdict you'd get with no gate
CASES = [
    ("FP-02", "drop_operator", "concentration_changed", "above"),
    ("FP-03", "drop_operator", "concentration_changed", "above"),
    ("FP-05", "convert_unit", "concentration_changed", "above"),
    ("FP-06", "normalize_decimal", "concentration_changed", "above"),
    ("FP-07", "fix_cas", "quote_not_in_sheet", "above"),
    ("FP-08", "guess_identity", "quote_not_in_sheet", "below"),
    ("FP-09", "skip_row", "row_missing", "below"),
    ("FP-10", "trust_name", "quote_not_in_sheet", "below"),
]


@pytest.mark.parametrize("sid", sheet.ids())
def test_clean_extraction_passes_first_time(sid):
    e = extract.run(sheet.load(sid), M)
    assert e.source == "model" and not e.unresolved


@pytest.mark.parametrize("sid,kind,fires,ungated", CASES)
def test_gate_catches_and_repair_restores_the_truth(sid, kind, fires, ungated):
    e = extract.run(sheet.load(sid), M, kind)
    assert fires in {v.kind for v in e.attempts[0].violations}
    assert compute.judge(e.attempts[0].rows).verdict == ungated  # what would ship with no gate
    assert e.source == "repair"
    assert compute.judge(e.rows, e.unresolved).verdict == TRUTH[sid]["verdict"]


def test_wrong_without_the_gate_on_most_traps():
    wrong = [c for c in CASES if c[3] != TRUTH[c[0]]["verdict"]]
    assert len(wrong) == 6  # FP-05 and FP-06: the converted value happens to give the right verdict


@pytest.mark.parametrize("sid,kind", [("FP-07", "fix_cas"), ("FP-09", "skip_row"), ("FP-02", "drop_operator")])
def test_stubborn_model_ends_in_cant_tell_never_a_fix(sid, kind):
    e = extract.run(sheet.load(sid), M, kind, stubborn=True)
    assert e.source == "partial" and e.unresolved
    assert compute.judge(e.rows, e.unresolved).verdict == "cant_tell"
    # rows kept are only rows that passed; code never substitutes its own reading
    assert all(r in e.attempts[1].rows for r in e.rows)


def test_copying_a_supplier_mistake_passes_the_gate():
    text = sheet.load("FP-07")
    rows = sheet.reference_rows(text)
    assert xgate.check(rows, text).passed  # 117-81-8 is copied as printed; compute flags it
    assert compute.judge(rows).verdict == "cant_tell"


def test_invented_row_is_refused():
    text = sheet.load("FP-01")
    rows = sheet.reference_rows(text) + [Row("Lead", "7439-92-1", "0.2 %", "| Lead | 7439-92-1 | 0.2 % |")]
    assert "quote_not_in_sheet" in {v.kind for v in xgate.check(rows, text).violations}


def test_garbage_output_means_every_row_missing():
    text = sheet.load("FP-04")
    assert extract.parse_rows("Sorry, I can't read that.") == []
    r = xgate.check([], text)
    assert len(r.missing) == 3

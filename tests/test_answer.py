"""The answer gate: verdict, numbers, operators, ranges, undecided rows, supplier."""
import pytest
import yaml

from fineprint import agate, pipeline, sheet
from fineprint.reference import SHEETS

TRUTH = yaml.safe_load((SHEETS / "truth.yaml").read_text())


@pytest.mark.parametrize("sid", sheet.ids())
def test_end_to_end_matches_the_answer_key(sid):
    r = pipeline.run(sheet.load(sid))
    assert r.source == "model" and r.packet["verdict"] == TRUTH[sid]["verdict"]
    assert agate.stated_verdict(r.answer) == TRUTH[sid]["verdict"]


@pytest.mark.parametrize("sid,kind,fires", [
    ("FP-03", "confident", "verdict_contradicted"),
    ("FP-08", "confident", "supplier_missing"),
    ("FP-02", "flatten", "operator_dropped"),
    ("FP-04", "flatten", "range_collapsed"),
    ("FP-10", "omit", "undecided_row_omitted"),
])
def test_answer_mistakes_are_caught_and_repaired(sid, kind, fires):
    r = pipeline.run(sheet.load(sid), answer_sim=kind)
    assert fires in {v.kind for v in r.attempts[0].violations}
    assert r.source == "repair" and agate.check(r.answer, r.packet).passed


def _packet(sid):
    return pipeline.run(sheet.load(sid)).packet


def test_rounded_or_converted_numbers_are_refused():
    p = _packet("FP-04")
    a = "Can't tell. Formaldehyde (50-00-0) is about 0.1 %, so ask the supplier."
    assert "unsupported_number" not in {v.kind for v in agate.check(a, p).violations}  # 0.1 is the threshold
    a = "Can't tell. Formaldehyde (50-00-0) is about 0.12 %, so ask the supplier."
    assert "unsupported_number" in {v.kind for v in agate.check(a, p).violations}


def test_ppm_and_its_percent_are_both_allowed():
    p = _packet("FP-05")
    assert agate.check("Yes. Lead (7439-92-1) is printed as 1500 ppm, which is 0.15%, above 0.05%.", p).passed


def test_a_corrected_cas_in_the_answer_is_refused():
    p = _packet("FP-07")
    a = "Can't tell. DEHP (117-81-6) at 0.5% needs checking with the supplier."
    assert "unsupported_cas" in {v.kind for v in agate.check(a, p).violations}


def test_operator_in_words_is_accepted():
    p = _packet("FP-02")
    assert agate.check("No. Bisphenol A (80-05-7) is printed as less than 0.1%, below its 0.1% threshold.", p).passed


def test_verdict_must_lead():
    p = _packet("FP-05")
    kinds = {v.kind for v in agate.check("Lead (7439-92-1) is printed as 1500 ppm, above 0.05%.", p).violations}
    assert kinds == {"verdict_missing"}


def test_raw_prompt_has_the_list_and_the_sheet():
    p = pipeline.raw_prompt(sheet.load("FP-01"))
    assert "<list>" in p and "<sheet>" in p and "Formaldehyde, CAS 50-00-0" in p

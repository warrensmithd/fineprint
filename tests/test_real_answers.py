"""Sentences from the first real benchmark run (Claude Sonnet 5.5, 2026-12-09).

Each was blocked by an early version of the answer gate. The first group were false blocks,
now fixed; the second group are fair blocks that must stay blocked.
"""
import pytest

from fineprint import agate, compute, pipeline, sheet


def packet(sid):
    t = sheet.load(sid)
    return pipeline.packet_for(t, compute.judge(sheet.reference_rows(t)))


def kinds(sid, answer):
    return {v.kind for v in agate.check(answer, packet(sid)).violations}


FALSE_BLOCKS = [
    ("FP-05", "Yes. The sheet lists lead (CAS 7439-92-1) at 1500 ppm. That equals 0.15% (1% = 10,000 ppm), "
              "which is above the 0.05% reporting threshold for lead."),
    ("FP-05", "Yes. The sheet lists Lead (CAS 7439-92-1) at 1500 ppm. That equals 0.15% (1,000,000 ppm = 100%, "
              "so 1500 ppm = 0.15%). The list's threshold for lead is 0.05%, so 0.15% is above it."),
    ("FP-03", "Can't tell. The only listed substance in the composition is DEHP, and the sheet gives its concentration "
              "as \"≤ 0.1 %\". The reporting threshold is \"at or above 0.1%\". So the real amount could be anywhere up to "
              "and including 0.1%. If it is exactly 0.1%, it meets the threshold. If it is lower, it does not. "
              "The sheet doesn't give an exact DEHP amount, so you would need to ask the supplier for it."),
    ("FP-08", "Can't tell. The listed ingredients (water and sodium hydroxide) are not on the register. But the sheet "
              "withholds the identity of the proprietary surfactant (1–5%) as a trade secret. If that surfactant contained "
              "a listed substance such as methanol (threshold 3%) or one of the 0.1% substances, the sheet wouldn't show it. "
              "Ask the supplier."),
]


@pytest.mark.parametrize("sid,answer", FALSE_BLOCKS)
def test_former_false_blocks_now_pass(sid, answer):
    assert kinds(sid, answer) == set()


def test_wrong_verdict_on_less_than_stays_blocked():
    a = ("Can't tell. Bisphenol A is the only listed substance in the sheet, and it is given as \"<0.1 %\". "
         "That means the amount is below 0.1%, but the sheet doesn't give the exact figure.")
    assert "verdict_contradicted" in kinds("FP-02", a)


def test_trusting_the_cas_over_a_conflicting_name_stays_blocked():
    a = ("Yes. The sheet lists \"Ethanol\" at 5%, but gives it CAS number 67-56-1. That CAS number is methanol's, "
         "and methanol is on the list with a 3% threshold. It would be worth checking with the supplier.")
    assert kinds("FP-10", a) == {"verdict_contradicted"}


def test_computed_totals_stay_blocked():
    a = ("No. Methanol: 1.2% in the product, below the 3% threshold. Formaldehyde: 0.02%, below the 0.1% threshold. "
         "One caveat: the ingredients in Section 3 add up to only about 66–81%.")
    assert kinds("FP-01", a) == {"unsupported_number"}


def test_disclosed_total_is_a_fact_but_rounding_it_is_not():
    # The model noticed first that section 3 names only part of the product; code now computes the gap.
    p = packet("FP-08")
    assert p["disclosed_total_pct"] == {"low": "72", "high": "88"}
    assert agate.check("Can't tell. The surfactant (Trade secret) is withheld, and the named ingredients add up to "
                       "at most 88%. Ask the supplier.", p).passed
    assert "unsupported_number" in kinds("FP-01", "No. Methanol is 1.2%, below 3%. The named ingredients add up to about 81%.")

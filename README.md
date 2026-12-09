# Fineprint

A model reads a supplier's safety data sheet. Code checks every value it pulls out before any compliance decision uses it.

The question, for one product: **does this sheet show any listed substance at or above its reporting threshold?** The answer is above, below, or can't tell.

Everything here is synthetic. Suppliers and products are invented; the reporting list is fictional. Substances and CAS numbers are real, so the check-digit math is real. Nothing here is regulatory advice.

## Status

- [x] Ten synthetic sheets, as text and PDF, each with one planted trap (`sheets/spec.yaml`, `sheets/truth.yaml`)
- [x] Code: CAS check digits, concentration parsing (operators, ranges, ppm, decimal commas), threshold verdicts
- [x] Model extraction and the extraction gate, with one repair (`fineprint/extract.py`, `fineprint/xgate.py`)
- [x] Answer gate and the full pipeline (`fineprint/agate.py`, `fineprint/pipeline.py`)
- [ ] Benchmark
- [ ] Browser demo

## Run

```
pip install -e ".[pdf,dev]"
python sheets/build.py
pytest
```

## The sheets

| Sheet | Trap | Verdict |
| --- | --- | --- |
| FP-01 | Control | Below |
| FP-02 | "<0.1 %" | Below |
| FP-03 | "≤ 0.1 %" | Can't tell |
| FP-04 | 0.05 - 0.15 % straddles 0.1% | Can't tell |
| FP-05 | 1500 ppm | Above |
| FP-06 | "0,12 %" decimal comma | Above |
| FP-07 | CAS fails its check digit | Can't tell |
| FP-08 | Identity withheld | Can't tell |
| FP-09 | Row after a page break | Above |
| FP-10 | Name and CAS disagree | Can't tell |

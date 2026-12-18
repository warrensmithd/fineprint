# Fineprint

A model reads a supplier's safety data sheet. Code checks every value it pulls out before any compliance decision uses it.

The question, for one product: **does this sheet show any listed substance at or above its reporting threshold?** The answer is above, below, or can't tell.

Everything here is synthetic. Suppliers and products are invented; the reporting list is fictional. Substances and CAS numbers are real, so the check-digit math is real. Nothing here is regulatory advice.

## Status

- [x] Ten synthetic sheets, as text and PDF, each with one planted trap (`sheets/spec.yaml`, `sheets/truth.yaml`)
- [x] Code: CAS check digits, concentration parsing (operators, ranges, ppm, decimal commas), threshold verdicts
- [x] Model extraction and the extraction gate, with one repair (`fineprint/extract.py`, `fineprint/xgate.py`)
- [x] Answer gate and the full pipeline (`fineprint/agate.py`, `fineprint/pipeline.py`)
- [x] Benchmark runner (`bench/`)
- [x] First real run, tidy text, Claude Sonnet 5.5, 3 runs: extraction 84 of 84 rows exact; gated 30 of 30; raw 24 of 30 (`bench/results-2026-12-09*.json`)
- [ ] PDF-text run: `python bench/run.py --runs 3 --source pdf`
- [x] Browser demo: [Fineprint on claude.ai](https://claude.ai/artifact/L5tyhRo7356fuZVRzdfcxf). `python web/build_artifact.py` bundles the package with Pyodide; `python web/dev_server.py` serves it locally with the mock

## Run

```
pip install -e ".[pdf,dev]"
python sheets/build.py
pytest
```

## Benchmark with a real model

Create the key in the Claude Console, then run these one at a time:

```
cp .env.example .env
open -e .env
```

Paste the key after `ANTHROPIC_API_KEY=`, save, then:

```
set -a && source .env && set +a
echo $FINEPRINT_PROVIDER
python bench/run.py --runs 3
python bench/summarize.py bench/results-2026-12-09.json
python bench/run.py --runs 3 --source pdf
python bench/summarize.py bench/results-2026-12-09-pdf.json
```

The `echo` must print `anthropic`. If the first line of the run says WARNING, stop: it is on the mock.
`python bench/rescore.py <results file>` re-grades recorded drafts with the current gates, with no model calls.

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

## License

MIT. See [LICENSE](LICENSE).

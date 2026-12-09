"""api.py is what the browser demo runs; check it without a browser."""
import asyncio

import pytest

from fineprint import api, sheet
from fineprint.llm import MockLLM
from fineprint.pipeline import _AnswerMock

M = MockLLM()


def test_config_lists_every_sheet_and_mistake():
    c = api.config("mock")
    assert [s["id"] for s in c["sheets"]] == sheet.ids()
    assert "fix_cas" in c["extract_simulations"] and "confident" in c["answer_simulations"]


def test_edited_section3_is_used():
    s3 = api.get_sheet({"id": "FP-02"})["section3"]
    assert api.run({"id": "FP-02"}, M)["verdict"]["verdict"] == "below"
    assert api.run({"id": "FP-02", "section3": s3.replace("<0.1", "0.1")}, M)["verdict"]["verdict"] == "above"


def test_async_run_matches_sync():
    mock = _AnswerMock(M)

    async def complete(system, user):
        return mock.complete(system, user)

    a = api.run({"id": "FP-07", "extract_sim": "fix_cas"}, M)
    b = asyncio.run(api.run_async({"id": "FP-07", "extract_sim": "fix_cas"}, complete, "mock"))
    assert a["answer"] == b["answer"] and a["ungated_verdict"] == b["ungated_verdict"] == "above"


@pytest.mark.parametrize("body", [{"id": "FP-99"}, {"id": "FP-01", "extract_sim": "nope"}, {"id": "FP-01", "source": "html"}])
def test_bad_requests(body):
    with pytest.raises(api.ApiError):
        api.run(body, M)


def test_artifact_build_bundles_the_package():
    import importlib.util
    spec = importlib.util.spec_from_file_location("b", sheet.SHEETS.parent / "web" / "build_artifact.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    html = b.build().read_text()
    assert "fineprint/api.py" in html and "sheets/pdftext/FP-09.txt" in html and "claude:search" in html

"""Build the claude.ai artifact: the demo page plus the fineprint package, run in the browser.

    python web/build_artifact.py        # writes web/dist/index.html

The page loads Pyodide (Python compiled to WebAssembly), writes the package and the
synthetic sheets into its virtual disk, and calls fineprint/api.py: the same code the tests
and the benchmark run. The model is Claude on the viewer's own account, through the
artifact's `sample` capability, so the page needs no server and no API key.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/pyodide.js"
SEARCH = ("Fineprint checks a supplier's safety data sheet: Claude copies the composition table, code checks every "
          "value and decides whether a listed substance is at or above its threshold, and a gate checks the explanation. "
          "Pick one of ten fictional sheets, force a model mistake, or edit the table and run it again.")

PY_GLUE = '''
import json, sys
sys.path.insert(0, "/home/pyodide/fp")
from fineprint import api
from fineprint.llm import MockLLM
from fineprint.pipeline import _AnswerMock
_mock = _AnswerMock(MockLLM())

def handle(name, body_json):
    body = json.loads(body_json)
    try:
        if name == "config":
            out = api.config("claude")
        elif name == "sheet":
            out = api.get_sheet(body)
        else:
            raise api.ApiError(f"unknown call {name}")
        return json.dumps({"ok": True, "data": out})
    except api.ApiError as e:
        return json.dumps({"ok": False, "error": str(e)})

async def handle_run(body_json, complete):
    body = json.loads(body_json)
    used = {"mock": False}
    async def acomplete(system, user):
        text = await complete(system, user)
        if text is None:  # no Claude on this view: the offline mock answers instead
            used["mock"] = True
            return _mock.complete(system, user)
        return str(text)
    try:
        out = await api.run_async(body, acomplete, "claude")
    except api.ApiError as e:
        return json.dumps({"ok": False, "error": str(e)})
    if used["mock"]:
        out["provider"] = "mock"
    return json.dumps({"ok": True, "data": out})
'''

SHIM = '''<script src="%(pyodide)s"></script>
<script>
{
const SRC = JSON.parse(document.getElementById("fp-src").textContent);
const GLUE = %(glue)s;
document.getElementById("prov").textContent = "Loading Python";
let samplePromise = null;
const getSample = () => samplePromise ??= (window.claude && claude.use ? claude.use("sample").catch(() => null) : Promise.resolve(null));
const ready = (async () => {
  const py = await loadPyodide();
  await py.loadPackage(["pyyaml"]);
  for (const [path, text] of Object.entries(SRC)) {
    const full = "/home/pyodide/fp/" + path;
    py.FS.mkdirTree(full.slice(0, full.lastIndexOf("/")));
    py.FS.writeFile(full, text);
  }
  py.runPython(GLUE);
  return py;
})();
async function complete(system, user) {
  const sample = await getSample();
  if (!sample) return null;
  try {
    const r = await sample(system + "\\n\\n" + user, {modelTier: "default", cache: false});
    return r.text;
  } catch (e) {
    if (e && e.code === "not_granted") return null;
    throw new Error(e && e.code === "rate_limited" ? "Claude is rate limited right now. Try again in a minute." : (e && e.message) || "Claude did not answer.");
  }
}
const unwrap = s => { const j = JSON.parse(s); if (!j.ok) throw new Error(j.error); return j.data; };
window.FP = {
  ready,
  async call(name, body) {
    const py = await ready;
    if (name === "run") return unwrap(await py.globals.get("handle_run")(JSON.stringify(body), complete));
    const out = unwrap(py.globals.get("handle")(name, JSON.stringify(body || {})));
    if (name === "config") {
      out.provider = window.claude && claude.use ? "claude" : "mock";
      out.provider_label = "Claude, on your account";
    }
    return out;
  }
};
}
</script>
'''


def build() -> Path:
    page = (ROOT / "web" / "index.html").read_text()
    src = {f"fineprint/{p.name}": p.read_text() for p in sorted((ROOT / "fineprint").glob("*.py"))}
    for folder in ("text", "pdftext"):
        src.update({f"sheets/{folder}/{p.name}": p.read_text() for p in sorted((ROOT / "sheets" / folder).glob("*"))})
    src.update({f"sheets/{p.name}": p.read_text() for p in sorted((ROOT / "sheets").glob("*.yaml"))})
    blob = json.dumps(src).replace("<", "\\u003c")
    shim = SHIM % {"pyodide": PYODIDE, "glue": json.dumps(PY_GLUE).replace("<", "\\u003c")}
    page = page.replace("</title>", f'</title>\n<meta name="claude:search" content="{SEARCH}">', 1)
    page = page.replace("Nothing here is regulatory advice.",
                        "Nothing here is regulatory advice. The code is the repo's own Python, running in your browser, and the "
                        "model is Claude on your account. The first visit loads about 10 MB.")
    marker = "<script>\n{\nconst $ ="
    assert marker in page, "demo page changed: update the build marker"
    import sys
    sys.path.insert(0, str(ROOT))
    from fineprint import api
    boot = json.dumps({"config": api.config("claude"), "sheet": api.get_sheet({"id": "FP-02"})}).replace("<", "\\u003c")
    page = page.replace(marker, f'<script type="application/json" id="fp-src">{blob}</script>\n'
                                f'<script type="application/json" id="fp-boot">{boot}</script>\n{shim}{marker}', 1)
    out = ROOT / "web" / "dist" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    return out


if __name__ == "__main__":
    print(build())

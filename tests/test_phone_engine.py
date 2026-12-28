"""The phone page answers without a connection by running the server's own engine: same questions, same replies."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from search_geo.query_engine import DEFAULT_DB_PATH
from web import phone_engine
from web.api import create_app
from web.chat_service import SyriaChatService

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PWA_DIR = PROJECT_ROOT / "web" / "pwa"
QUESTIONS = [
    ("شو في بتدمر؟", "damascene", None),
    ("وين بنام؟", "aleppine", "aleppo"),
    ("بدي روح على القنيطرة بكرا مع العيلة", "damascene", None),
    ("What should I see in Aleppo in one day?", "en", None),
    ("أبي عم يوجعو صدرو ومو قادر يتنفس", "damascene", None),
    ("برج إيفل بباريس", "msa", None),
    ("قصر العظم", "damascene", None),
    ("Shahba", "en", "as_suwayda"),
    ("عندي حساسية من الفستق، شو باكل؟", "damascene", None),
]


@pytest.fixture(scope="module")
def server_replies() -> list[dict]:
    service = SyriaChatService(enable_llm=False, llama_server_url="", model_writes_answers=False)
    return [service.reply(q, dialect=d, context_governorate=g) for q, d, g in QUESTIONS]


def test_packed_engine_answers_on_its_own(tmp_path: Path, server_replies: list[dict]) -> None:
    """Without this repository on the path, so a module missing from the package fails here and not on a phone."""
    with zipfile.ZipFile(io.BytesIO(phone_engine.build_engine_zip())) as archive:
        archive.extractall(tmp_path)
    script = """
import json, sys
sys.path.insert(0, sys.argv[1])
from web.chat_service import SyriaChatService
service = SyriaChatService(db_path=sys.argv[2], enable_llm=False, llama_server_url="", model_writes_answers=False)
questions = json.load(sys.stdin)
json.dump([service.reply(q, dialect=d, context_governorate=g) for q, d, g in questions], sys.stdout)
"""
    proc = subprocess.run(
        [sys.executable, "-I", "-c", script, str(tmp_path), str(DEFAULT_DB_PATH)],
        input=json.dumps(QUESTIONS), capture_output=True, text=True, cwd=tmp_path,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == json.loads(json.dumps(server_replies))


@pytest.mark.skipif(
    shutil.which("node") is None or phone_engine.runtime_manifest() is None,
    reason="needs Node.js and the files of scripts/fetch_phone_python.py",
)
def test_phone_and_server_give_the_same_replies(tmp_path: Path, server_replies: list[dict]) -> None:
    runtime = phone_engine.RUNTIME_DIR / phone_engine.runtime_manifest()["version"]
    engine_zip = tmp_path / "engine.zip"
    engine_zip.write_bytes(phone_engine.build_engine_zip())
    script = f"""
import {{ readFileSync, readdirSync }} from "node:fs";
const bytes = (path) => new Uint8Array(readFileSync(path));
const runtime = {json.dumps(str(runtime))} + "/";
const {{ loadPyodide }} = await import("file://" + runtime + "pyodide.mjs");
const {{ startEngine }} = await import({json.dumps((PWA_DIR / "phone_engine_core.js").as_uri())});
const answer = await startEngine({{
  loadPyodide,
  indexURL: runtime,
  wheels: readdirSync(runtime).filter((name) => name.endsWith(".whl")).map((name) => bytes(runtime + name)),
  engineZip: bytes({json.dumps(str(engine_zip))}),
  pack: bytes({json.dumps(str(DEFAULT_DB_PATH))})
}});
const questions = JSON.parse(readFileSync(0, "utf-8"));
process.stdout.write(JSON.stringify(questions.map(([q, d, g]) => answer(q, d, g))));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        input=json.dumps(QUESTIONS), capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert json.loads(proc.stdout) == json.loads(json.dumps(server_replies))


def test_server_offers_the_engine_only_with_its_runtime(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    client = TestClient(create_app())
    assert client.get("/api/pack/phone-engine.zip").content == phone_engine.build_engine_zip()
    monkeypatch.setattr(phone_engine, "RUNTIME_DIR", tmp_path)
    assert client.get("/api/pack/phone-engine").json() == {"runtime": None}


def test_app_shell_holds_every_script_of_the_page() -> None:
    """A script missing from the stored shell leaves a dead page when there is no connection."""
    worker = (PWA_DIR / "sw.js").read_text(encoding="utf-8")
    assert [p.name for p in PWA_DIR.glob("*.js") if p.name != "sw.js" and f'"/static/{p.name}"' not in worker] == []
    assert "ignoreVary: true" in worker

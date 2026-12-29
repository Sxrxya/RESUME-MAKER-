"""Tests for PDF engine selection and the WeasyPrint engine.

Tests that render need WeasyPrint and Pango and are skipped without them; run
them in the Docker image. The rest use stub workers and run anywhere.
"""
import base64
import glob
import io
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import fitz
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from backend import api_server, pdf_generator, weasyprint_engine as engine
from benchmarks import pdf_cases

try:
    import weasyprint  # noqa: F401
    HAS_WEASYPRINT = True
except (ImportError, OSError):
    HAS_WEASYPRINT = False

needs_weasyprint = pytest.mark.skipif(not HAS_WEASYPRINT, reason="WeasyPrint/Pango not installed")
client = TestClient(api_server.app)


@pytest.fixture(autouse=True)
def fresh_pool(monkeypatch):
    engine.shutdown()
    monkeypatch.setenv("PDF_ENGINE", "weasyprint")
    yield
    engine.shutdown()


def render(html, tmp_path, name="out.pdf"):
    return fitz.open(pdf_generator.generate_pdf_sync(html, str(tmp_path / name)))


def compact(text):
    return re.sub(r"\s+", "", text)


# --- Stub workers: no WeasyPrint needed -------------------------------------

STUB = '''
import json, struct, sys, time, os
F = struct.Struct(">II")
def send(h, b=b""):
    e = json.dumps(h).encode(); sys.stdout.buffer.write(F.pack(len(e), len(b)) + e + b); sys.stdout.buffer.flush()
send({"ok": True})
while True:
    head = sys.stdin.buffer.read(8)
    if len(head) < 8: break
    h, b = F.unpack(head); sys.stdin.buffer.read(h); body = sys.stdin.buffer.read(b).decode()
    if body == "hang": time.sleep(60)
    if body == "crash": os._exit(3)
    if body == "garbage": sys.stdout.buffer.write(b"not a frame, definitely"); sys.stdout.buffer.flush(); break
    if body == "slow": time.sleep(0.4)
    if body == "fail": send({"ok": False, "code": "render_failed", "type": "ValueError"}); continue
    if body == "env": send({"ok": True, "pages": 1, "overflow_px": 0}, json.dumps(dict(os.environ)).encode()); continue
    send({"ok": True, "pages": 1, "overflow_px": 0}, str(os.getpid()).encode())
'''


@pytest.fixture
def stub(tmp_path, monkeypatch):
    path = tmp_path / "stub_worker.py"
    path.write_text(STUB)
    monkeypatch.setattr(engine, "WORKER_PATH", str(path))
    out = tmp_path / "stub.pdf"

    def run(body):
        target = tmp_path / f"{body}-{threading.get_ident()}.pdf"
        engine.generate_pdf(body, str(target))
        return target.read_bytes()

    run.out = out
    run.dir = tmp_path
    return run


def test_chromium_is_the_default_engine(monkeypatch, tmp_path):
    monkeypatch.delenv("PDF_ENGINE")
    calls = []
    monkeypatch.setattr(pdf_generator, "_generate_with_chromium", lambda h, p: calls.append(h) or p)
    pdf_generator.generate_pdf_sync("<p>", str(tmp_path / "a.pdf"))
    assert calls == ["<p>"]


def test_unknown_engine_is_rejected_at_startup(monkeypatch):
    monkeypatch.setenv("PDF_ENGINE", "webkit")
    with pytest.raises(ValueError, match="PDF_ENGINE"):
        with TestClient(api_server.app):
            pass


def test_worker_is_reused(stub):
    assert stub("a") == stub("b")


def test_worker_is_replaced_after_max_jobs(stub, monkeypatch):
    monkeypatch.setenv("PDF_WORKER_MAX_JOBS", "1")
    assert stub("a") != stub("b")


def test_timeout_kills_the_worker_and_recovers(stub, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(stub.dir))
    stub("warm")
    monkeypatch.setenv("PDF_RENDER_TIMEOUT_SECONDS", "1")
    started = time.time()
    with pytest.raises(TimeoutError, match="timed out"):
        stub("hang")
    assert time.time() - started < 10
    assert not list(stub.dir.glob("hang*"))
    assert not glob.glob(os.path.join(tempfile.gettempdir(), "voltare_pdf_worker_*"))
    monkeypatch.delenv("PDF_RENDER_TIMEOUT_SECONDS")
    assert stub("ok")


@pytest.mark.parametrize("body", ["crash", "garbage"])
def test_broken_worker_gives_a_controlled_error_and_recovers(stub, body, monkeypatch):
    monkeypatch.setenv("PDF_RENDER_TIMEOUT_SECONDS", "5")
    with pytest.raises((engine.PDFEngineError, TimeoutError)) as error:
        stub(body)
    assert str(stub.dir) not in str(error.value)
    assert stub("ok")


def test_reported_failure_keeps_the_worker(stub):
    first = stub("a")
    with pytest.raises(engine.PDFEngineError):
        stub("fail")
    assert stub("b") == first


def test_missing_python_worker_is_unavailable_not_a_crash(monkeypatch, tmp_path):
    monkeypatch.setattr(engine, "WORKER_PATH", str(tmp_path / "missing.py"))
    with pytest.raises(engine.PDFEngineError):
        engine.generate_pdf("x", str(tmp_path / "x.pdf"))


def test_concurrency_is_limited_and_excess_requests_get_busy(stub, monkeypatch):
    monkeypatch.setenv("PDF_MAX_CONCURRENCY", "2")
    with ThreadPoolExecutor(6) as pool:
        assert len(set(pool.map(stub, ["slow"] * 6))) <= 2
    monkeypatch.setenv("PDF_QUEUE_TIMEOUT_SECONDS", "0.05")
    with ThreadPoolExecutor(6) as pool:
        futures = [pool.submit(stub, "slow") for _ in range(6)]
    assert any(isinstance(f.exception(), engine.PDFEngineBusy) for f in futures)


def test_worker_does_not_inherit_secrets(stub, monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "do-not-leak")
    assert b"do-not-leak" not in stub("env")


def test_html_size_limit(stub, monkeypatch):
    monkeypatch.setenv("PDF_MAX_HTML_BYTES", "10")
    with pytest.raises(engine.PDFInputTooLarge):
        stub("x" * 11)


@pytest.mark.parametrize("error,status", [
    (engine.PDFEngineBusy("busy"), 503),
    (engine.PDFEngineUnavailable("unavailable"), 503),
    (engine.PDFInputTooLarge("large"), 413),
    (engine.PDFEngineError("failed"), 500),
    (TimeoutError("timed out"), 500),
])
def test_api_error_statuses(monkeypatch, error, status):
    def fail(html, path):
        raise error

    monkeypatch.setattr(api_server, "generate_pdf_sync", fail)
    response = client.post("/api/generate-flexible-pdf", json={"data": pdf_cases.flexible_data()})
    assert response.status_code == status
    assert response.json() == {"detail": str(error)}


def test_oversized_request_is_rejected():
    response = client.post("/api/generate-pdf", json={"data": {"x": "a" * (2 * 1024 * 1024 + 1)}})
    assert response.status_code == 413


def test_invalid_payloads_keep_existing_errors():
    assert client.post("/api/generate-pdf", json={}).status_code == 422
    for route in ("/api/generate-pdf", "/api/generate-flexible-pdf"):
        response = client.post(route, json={"data": {}})
        assert response.status_code == 400
        assert response.json()["detail"]["message"] == "Validation failed"


def test_admin_routes_still_require_authentication():
    assert client.post("/api/admin/logout").status_code == 401
    assert client.get("/api/admin/download-masked/abc").status_code == 401


def test_only_stale_exports_are_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    stale, fresh, other = [tmp_path / n for n in (
        f"voltare_flex_{'a' * 32}.pdf", f"voltare_{'b' * 32}.pdf", "voltare_notes.pdf")]
    for path in (stale, fresh, other):
        path.write_text("x")
    old = time.time() - pdf_generator.EXPORT_TTL_SECONDS - 60
    os.utime(stale, (old, old))
    os.utime(other, (old, old))
    pdf_generator._remove_stale_exports()
    assert not stale.exists() and fresh.exists() and other.exists()


# --- Real rendering ----------------------------------------------------------

@needs_weasyprint
@pytest.mark.parametrize("name,html", pdf_cases.resume_cases().items(), ids=lambda v: v if len(v) < 40 else "")
def test_templates_render_on_one_a4_page(name, html, tmp_path):
    document = render(html, tmp_path)
    assert len(document) == 1
    assert document[0].rect.width == pytest.approx(595.28, abs=0.5)
    assert document[0].rect.height == pytest.approx(841.89, abs=0.5)
    assert document[0].get_images(), "watermark missing"
    if "overflow" in name:
        return
    body = re.sub(r"<(script|style|title)\b.*?</\1>", "", html, flags=re.DOTALL)
    words = re.sub(r"<[^>]+>", " ", body).replace("&amp;", "&").split()
    text = compact(document[0].get_text()).lower()
    if "latin" not in name:
        assert [w for w in words if compact(w).lower() not in text] == []


@needs_weasyprint
def test_bundled_fonts_are_embedded(tmp_path):
    fonts = lambda html: " ".join(f[3] for f in render(html, tmp_path)[0].get_fonts())
    cases = pdf_cases.resume_cases()
    assert re.search("Cormorant-?SC", fonts(cases["strict_typical"]))
    assert re.search("EB-?Garamond", fonts(cases["strict_typical"]))
    assert re.search("Cormorant-?Garamond", fonts(cases["technical_simple"]))


@needs_weasyprint
def test_contact_links_are_clickable(tmp_path):
    links = {l.get("uri") for l in render(pdf_cases.resume_cases()["technical_simple"], tmp_path)[0].get_links()}
    assert {"mailto:taylor@example.com", "https://linkedin.com/in/taylor-example"} <= links


@needs_weasyprint
def test_auto_fit_fills_the_page_like_the_browser_script(tmp_path):
    from backend import weasyprint_worker as worker

    renderer = worker.Renderer()
    html = renderer.weasyprint.HTML(
        string=pdf_cases.resume_cases()["technical_all_sections"], url_fetcher=renderer.fetcher)
    before = renderer._layout(html)
    after = renderer._auto_fit(html, html.etree_element.find(".//div[@class]"), before)
    used = worker._used_height(after)[0]
    assert worker._used_height(before)[0] < used <= worker.SAFE_CEILING
    assert used > worker.SAFE_CEILING - 30


@needs_weasyprint
def test_only_known_css_is_ignored(caplog):
    """A new unsupported property in a template must be reviewed, not dropped silently."""
    from backend import weasyprint_worker as worker

    renderer = worker.Renderer()
    with caplog.at_level(logging.WARNING, logger="weasyprint"):
        for html in pdf_cases.resume_cases().values():
            renderer.weasyprint.HTML(string=html, url_fetcher=renderer.fetcher).render(
                font_config=renderer.font_config, stylesheets=renderer.stylesheets)
    ignored = {m[1] for r in caplog.records if (m := re.match(r"Ignored `([\w-]+)", r.getMessage()))}
    # None of these affects print output.
    assert ignored <= {"box-shadow", "print-color-adjust", "-webkit-print-color-adjust",
                       "user-select", "pointer-events", "word-break"}


@needs_weasyprint
@pytest.mark.parametrize("entries,pages", [(12, 3), (19, 4)])
def test_long_documents_paginate_without_losing_text(entries, pages, tmp_path):
    document = render(pdf_cases.paged_document(entries), tmp_path)
    assert len(document) == pages
    text = "".join(page.get_text() for page in document)
    for entry in range(entries):
        for bullet in range(4):
            assert text.count(f"marker-{entry + 1}-{bullet + 1} ") == 1
    assert all(page.get_text().strip() for page in document)


@needs_weasyprint
def test_output_is_consistent(tmp_path):
    html = pdf_cases.resume_cases()["strict_dense"]
    first, second = [render(html, tmp_path, n)[0].get_pixmap().samples for n in ("a.pdf", "b.pdf")]
    assert first == second


@needs_weasyprint
@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "http://169.254.169.254/latest/meta-data/", "http://127.0.0.1:8000/api/config",
    "https://example.com/a.png", "missing.png", "data:text/html,hi", "data:image/png;base64,AAAA",
    "https://fonts.googleapis.com.evil.example/css2?x",
])
@pytest.mark.parametrize("markup", [
    '<img src="{}">', '<div style="background-image:url({})">x</div>', '<link rel=stylesheet href="{}">',
])
def test_blocked_or_broken_resources_fail_the_export(url, markup, tmp_path):
    with pytest.raises(engine.PDFEngineError) as error:
        render(f"<html><body><p>text</p>{markup.format(url)}</body></html>", tmp_path)
    assert url not in str(error.value)
    assert not (tmp_path / "out.pdf").exists()


@needs_weasyprint
def test_svg_cannot_load_external_resources(tmp_path):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><image href="file:///etc/passwd" width="9" height="9"/></svg>'
    source = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    with pytest.raises(engine.PDFEngineError):
        render(f'<p>x</p><img src="{source}">', tmp_path)


@needs_weasyprint
def test_oversized_image_is_rejected(tmp_path):
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("1", (6000, 6000)).save(buffer, "PNG")
    source = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    with pytest.raises(engine.PDFEngineError):
        render(f'<img src="{source}">', tmp_path)


@needs_weasyprint
def test_missing_font_file_makes_the_engine_unavailable(monkeypatch):
    from backend import weasyprint_worker as worker

    monkeypatch.setattr(worker, "FONTS_DIR", "/nonexistent")
    with pytest.raises(worker.FontsMissing):
        worker.Renderer()


@needs_weasyprint
@pytest.mark.parametrize("route,data", [
    ("/api/generate-pdf", pdf_cases.strict_data(0.9)),
    ("/api/generate-flexible-pdf", pdf_cases.flexible_data(2, 1)),
])
def test_api_contract_and_cleanup(route, data, caplog):
    before = set(glob.glob(os.path.join(tempfile.gettempdir(), "*")))
    with caplog.at_level(logging.DEBUG):
        result = client.post(route, json={"data": data}).json()
    assert result["success"] is True
    assert result["filename"] == "Voltare_Resume_Taylor_Example.pdf"
    if route == "/api/generate-pdf":
        assert result["verification"]["valid"] is True
    download = client.get(result["download_url"])
    assert download.headers["content-type"] == "application/pdf"
    assert download.content.startswith(b"%PDF-")
    assert client.get(result["download_url"]).status_code == 404
    engine.shutdown()
    assert set(glob.glob(os.path.join(tempfile.gettempdir(), "*"))) <= before
    assert "taylor@example.com" not in caplog.text


@needs_weasyprint
def test_import_download_contract():
    response = client.post("/api/resume-import/download",
                           json={"category": "technical", "data": pdf_cases.flexible_data()})
    assert response.status_code == 200
    assert response.headers["x-resume-page-count"] == "1"


@needs_weasyprint
def test_concurrent_api_requests_do_not_mix_resumes():
    def export(number):
        data = pdf_cases.flexible_data()
        data["personal"]["first_name"] = f"Person{number}"
        result = client.post("/api/generate-flexible-pdf", json={"data": data}).json()
        with fitz.open(stream=client.get(result["download_url"]).content, filetype="pdf") as document:
            return f"PERSON{number}" in document[0].get_text().upper()

    with ThreadPoolExecutor(6) as pool:
        assert all(pool.map(export, range(100, 108)))


@needs_weasyprint
def test_worker_exits_when_parent_closes_stdin():
    process = subprocess.Popen([sys.executable, engine.WORKER_PATH],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    process.communicate(timeout=20)
    assert process.returncode == 0

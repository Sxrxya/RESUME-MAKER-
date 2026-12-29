"""Parent side of the WeasyPrint engine: a small pool of warm render workers.

Rendering happens in child processes because a Python thread cannot be stopped:
a process can be killed at the timeout, and its memory limit and leaks do not
affect the API. Workers are reused, since importing WeasyPrint and registering
fonts costs far more than rendering one page.
"""
import atexit
import json
import logging
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time

logger = logging.getLogger(__name__)

WORKER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weasyprint_worker.py")
FRAME = struct.Struct(">II")

# The worker handles untrusted text, so it does not inherit the API's secrets.
_ENV_ALLOWED = {
    "PATH", "HOME", "LANG", "LC_ALL", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "PROGRAMDATA",
    "USERPROFILE", "LOCALAPPDATA", "APPDATA", "XDG_CACHE_HOME", "FONTCONFIG_FILE",
    "FONTCONFIG_PATH", "LD_LIBRARY_PATH", "WEASYPRINT_DLL_DIRECTORIES",
    "PDF_WORKER_MEMORY_MB", "PDF_MAX_IMAGE_BYTES", "PDF_MAX_IMAGE_PIXELS",
}


class PDFEngineError(RuntimeError):
    """Rendering failed. The message is safe to show to API clients."""


class PDFEngineUnavailable(PDFEngineError):
    """WeasyPrint, its native libraries or the bundled fonts are not installed."""


class PDFEngineBusy(PDFEngineError):
    """No worker became free within the queue timeout."""


class PDFInputTooLarge(PDFEngineError):
    """The rendered HTML exceeds the size limit."""


def _setting(name, default):
    return type(default)(os.environ.get(name) or default)


_ERRORS = {
    "blocked_resource": (PDFEngineError, "The resume contains an image that could not be used."),
    "out_of_memory": (PDFEngineError, "The resume is too complex to export."),
    "fonts_missing": (PDFEngineUnavailable, "PDF export is unavailable: resume fonts are missing."),
    "unavailable": (PDFEngineUnavailable, "PDF export is unavailable: WeasyPrint is not installed correctly."),
}


class _Worker:
    def __init__(self, timeout):
        self.jobs = 0
        self.broken = False
        # WeasyPrint keeps font files here; a killed worker cannot remove them itself.
        self.temp_dir = tempfile.mkdtemp(prefix="voltare_pdf_worker_")
        env = {k: v for k, v in os.environ.items() if k.upper() in _ENV_ALLOWED}
        env.update(TMPDIR=self.temp_dir, TEMP=self.temp_dir, TMP=self.temp_dir)
        self.process = subprocess.Popen(
            [sys.executable, WORKER_PATH],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            self._exchange(None, timeout)
        except BaseException:
            self.close()
            raise

    def _exchange(self, body, timeout):
        """Send one request (None = wait for the ready message), return (header, body)."""
        timed_out = threading.Event()

        def expire():
            timed_out.set()
            self.process.kill()  # makes the blocked read or write below fail

        timer = threading.Timer(timeout, expire)
        timer.daemon = True
        timer.start()
        try:
            if body is not None:
                self.process.stdin.write(FRAME.pack(2, len(body)) + b"{}")
                self.process.stdin.write(body)
                self.process.stdin.flush()
            stream = self.process.stdout
            header_size, body_size = FRAME.unpack(stream.read(FRAME.size))
            header = json.loads(stream.read(header_size))
            payload = stream.read(body_size)
            if len(payload) != body_size:
                raise EOFError
        except (OSError, EOFError, ValueError, struct.error) as exc:
            self.broken = True
            if timed_out.is_set():
                raise TimeoutError(f"PDF generation timed out after {timeout:g} seconds") from None
            logger.error("WeasyPrint worker stopped unexpectedly (exit=%s)", self.process.poll())
            raise PDFEngineError("The PDF renderer stopped unexpectedly. Please try again.") from exc
        finally:
            timer.cancel()

        if not header["ok"]:
            logger.error("WeasyPrint failed (code=%s, type=%s)", header["code"], header.get("type"))
            error, message = _ERRORS.get(
                header["code"], (PDFEngineError, "The resume PDF could not be rendered.")
            )
            raise error(message)
        return header, payload

    def render(self, body, timeout):
        self.jobs += 1
        return self._exchange(body, timeout)

    def alive(self):
        return self.process.poll() is None

    def close(self):
        if self.alive():
            self.process.kill()
        self.process.wait()
        for stream in (self.process.stdin, self.process.stdout):
            try:
                stream.close()
            except OSError:
                pass
        shutil.rmtree(self.temp_dir, ignore_errors=True)


class WorkerPool:
    def __init__(self, size):
        self._slots = threading.BoundedSemaphore(size)
        self._idle = []
        self._lock = threading.Lock()

    def render(self, body):
        timeout = _setting("PDF_RENDER_TIMEOUT_SECONDS", 30.0)
        if not self._slots.acquire(timeout=_setting("PDF_QUEUE_TIMEOUT_SECONDS", 30.0)):
            raise PDFEngineBusy("PDF export is busy. Please try again in a moment.")
        worker = None
        try:
            worker = self._take() or _Worker(timeout)
            result = worker.render(body, timeout)
            if worker.jobs < _setting("PDF_WORKER_MAX_JOBS", 100):
                self._give(worker)
                worker = None
            return result
        except PDFEngineError:
            # Keep the worker if it reported the failure itself.
            if worker is not None and not worker.broken and worker.alive():
                self._give(worker)
                worker = None
            raise
        finally:
            if worker is not None:
                worker.close()
            self._slots.release()

    def _take(self):
        with self._lock:
            while self._idle:
                worker = self._idle.pop()
                if worker.alive():
                    return worker
                worker.close()
        return None

    def _give(self, worker):
        with self._lock:
            self._idle.append(worker)

    def warm_up(self):
        """Start one worker ahead of the first request."""
        with self._slots:
            worker = self._take() or _Worker(_setting("PDF_RENDER_TIMEOUT_SECONDS", 30.0))
            self._give(worker)

    def close(self):
        with self._lock:
            workers, self._idle = self._idle, []
        for worker in workers:
            worker.close()


_pool = None
_pool_lock = threading.Lock()


def get_pool():
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = WorkerPool(max(1, _setting("PDF_MAX_CONCURRENCY", min(2, os.cpu_count() or 1))))
        return _pool


def shutdown():
    global _pool
    with _pool_lock:
        pool, _pool = _pool, None
    if pool is not None:
        pool.close()


atexit.register(shutdown)


def generate_pdf(html_content, output_path):
    body = html_content.encode("utf-8")
    if len(body) > _setting("PDF_MAX_HTML_BYTES", 2 * 1024 * 1024):
        raise PDFInputTooLarge("The resume is too large to export.")
    started = time.perf_counter()
    header, pdf = get_pool().render(body)
    try:
        with open(output_path, "wb") as handle:
            handle.write(pdf)
    except OSError:
        if os.path.exists(output_path):
            os.remove(output_path)
        raise PDFEngineError("The resume PDF could not be saved.") from None
    if header["overflow_px"] > 0:
        # Fixed one-page templates clip here, exactly as they do in Chromium.
        logger.warning("Resume content extends %.0fpx past the page and is clipped", header["overflow_px"])
    logger.info("WeasyPrint rendered %d page(s) in %.2fs", header["pages"], time.perf_counter() - started)
    return output_path

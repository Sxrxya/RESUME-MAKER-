"""Benchmark the engine in PDF_ENGINE inside a Linux container.

    docker run --rm --cpus 2 --memory 2g -e PDF_ENGINE=weasyprint \
        -v "$PWD/benchmarks:/app/benchmarks" IMAGE python benchmarks/benchmark.py

Memory and CPU come from the container's cgroup v2 counters, so all child
processes are included. "MB" is the peak of anonymous plus shared memory (what
can trigger an out-of-memory kill), sampled every 20 ms, minus the idle
benchmark process. Run each engine with the same limits. Prints JSON lines. Set REPEATS to
change the runs per case (default 4) or SECTION=cases|concurrent to run one part.
"""
import json
import os
import statistics
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import backend.api_server  # noqa: F401  (count the API's own memory in the baseline)
from backend.pdf_generator import generate_pdf_sync, get_pdf_engine, verify_pdf
from benchmarks.pdf_cases import all_cases

CASES = {
    "simple one-page": "technical_simple",
    "standard two-page": "paged_two_pages",
    "long three-page": "paged_three_pages",
    "photo and SVG icons": "paged_photo_svg",
    "multiple fonts (strict)": "strict_typical",
    "dense strict": "strict_dense",
    "dense technical": "technical_dense",
    "with preview layout": "technical_overrides",
}


def counters(path):
    with open("/sys/fs/cgroup/" + path) as handle:
        return {k: int(v) for k, v in (line.split() for line in handle)}


def memory_mb():
    stat = counters("memory.stat")
    return (stat["anon"] + stat["shmem"]) / 1048576


def cpu_seconds():
    return counters("cpu.stat")["usage_usec"] / 1e6


class Peak:
    def __enter__(self):
        self.value, self.running = 0, True
        self.thread = threading.Thread(target=self.sample)
        self.thread.start()
        return self

    def sample(self):
        while self.running:
            self.value = max(self.value, memory_mb())
            time.sleep(0.02)

    def __exit__(self, *_):
        self.running = False
        self.thread.join()


def export(html):
    fd, path = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    started = time.perf_counter()
    try:
        generate_pdf_sync(html, path)
        elapsed = time.perf_counter() - started
        return elapsed, os.path.getsize(path), verify_pdf(path)["has_content"]
    except Exception as exc:
        print(json.dumps({"error": type(exc).__name__}), flush=True)
        return time.perf_counter() - started, 0, False
    finally:
        os.remove(path)


def main():
    repeats = int(os.environ.get("REPEATS", 4))
    engine = get_pdf_engine()
    html = all_cases()
    idle = memory_mb()
    seconds, _, _ = export(html["technical_simple"])
    print(json.dumps({"engine": engine, "case": "first export after start", "s": round(seconds, 2)}), flush=True)
    section = os.environ.get("SECTION", "")
    for label, name in CASES.items() if section != "concurrent" else ():
        cpu = cpu_seconds()
        with Peak() as peak:
            runs = [export(html[name]) for _ in range(repeats)]
        print(json.dumps({
            "engine": engine, "case": label, "median_s": round(statistics.median(r[0] for r in runs), 2),
            "max_s": round(max(r[0] for r in runs), 2), "cpu_s": round((cpu_seconds() - cpu) / repeats, 2),
            "mb": round(peak.value - idle), "pdf_kb": runs[0][1] // 1024, "ok": f"{sum(r[2] for r in runs)}/{repeats}",
        }), flush=True)
    for parallel in (4, 8) if section != "cases" else ():
        cpu, started = cpu_seconds(), time.perf_counter()
        with Peak() as peak, ThreadPoolExecutor(parallel) as pool:
            runs = list(pool.map(export, [html["technical_dense"]] * parallel))
        print(json.dumps({
            "engine": engine, "case": f"{parallel} concurrent", "wall_s": round(time.perf_counter() - started, 2),
            "median_s": round(statistics.median(r[0] for r in runs), 2), "max_s": round(max(r[0] for r in runs), 2),
            "cpu_s": round((cpu_seconds() - cpu) / parallel, 2), "mb": round(peak.value - idle),
            "ok": f"{sum(r[2] for r in runs)}/{parallel}",
        }), flush=True)


if __name__ == "__main__":
    main()

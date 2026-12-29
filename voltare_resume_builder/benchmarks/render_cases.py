"""Render every case with the engine in PDF_ENGINE: python benchmarks/render_cases.py OUT_DIR

With --reference, use Chromium with two of its artefacts removed, to separate
real layout differences from them: glyph widths rounded by font hinting, and
the auto-fit script measuring before the web fonts have loaded.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.pdf_generator import generate_pdf_sync, get_pdf_engine
from benchmarks.pdf_cases import all_cases

FIT_START = "window.addEventListener('DOMContentLoaded', () => {"


def render_reference(out):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--font-render-hinting=none"])
        for name, html in all_cases().items():
            page = browser.new_page()
            html, _, script = html.partition("<script>")
            page.set_content(html, wait_until="networkidle")
            page.evaluate("() => document.fonts.ready.then(() => null)")
            if script:
                body = script.split("</script>")[0].strip()
                assert body.startswith(FIT_START) and body.endswith("});")
                page.evaluate("() => {" + body[len(FIT_START):-3] + "}")
            page.pdf(path=os.path.join(out, name + ".pdf"), format="A4",
                     print_background=True, prefer_css_page_size=True)
            page.close()
        browser.close()


if __name__ == "__main__":
    reference = "--reference" in sys.argv
    out = os.path.join(sys.argv[1], "reference" if reference else get_pdf_engine())
    os.makedirs(out, exist_ok=True)
    if reference:
        render_reference(out)
        sys.exit()
    for name, html in all_cases().items():
        started = time.perf_counter()
        generate_pdf_sync(html, os.path.join(out, name + ".pdf"))
        print(f"{get_pdf_engine()} {name} {time.perf_counter() - started:.2f}s", flush=True)

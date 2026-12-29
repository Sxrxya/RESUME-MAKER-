"""Compare two folders of PDFs page by page: python benchmarks/compare_engines.py OUT_DIR

Compares OUT_DIR/weasyprint with OUT_DIR/reference (or with OUT_DIR/chromium
if --chromium is given), all written by render_cases.py. Writes side-by-side PNGs with an overlay (red = only Chromium, blue = only WeasyPrint)
to OUT_DIR/compare.
"""
import glob
import os
import re
import sys

import fitz
from PIL import Image, ImageChops, ImageOps


def words(page):
    """Words in a drawing-order-independent order, with their boxes."""
    return sorted((w[4], round(w[1]), w[0], w[3], w[2]) for w in page.get_text("words"))


def line_breaks(page):
    """Words grouped into visual lines, tolerating small baseline differences."""
    lines, bottom = [], None
    for word in sorted(page.get_text("words"), key=lambda w: w[3]):
        if bottom is None or word[3] - bottom > 4:
            lines.append([])
            bottom = word[3]
        lines[-1].append(word)
    return [" ".join(w[4] for w in sorted(line)) for line in lines]


def raster(page):
    pixmap = page.get_pixmap(dpi=100)
    return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


def compare(name, reference, candidate, out):
    a, b = fitz.open(reference), fitz.open(candidate)
    text = lambda doc: re.sub(r"\s+", "", "".join(p.get_text() for p in doc))
    same_text = sorted(text(a)) == sorted(text(b))
    shifts = [0.0]
    same_lines = len(a) == len(b)
    for number, (pa, pb) in enumerate(zip(a, b)):
        same_lines = same_lines and line_breaks(pa) == line_breaks(pb)
        wa, wb = words(pa), words(pb)
        if [w[0] for w in wa] == [w[0] for w in wb]:
            shifts += [max(abs(x[2] - y[2]), abs(x[3] - y[3])) for x, y in zip(wa, wb)]
        else:
            shifts.append(float("nan"))
        ia, ib = raster(pa), raster(pb)
        ib = ib.resize(ia.size) if ib.size != ia.size else ib
        ga, gb = ia.convert("L"), ib.convert("L")
        overlay = Image.merge("RGB", (gb, ImageChops.lighter(ga, gb), ga))
        sheet = Image.new("RGB", (ia.width * 3 + 20, ia.height), "black")
        for i, image in enumerate((ia, ib, overlay)):
            sheet.paste(image, (i * (ia.width + 10), 0))
        sheet.save(os.path.join(out, f"{name}_p{number + 1}.png"))
    fonts = lambda doc: sorted({re.sub(r"^[A-Z]{6}\+", "", f[3]) for p in doc for f in p.get_fonts()})
    links = lambda doc: sorted(l.get("uri", "") for p in doc for l in p.get_links())
    return {
        "pages": (len(a), len(b)),
        "same_text": same_text,
        "same_lines": same_lines,
        "max_shift_pt": max(shifts) if all(s == s for s in shifts) else None,
        "same_links": links(a) == links(b),
        "fonts": (fonts(a), fonts(b)),
        "kb": (os.path.getsize(reference) // 1024, os.path.getsize(candidate) // 1024),
    }


if __name__ == "__main__":
    root = sys.argv[1]
    out = os.path.join(root, "compare")
    os.makedirs(out, exist_ok=True)
    baseline = "chromium" if "--chromium" in sys.argv else "reference"
    print(f"{'case':24}{'pages':8}{'text':6}{'lines':7}{'shift pt':10}{'links':7}KB")
    for path in sorted(glob.glob(os.path.join(root, baseline, "*.pdf"))):
        name = os.path.basename(path)[:-4]
        r = compare(name, path, os.path.join(root, "weasyprint", name + ".pdf"), out)
        shift = "n/a" if r["max_shift_pt"] is None else f"{r['max_shift_pt']:.2f}"
        print(f"{name:24}{'%d/%d' % r['pages']:8}{'ok' if r['same_text'] else 'DIFF':6}"
              f"{'ok' if r['same_lines'] else 'DIFF':7}{shift:10}{'ok' if r['same_links'] else 'DIFF':7}%d/%d" % r["kb"])
        if "-v" in sys.argv:
            print("   ", *r["fonts"], sep="\n    ")

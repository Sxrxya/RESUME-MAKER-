"""WeasyPrint render worker. Runs as a child process of `weasyprint_engine`.

Reads framed requests on stdin and writes framed responses on stdout until
stdin closes, so it exits by itself if the parent dies. A frame is two
big-endian uint32 lengths, a JSON header, then a binary body (HTML in, PDF
out).

Resume text is never logged: failures are reported as a short code and an
exception class name only.
"""
import io
import json
import logging
import os
import re
import struct
import sys

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pdf_assets")
FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")
FRAME = struct.Struct(">II")

# The faces the templates request from Google Fonts and no other weights, so that
# weight fallback (500 -> 400) matches Chromium.
FONT_FACES = [
    ("Cormorant Garamond", 400, "normal", "CormorantGaramond-Regular.ttf"),
    ("Cormorant Garamond", 400, "italic", "CormorantGaramond-Italic.ttf"),
    ("Cormorant Garamond", 600, "normal", "CormorantGaramond-SemiBold.ttf"),
    ("Cormorant Garamond", 700, "normal", "CormorantGaramond-Bold.ttf"),
    ("Cormorant SC", 600, "normal", "CormorantSC-SemiBold.ttf"),
    ("Cormorant SC", 700, "normal", "CormorantSC-Bold.ttf"),
    ("EB Garamond", 400, "normal", "EBGaramond-Regular.ttf"),
    ("EB Garamond", 400, "italic", "EBGaramond-Italic.ttf"),
    ("EB Garamond", 600, "normal", "EBGaramond-SemiBold.ttf"),
    ("EB Garamond", 700, "normal", "EBGaramond-Bold.ttf"),
    ("Tinos", 400, "normal", "Tinos-Regular.ttf"),
    ("Tinos", 400, "italic", "Tinos-Italic.ttf"),
    ("Tinos", 700, "normal", "Tinos-Bold.ttf"),
    # Chromium takes this one from Liberation Serif, which has the same design.
    ("Tinos", 700, "italic", "Tinos-BoldItalic.ttf"),
]

MAX_IMAGE_BYTES = int(os.environ.get("PDF_MAX_IMAGE_BYTES", 5 * 1024 * 1024))
MAX_IMAGE_PIXELS = int(os.environ.get("PDF_MAX_IMAGE_PIXELS", 20_000_000))

# Constants of the auto-fit script embedded by flexible_renderer.py.
SHEET_HEIGHT = 1123
SAFE_CEILING = 1105


class FontsMissing(Exception):
    pass


class ResourceRejected(Exception):
    pass


def _limit_memory():
    """Cap this process so a pathological document cannot exhaust the container."""
    limit_mb = int(os.environ.get("PDF_WORKER_MEMORY_MB", 1024))
    if limit_mb <= 0:
        return
    try:
        import resource
    except ImportError:  # Windows
        return
    resource.setrlimit(resource.RLIMIT_AS, (limit_mb * 1024 * 1024,) * 2)


def _build_fetcher():
    from PIL import Image
    from weasyprint.urls import FatalURLFetchingError, URLFetcher, URLFetcherResponse

    class ResumeFetcher(URLFetcher):
        """Allow embedded images only: no network and no filesystem access.

        Anything else aborts the render instead of being dropped, so a PDF is
        never returned with a visual element silently missing.
        """

        rejected = False

        def _reject(self, reason):
            # WeasyPrint swallows this exception inside SVG images, so
            # Renderer.render() also checks the flag.
            self.rejected = True
            return FatalURLFetchingError(reason)

        def fetch(self, url, headers=None):
            if re.match(r"https://fonts\.googleapis\.com/css2?\?", url):
                # Bundled copies of these fonts are already registered.
                return URLFetcherResponse(url, b"", {"Content-Type": "text/css"})
            if not re.match(r"data:image/", url, re.IGNORECASE):
                raise self._reject("resource not allowed")
            if len(url) > MAX_IMAGE_BYTES * 4 // 3 + 200:
                raise self._reject("image too large")
            try:
                response = super().fetch(url, headers)
                content = response.read()
                if "svg" not in response.content_type:
                    with Image.open(io.BytesIO(content)) as image:
                        width, height = image.size
                        image.verify()
                    if width * height > MAX_IMAGE_PIXELS:
                        raise ValueError("too many pixels")
            except Exception:
                raise self._reject("image unusable") from None
            return URLFetcherResponse(url, content, {"Content-Type": response.content_type})

    return ResumeFetcher()


class Renderer:
    def __init__(self):
        import weasyprint
        from weasyprint.text.fonts import FontConfiguration

        self.weasyprint = weasyprint
        self.fetcher = _build_fetcher()
        self.font_config = FontConfiguration()
        rules = []
        for family, weight, style, filename in FONT_FACES:
            path = os.path.join(FONTS_DIR, filename)
            if not os.path.isfile(path):
                raise FontsMissing(filename)
            rules.append(
                f"@font-face {{ font-family: '{family}'; font-weight: {weight}; "
                f"font-style: {style}; src: url('{filename}'); }}"
            )
        self.stylesheets = [
            weasyprint.CSS(
                string="\n".join(rules),
                base_url=FONTS_DIR + os.sep,
                font_config=self.font_config,
            ),
            weasyprint.CSS(filename=os.path.join(ASSETS_DIR, "weasyprint.css")),
        ]

    def _layout(self, html):
        return html.render(font_config=self.font_config, stylesheets=self.stylesheets)

    def render(self, source):
        self.fetcher.rejected = False
        # The base URL makes relative references reach the fetcher, which rejects
        # them; without one WeasyPrint drops them and carries on.
        html = self.weasyprint.HTML(
            string=source, url_fetcher=self.fetcher, base_url="https://resume.invalid/"
        )
        document = self._layout(html)
        sheet = html.etree_element.find('.//div[@class]')
        if sheet is not None and "sheet" in sheet.get("class").split():
            document = self._auto_fit(html, sheet, document)
        pdf = document.write_pdf()
        if self.fetcher.rejected:
            raise ResourceRejected
        return pdf, len(document.pages), _overflow_px(document)

    def _auto_fit(self, html, sheet, document):
        """Port of the DOMContentLoaded script in flexible_renderer.py.

        WeasyPrint does not run JavaScript. The script grows type and spacing
        until the page is about 98% full, choosing the largest ratio k/256 that
        still fits. This finds the same ratio but interpolates between probes,
        because each probe here is a full layout. Keep both in step.
        """
        used, padding = _used_height(document)
        if used is None or used / SHEET_HEIGHT < 0.65 or SAFE_CEILING - used <= 22:
            return document

        declared = {}
        for block in re.findall(r"\.sheet \{(.*?)\}", html.etree_element.findtext(".//style"), re.DOTALL)[:1]:
            declared = {k: float(v) for k, v in re.findall(r"(--[\w-]+):\s*([\d.]+)", block)}
        base = lambda name, default: declared.get(name) or default

        def lerp(a, b, ratio):
            return a + (b - a) * ratio

        def js_round(value):
            return int(value + 0.5)

        def probe(k):
            r = k / 256
            pad = js_round(lerp(padding, 44, r))
            sheet.set("style", (
                f"--fs:{lerp(base('--fs', 13.2), 15.0, r):.2f}px;"
                f"--lh:{lerp(base('--lh', 1.20), 1.38, r):.2f};"
                f"--summary-lh:{lerp(base('--summary-lh', 1.22), 1.42, r):.2f};"
                f"--gap:{js_round(lerp(base('--gap', 13), 24, r))}px;"
                f"--item-gap:{js_round(lerp(base('--item-gap', 5), 11, r))}px;"
                f"--bullet-gap:{lerp(base('--bullet-gap', 2.5), 5, r):.1f}px;"
                f"padding-top:{pad}px;padding-bottom:{pad}px"
            ))
            candidate = self._layout(html)
            return candidate, _used_height(candidate)[0]

        low, low_used, best = 0, used, None
        high, high_used = 256, None
        guess = 255
        while high - low > 1:
            candidate, height = probe(guess)
            if height <= SAFE_CEILING:
                low, low_used, best = guess, height, candidate
            else:
                high, high_used = guess, height
            if high_used is None:
                break  # 255/256 fits: the script's maximum
            span = max(high_used - low_used, 0.01)
            guess = low + round((high - low) * (SAFE_CEILING - low_used) / span)
            guess = min(max(guess, low + 1), high - 1)
        if best is None:
            best, _ = probe(0)
        return best


def _boxes(document):
    return document.pages[0]._page_box.descendants()


def _classes(box):
    element = getattr(box, "element", None)
    return (element.get("class") or "").split() if element is not None else []


def _used_height(document):
    """(header + sections + sheet padding, top padding) in px, like measureUsed()."""
    sheet = header = sections = None
    for box in _boxes(document):
        if getattr(box, "element", None) is None or not hasattr(box, "border_height"):
            continue
        classes = _classes(box)
        if sheet is None and "sheet" in classes:
            sheet = box
        elif header is None and box.element_tag == "header":
            header = box
        elif sections is None and "sections-box" in classes:
            sections = box
    if not (sheet and header and sections):
        return None, 0
    used = header.border_height() + sections.border_height() + sheet.padding_top + sheet.padding_bottom
    return used, sheet.padding_top


def _overflow_px(document):
    """How far text extends below a fixed-height one-page template (0 if it fits)."""
    from weasyprint.formatting_structure import boxes

    page_box = None
    bottom = 0
    for box in _boxes(document):
        if page_box is None and {"sheet", "resume-page"} & set(_classes(box)):
            page_box = box
        elif page_box is not None and isinstance(box, boxes.LineBox):
            bottom = max(bottom, box.position_y + box.height)
    if page_box is None:
        return 0
    return max(0, round(bottom - page_box.position_y - page_box.border_height(), 1))


def _read_exactly(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise EOFError
    return data


def _send(stream, header, body=b""):
    encoded = json.dumps(header).encode()
    stream.write(FRAME.pack(len(encoded), len(body)))
    stream.write(encoded)
    stream.write(body)
    stream.flush()


def main():
    # Keep the real stdout for frames; anything a library prints goes to stderr.
    output = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    logging.getLogger("weasyprint").addHandler(logging.NullHandler())
    logging.getLogger("weasyprint").propagate = False

    try:
        _limit_memory()
        renderer = Renderer()
        from weasyprint.urls import FatalURLFetchingError
    except FontsMissing:
        _send(output, {"ok": False, "code": "fonts_missing"})
        return 1
    except Exception as exc:
        _send(output, {"ok": False, "code": "unavailable", "type": type(exc).__name__})
        return 1
    _send(output, {"ok": True, "version": renderer.weasyprint.__version__})

    source = sys.stdin.buffer
    while True:
        try:
            header_size, body_size = FRAME.unpack(_read_exactly(source, FRAME.size))
            _read_exactly(source, header_size)
            html = _read_exactly(source, body_size).decode("utf-8")
        except EOFError:
            return 0
        try:
            pdf, pages, overflow = renderer.render(html)
            _send(output, {"ok": True, "pages": pages, "overflow_px": overflow}, pdf)
        except (FatalURLFetchingError, ResourceRejected):
            _send(output, {"ok": False, "code": "blocked_resource"})
        except MemoryError:
            _send(output, {"ok": False, "code": "out_of_memory"})
            return 1
        except Exception as exc:
            _send(output, {"ok": False, "code": "render_failed", "type": type(exc).__name__})


if __name__ == "__main__":
    sys.exit(main())

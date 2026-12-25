"""
Resume Masking Engine for Voltare Resume Builder
Supports PDF and DOCX anonymization while preserving document layout and
surrounding formatting. Masks keep the size, colour and position of the text
they replace.

Masking rules (visible text -> click destination):
- Phone:    9876543210 -> 98765xxxxx   -> voltare.in/university
- Email:    xxxx@gmail.com             -> mailto:connect@voltare.in
- LinkedIn: Linxxxin                   -> Voltare LinkedIn company page
- GitHub:   gitxxhubxxx                -> voltare.in
Any other external link is redirected to voltare.in.
"""

import copy
import io
import logging
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from typing import Any, Dict, List, Optional, Tuple

import docx
import fitz
from docx.oxml import OxmlElement
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml.ns import qn

logger = logging.getLogger(__name__)

EMAIL_MASK = "xxxx@gmail.com"
LINKEDIN_MASK = "Linxxxin"
GITHUB_MASK = "gitxxhubxxx"
PHONE_MASK_SUFFIX = "xxxxx"

MASKED_LINK_REDIRECT_URL = "https://www.voltare.in/"
LINK_DESTINATIONS = {
    "phone": "https://www.voltare.in/university",
    "email": "mailto:connect@voltare.in",
    "linkedin": "https://www.linkedin.com/company/voltaretalent",
    "github": "https://www.voltare.in/",
}

STAT_KEYS = {
    "email": "emails",
    "linkedin": "linkedin_profiles",
    "github": "github_profiles",
    "phone": "phone_numbers",
}

CONTACT_SEPARATORS = "|\u2022\u00b7\u2219\u22c5"
# A wrapped contact line is rejoined only if its text stays at least this large.
MIN_JOINED_SCALE = 0.75

# (entity_type, start, end, masked_text) offsets into a piece of text
EntitySpan = Tuple[str, int, int, str]


class PDFProcessingError(Exception):
    """PDF failure with a safe message suitable for an upload result."""

    def __init__(self, user_message: str, technical_message: Optional[str] = None):
        self.user_message = user_message
        super().__init__(technical_message or user_message)


class _PDFNormalizationError(Exception):
    """Internal error that may be recoverable with QPDF."""


# Regular expression patterns for personal identifiable information (PII)
EMAIL_PATTERN = re.compile(
    r'\b([A-Za-z0-9._%+-]+)(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b',
    re.IGNORECASE
)

LINKEDIN_PATTERN = re.compile(
    r'((?:https?:\/\/)?(?:www\.)?linkedin\.com\/in\/|linkedin(?=\/))([^\s|,;]*)',
    re.IGNORECASE
)

GITHUB_PATTERN = re.compile(
    r'((?:https?:\/\/)?(?:www\.)?github\.com\/|github(?=\/))([^\s|,;]*)',
    re.IGNORECASE
)

# Phone pattern matching domestic and international formats with optional separators
PHONE_PATTERN = re.compile(
    r'(\+?\d{1,4}[-.\s]?)?\(?\d{2,5}\)?[-.\s]?\d{2,5}[-.\s]?\d{2,5}(?:[-.\s]?\d{1,5})?'
)

# The same pattern confined to one line, so a number is not merged with digits
# (such as a year) on the line above it.
PHONE_LINE_PATTERN = re.compile(PHONE_PATTERN.pattern.replace(r"\s", r"[^\S\r\n]").replace(
    r"[-.[^\S\r\n]]", r"(?:[-.]|[^\S\r\n])"
))

# Tolerates a space before the line break, as PDFs store widely spaced or wrapped numbers.
PHONE_WRAPPED_PATTERN = re.compile(PHONE_PATTERN.pattern.replace(r"[-.\s]", r"(?:[-.]|\s{1,2})"))

YEAR_RANGE_PATTERN = re.compile(
    r'\s*(?:19|20)\d{2}(?:[\s.,/\-\u2013\u2014\u2212]*(?:(?:19|20)\d{2}|\d{2}))*\s*'
)

PROFILE_HANDLE_PATTERN = re.compile(
    r'(linkedin\.com/in|github\.com)/([^/?#\s]+)', re.IGNORECASE
)


def _phone_mask_start(val: str) -> int:
    """Offset where the hidden part of a phone number begins (its last five digits)."""
    digits = [i for i, c in enumerate(val) if c.isdigit()]
    return digits[-6] + 1


def mask_phone_number(val: str) -> str:
    """
    Hide the last five digits, keeping any country code, with no spaces:
    +91 98765 43210 -> +9198765xxxxx.
    """
    if sum(c.isdigit() for c in val) >= 7:
        return "".join(val[:_phone_mask_start(val)].split()) + PHONE_MASK_SUFFIX
    return val


def is_year_range(val: str) -> bool:
    """Keep education and employment year ranges out of phone masking."""
    return bool(YEAR_RANGE_PATTERN.fullmatch(val))


def _new_stats() -> Dict[str, int]:
    return {**{key: 0 for key in STAT_KEYS.values()}, "total_masked": 0}


def _count(stats: Dict[str, int], ent_type: str) -> None:
    stats[STAT_KEYS[ent_type]] += 1
    stats["total_masked"] += 1


def find_entity_spans(
    text: str, extra: Optional[List[EntitySpan]] = None
) -> List[EntitySpan]:
    """Locate every detail to mask, as non-overlapping spans in reading order."""
    spans: List[EntitySpan] = []

    def add(ent_type, start, end, masked=None):
        for _, other_start, other_end, _ in spans:
            if other_start <= start < other_end:
                return
            if start < other_start < end:
                end = other_start
        raw = text[start:end]
        if ent_type == "phone":
            masked = mask_phone_number(raw)
        if raw and raw != masked:
            spans.append((ent_type, start, end, masked))

    # Addresses broken over two lines come first: the patterns see only one part.
    for ent_type, start, end, masked in extra or []:
        if "\n" in text[start:end]:
            add(ent_type, start, end, masked)
    for m in EMAIL_PATTERN.finditer(text):
        add("email", m.start(), m.end(), EMAIL_MASK)
    for m in LINKEDIN_PATTERN.finditer(text):
        add("linkedin", m.start(), m.end(), LINKEDIN_MASK)
    for m in GITHUB_PATTERN.finditer(text):
        add("github", m.start(), m.end(), GITHUB_MASK)
    for ent_type, start, end, masked in extra or []:
        add(ent_type, start, end, masked)

    def add_phone(m):
        raw = m.group(0)
        start = m.start() + len(raw) - len(raw.lstrip())
        if not is_year_range(raw):
            add("phone", start, start + len(raw.strip()))

    # A number wrapped onto a second line, where neither part is complete.
    for m in PHONE_WRAPPED_PATTERN.finditer(text):
        pieces = m.group(0).strip().splitlines()
        if (
            len(pieces) > 1
            and sum(c.isdigit() for c in m.group(0)) >= 10
            and all(sum(c.isdigit() for c in piece) < 10 for piece in pieces)
            and not any(is_year_range(piece) for piece in pieces)
        ):
            add_phone(m)
    for m in PHONE_LINE_PATTERN.finditer(text):
        add_phone(m)

    return sorted(spans, key=lambda span: span[1])


def _wrapped_address_span(text: str, pieces: List[Tuple[int, int]]) -> List[EntitySpan]:
    """Find an address that wrapped, given the text ranges of its link's areas."""
    pieces = sorted(set(pieces))
    if len(pieces) < 2 or any(
        text[a[1]:b[0]].strip() for a, b in zip(pieces, pieces[1:])
    ):
        return []
    address = "".join(text[start:end].strip() for start, end in pieces)
    for ent_type, pattern, masked in (
        ("email", EMAIL_PATTERN, EMAIL_MASK),
        ("linkedin", LINKEDIN_PATTERN, LINKEDIN_MASK),
        ("github", GITHUB_PATTERN, GITHUB_MASK),
    ):
        if pattern.fullmatch(address):
            return [(ent_type, pieces[0][0], pieces[-1][1], masked)]
    return []


def mask_text_content(text: str) -> Tuple[str, Dict[str, int]]:
    """
    Apply masking to plain text content and return masked text + stats.
    """
    stats = _new_stats()
    for ent_type, start, end, masked in reversed(find_entity_spans(text)):
        text = text[:start] + masked + text[end:]
        _count(stats, ent_type)
    return text, stats


def _classify_target(target: str) -> Optional[str]:
    """Tell which kind of contact detail an original link target points to."""
    target = target.strip().lower()
    if target.startswith("mailto:"):
        return "email"
    if target.startswith(("tel:", "callto:", "sms:")):
        return "phone"
    if "linkedin.com" in target:
        return "linkedin"
    if "github.com" in target:
        return "github"
    return None


def _destination(ent_type: Optional[str]) -> str:
    return LINK_DESTINATIONS.get(ent_type, MASKED_LINK_REDIRECT_URL)


def _linked_handle_spans(text: str, start: int, end: int, target: str) -> List[EntitySpan]:
    """Find a profile username used as the visible label of its own link."""
    m = PROFILE_HANDLE_PATTERN.search(target)
    if not m:
        return []
    ent_type = _classify_target(m.group(0))
    masked = LINKEDIN_MASK if ent_type == "linkedin" else GITHUB_MASK
    return [
        (ent_type, start + token.start(), start + token.end(), masked)
        for token in re.finditer(r"[^\s|,;]+", text[start:end])
        if m.group(2) in token.group(0)
    ]


def _normalize_pdf_with_pymupdf(file_bytes: bytes) -> Tuple[bytes, int]:
    document = None
    try:
        document = fitz.open(stream=file_bytes, filetype="pdf")
        if document.needs_pass:
            raise PDFProcessingError(
                "This PDF is password-protected. Upload an unlocked copy."
            )

        page_count = document.page_count
        if page_count < 1:
            raise _PDFNormalizationError("PDF contains no pages.")

        was_repaired = bool(getattr(document, "is_repaired", False))
        normalized_bytes = document.tobytes(garbage=4, deflate=True)
        document.close()

        document = fitz.open(stream=normalized_bytes, filetype="pdf")
        if document.needs_pass:
            raise _PDFNormalizationError("Normalized PDF unexpectedly requires a password.")
        if document.page_count != page_count:
            raise _PDFNormalizationError(
                f"Page count changed during normalization: {page_count} to {document.page_count}."
            )
        for page in document:
            page.get_links()

        if was_repaired:
            logger.warning("PyMuPDF repaired the uploaded PDF cross-reference structure.")
        return normalized_bytes, page_count
    except PDFProcessingError:
        raise
    except (fitz.FileDataError, RuntimeError, ValueError, OSError) as exc:
        raise _PDFNormalizationError(f"PyMuPDF could not normalize the PDF: {exc}") from exc
    finally:
        if document is not None:
            document.close()


def _recover_pdf_with_qpdf(file_bytes: bytes, qpdf_path: str) -> bytes:
    with tempfile.TemporaryDirectory(prefix="voltare-pdf-recovery-") as recovery_dir:
        input_path = os.path.join(recovery_dir, "candidate.pdf")
        output_path = os.path.join(recovery_dir, "recovered.pdf")
        with open(input_path, "wb") as input_file:
            input_file.write(file_bytes)

        try:
            result = subprocess.run(
                [qpdf_path, input_path, output_path],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise _PDFNormalizationError(f"QPDF recovery could not run: {exc}") from exc

        if result.returncode not in (0, 3) or not os.path.isfile(output_path):
            details = (result.stderr or result.stdout).strip()
            raise _PDFNormalizationError(
                f"QPDF exited with status {result.returncode}: {details or 'no diagnostic output'}"
            )

        with open(output_path, "rb") as recovered_file:
            return recovered_file.read()


def normalize_pdf(file_bytes: bytes) -> Tuple[bytes, int]:
    """Repair and normalize a PDF in memory without modifying its original bytes."""
    if not file_bytes:
        raise PDFProcessingError("The uploaded PDF is empty.")

    try:
        return _normalize_pdf_with_pymupdf(file_bytes)
    except PDFProcessingError:
        raise
    except _PDFNormalizationError as pymupdf_error:
        qpdf_path = shutil.which("qpdf")
        if not qpdf_path:
            raise PDFProcessingError(
                "This PDF could not be repaired. Re-export it as a new, unlocked PDF and upload it again.",
                f"PyMuPDF normalization failed: {pymupdf_error}; QPDF is not installed.",
            ) from pymupdf_error

        try:
            recovered_bytes = _recover_pdf_with_qpdf(file_bytes, qpdf_path)
            return _normalize_pdf_with_pymupdf(recovered_bytes)
        except PDFProcessingError:
            raise
        except _PDFNormalizationError as qpdf_error:
            raise PDFProcessingError(
                "This PDF is damaged or uses unsupported features and could not be repaired. Re-export it as a new PDF.",
                f"PyMuPDF normalization failed: {pymupdf_error}; QPDF recovery failed: {qpdf_error}",
            ) from qpdf_error


def _verify_masked_pdf(
    file_bytes: bytes,
    expected_page_count: int,
    originals_by_page: Dict[int, set],
    expected_links_by_page: Dict[int, List[str]],
) -> None:
    document = None
    try:
        document = fitz.open(stream=file_bytes, filetype="pdf")
        if document.needs_pass:
            raise PDFProcessingError("The generated masked PDF unexpectedly requires a password.")
        if document.page_count != expected_page_count:
            raise PDFProcessingError(
                "The generated PDF failed verification because its page count changed."
            )

        for page_index, page in enumerate(document):
            uris = [_external_target(link) for link in page.get_links()]
            uris = sorted(uri for uri in uris if uri)
            expected = sorted(expected_links_by_page.get(page_index, []))
            if len(uris) != len(expected):
                raise PDFProcessingError(
                    "The generated PDF failed verification because a hyperlink was lost."
                )
            if uris != expected:
                raise PDFProcessingError(
                    "The generated PDF failed verification because a hyperlink was not redirected."
                )

            text, _ = _page_characters(page)
            remaining = {text[start:end] for _, start, end, _ in find_entity_spans(text)}
            if remaining & originals_by_page.get(page_index, set()):
                raise PDFProcessingError(
                    "The generated PDF failed verification because detected personal information remains visible."
                )
    except PDFProcessingError:
        raise
    except (fitz.FileDataError, RuntimeError, ValueError, OSError) as exc:
        raise PDFProcessingError(
            "The generated masked PDF could not be verified.",
            f"PyMuPDF output verification failed: {exc}",
        ) from exc
    finally:
        if document is not None:
            document.close()


def _external_target(link: Dict[str, Any]) -> Optional[str]:
    """Return a link's external target; scheme-less URLs are reported as files."""
    if link.get("uri"):
        return link["uri"]
    if link.get("kind") in (fitz.LINK_LAUNCH, fitz.LINK_GOTOR):
        return link.get("file") or None
    return None


def _page_characters(page) -> Tuple[str, List[Optional[Dict[str, Any]]]]:
    """Return page text and, for each character, its position and style (None for newlines)."""
    text = []
    chars: List[Optional[Dict[str, Any]]] = []
    flags = fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_LIGATURES
    for block in page.get_text("rawdict", flags=flags).get("blocks", []):
        for line in block.get("lines", []):
            first = next((c for s in line["spans"] for c in s["chars"]), None)
            if first and len(chars) > 1 and text[-2].isspace() and chars[-2]:
                # Widely spaced words are reported as separate lines; rejoin them.
                last = chars[-2]
                gap = first["bbox"][0] - last["rect"].x1
                if (
                    abs(first["origin"][1] - last["origin"].y) < 0.5
                    and 0 <= gap <= last["span"]["size"] * 1.5
                ):
                    text.pop()
                    chars.pop()
            for span in line.get("spans", []):
                for char in span.get("chars", []):
                    # Keep one text position per entry so offsets stay aligned.
                    for value in char["c"]:
                        text.append(value)
                        chars.append({
                            "c": value,
                            "rect": fitz.Rect(char["bbox"]),
                            "origin": fitz.Point(char["origin"]),
                            "span": span,
                        })
            text.append("\n")
            chars.append(None)
    return "".join(text), chars


def _line_rects(chars) -> List[fitz.Rect]:
    """Join character boxes into one rectangle per line."""
    rects = []
    current = None
    for char in chars:
        if char is None:
            current = None
        elif current is None:
            current = fitz.Rect(char["rect"])
            rects.append(current)
        else:
            current.include_rect(char["rect"])
    return rects


def _base_font(span: Dict[str, Any], page_fonts: str) -> str:
    """
    Pick the standard font closest to the original one. Embedded fonts usually
    lack the mask's letters, so they cannot be reused.
    """
    name = span.get("font", "").lower()
    flags = span.get("flags", 0)
    bold = "bold" in name or bool(flags & fitz.TEXT_FONT_BOLD)
    italic = "italic" in name or "oblique" in name or bool(flags & fitz.TEXT_FONT_ITALIC)
    if name.startswith("type3"):
        # Chrome embeds web fonts without a name; go by the page's named fonts.
        name = page_fonts
    if any(x in name for x in ("courier", "mono", "consolas")):
        family = ("cour", "cobo", "coit", "cobi")
    elif "sans" not in name and (
        any(x in name for x in ("times", "serif", "georgia", "garamond", "cormorant"))
        or flags & fitz.TEXT_FONT_SERIFED
    ):
        family = ("tiro", "tibo", "tiit", "tibi")
    else:
        family = ("helv", "hebo", "heit", "hebi")
    return family[bold + 2 * italic]


class _LineLayout:
    """
    One line of text containing masks. PDF text has fixed positions, so a mask
    of a different width would leave a hole or an overlap; this works out where
    each part of the line belongs once the masks are in place.
    """

    def __init__(
        self, page, chars, anchor, labels, dropped, entity_of, drawings, graphics, page_fonts
    ):
        self.chars = chars
        size = chars[anchor]["span"]["size"]
        self.baseline = chars[anchor]["origin"].y
        middle = self.baseline - size * 0.25
        band = sorted(
            (
                i for i, char in enumerate(chars)
                if char and abs(char["origin"].y - self.baseline) <= size * 0.3
            ),
            key=lambda i: chars[i]["origin"].x,
        )
        solid = [i for i in band if not chars[i]["c"].isspace()]

        self.size = size

        # Stop at wide gaps (other columns) and at icons, which stay where they are.
        def connected(a, b):
            if a in entity_of and entity_of[a] == entity_of.get(b):
                return True
            left, right = chars[a]["rect"].x1, chars[b]["rect"].x0
            return right - left <= size * 1.5 and not any(
                rect.y0 < middle < rect.y1 and rect.x0 >= left - 1 and rect.x1 <= right + 1
                for rect in graphics
            )

        first = last = solid.index(anchor)
        while first > 0 and connected(solid[first - 1], solid[first]):
            first -= 1
        while last < len(solid) - 1 and connected(solid[last], solid[last + 1]):
            last += 1
        self.members = band[band.index(solid[first]):band.index(solid[last]) + 1]
        self.x0 = chars[solid[first]]["origin"].x
        self.x1 = chars[solid[last]]["rect"].x1

        # Split into original pieces and masks. A mask with no label takes no room.
        self.items = []
        previous = object()
        for i in self.members:
            key = labels[i][0] if i in labels else ("drop" if i in dropped else None)
            if key != previous:
                self.items.append({
                    "ids": [], "masked": key is not None,
                    "label": "", "x0": chars[i]["origin"].x,
                })
                previous = key
            item = self.items[-1]
            item["ids"].append(i)
            item["x1"] = max(item.get("x1", item["x0"]), chars[i]["rect"].x1)
            if i in labels and labels[i][1]:
                item["label"] = labels[i][1]
                item["span"] = chars[i]["span"]
        for item in self.items:
            item["width"] = 0 if item["masked"] else item["x1"] - item["x0"]
            if item["label"]:
                item["font"] = _base_font(item["span"], page_fonts)
                item["size"] = item["span"]["size"]
                item["width"] = fitz.get_text_length(
                    item["label"], fontname=item["font"], fontsize=item["size"]
                )

        # Horizontal limits: the page content, or neighbouring text on this line.
        boxes = [char["rect"] for char in chars if char and not char["c"].isspace()]
        boxes += [
            drawing["rect"] for drawing in drawings
            if drawing["rect"].width < page.rect.width * 0.97
        ]
        content_x0 = max(min(box.x0 for box in boxes), page.rect.x0)
        content_x1 = min(max(box.x1 for box in boxes), page.rect.x1)
        low = chars[solid[first - 1]]["rect"].x1 + size * 0.5 if first else content_x0
        high = (
            chars[solid[last + 1]]["rect"].x0 - size * 0.5
            if last < len(solid) - 1 else content_x1
        )

        # The line's own alignment.
        center = (self.x0 + self.x1) / 2
        self.low, self.high = low, high
        self.at_band_start = first == 0
        self.at_band_end = last == len(solid) - 1
        indented = self.x0 > content_x0 + 2
        centers = ((content_x0 + content_x1) / 2, (page.rect.x0 + page.rect.x1) / 2)
        if (
            self.at_band_start and self.at_band_end and indented
            and any(abs(center - x) <= 3 for x in centers)
        ):
            self.align = "center"
        elif indented and abs(self.x1 - content_x1) <= 1.5:
            self.align = "right"
        else:
            self.align = "left"

        self.gaps = [
            0 if a["masked"] and not a["label"] else b["x0"] - a["x1"]
            for a, b in zip(self.items, self.items[1:])
        ]
        self.width = sum(self.gaps) + sum(item["width"] for item in self.items)
        # Space on either side of the separators in this line.
        visible = solid[first:last + 1]
        self.separator_gaps = [
            chars[b]["rect"].x0 - chars[a]["rect"].x1
            for a, b in zip(visible, visible[1:])
            if chars[a]["c"] in CONTACT_SEPARATORS or chars[b]["c"] in CONTACT_SEPARATORS
        ]
        self.first_character = chars[solid[first]]["c"]
        self.last_character = chars[solid[last]]["c"]
        self.has_icons = any(
            rect.y0 < middle < rect.y1 and rect.width < size * 3
            for rect in graphics
        )
        self.place(self.x0, self.baseline, 1.0)

        self.top = min(chars[i]["rect"].y0 for i in self.members)
        self.bottom = max(chars[i]["rect"].y1 for i in self.members)
        self.underlines = [
            drawing for drawing in drawings
            if drawing["rect"].height <= 2 < drawing["rect"].width
            and self.x0 - 1 <= drawing["rect"].x0
            and drawing["rect"].x1 <= self.x1 + 1
            and self.baseline - 0.5 <= drawing["rect"].y0
            and drawing["rect"].y1 <= self.bottom + 2
        ]

    def place(self, x: float, baseline: float, scale: float) -> None:
        self.new_baseline = baseline
        self.scale = scale
        for item, gap in zip(self.items, self.gaps + [0]):
            item["new_x"] = x
            x += (item["width"] + gap) * scale

    def new_y(self, y: float) -> float:
        return self.new_baseline + (y - self.baseline) * self.scale

    def item_at(self, x: float) -> Dict[str, Any]:
        found = self.items[0]
        for item in self.items:
            if item["x0"] <= x:
                found = item
        return found

    def move_x(self, x: float) -> float:
        """Where a horizontal position on the original line ends up."""
        item = self.item_at(x)
        if not item["masked"]:
            return item["new_x"] + (x - item["x0"]) * self.scale
        share = (x - item["x0"]) / max(item["x1"] - item["x0"], 0.01)
        return item["new_x"] + min(max(share, 0), 1) * item["width"] * self.scale

    def move_rect(self, rect: fitz.Rect) -> Optional[fitz.Rect]:
        """Follow a link's area to its new place; None if it is not on this line."""
        if not (
            self.top <= (rect.y0 + rect.y1) / 2 <= self.bottom
            and rect.x0 < self.x1 and rect.x1 > self.x0
        ):
            return None
        return fitz.Rect(
            self.move_x(rect.x0), self.new_y(rect.y0),
            self.move_x(rect.x1), self.new_y(rect.y1),
        )

    def draw(self, page, pieces_doc, piece_pages) -> None:
        """Draw the line left to right, so its text also reads continuously."""
        for item in self.items:
            if item["label"]:
                page.insert_text(
                    (item["new_x"], self.new_baseline),
                    item["label"],
                    fontsize=item["size"] * self.scale,
                    fontname=item["font"],
                    color=_rgb(item["span"]),
                )
            elif not item["masked"]:
                clip = fitz.Rect(
                    item["x0"] - 3, self.top - 3, item["x1"] + 3, self.bottom + 3
                ) & page.rect
                page.show_pdf_page(
                    fitz.Rect(
                        item["new_x"] + (clip.x0 - item["x0"]) * self.scale,
                        self.new_y(clip.y0),
                        item["new_x"] + (clip.x1 - item["x0"]) * self.scale,
                        self.new_y(clip.y1),
                    ),
                    pieces_doc,
                    piece_pages[item["ids"][0]],
                    clip=clip,
                )

        drawn = set()
        for line in self.underlines:
            rect = line["rect"]
            left, right = self.item_at(rect.x0 + 0.5), self.item_at(rect.x1 - 0.5)
            x0, x1 = self.move_x(rect.x0), self.move_x(rect.x1)
            if left["label"]:
                x0 = left["new_x"]
            if right["label"]:
                x1 = right["new_x"] + right["width"] * self.scale
            y = self.new_y((rect.y0 + rect.y1) / 2)
            if (x0, x1, y) in drawn or x1 <= x0:
                continue
            drawn.add((x0, x1, y))
            page.draw_line(
                (x0, y), (x1, y),
                color=line.get("fill") or line.get("color") or (0, 0, 0),
                width=(rect.height or line.get("width") or 0.5) * self.scale,
            )


def _fit_lines(lines: List[_LineLayout], minimum_scale: float = 0) -> bool:
    """
    Put lines one after another on the first one's baseline, keeping their
    alignment. Text shrinks only if it would not fit.
    """
    target = lines[0]
    # A wrapped first line can fill the width, so the shortest shows the alignment.
    guide = min(lines, key=lambda line: line.x1 - line.x0)
    separator_gaps = sorted(gap for line in lines for gap in line.separator_gaps)
    space = (
        separator_gaps[len(separator_gaps) // 2] if separator_gaps
        else target.size * 0.25
    )
    width = sum(line.width for line in lines) + space * (len(lines) - 1)
    center = (guide.x0 + guide.x1) / 2
    if guide.align == "center":
        room = 2 * min(center - target.low, target.high - center)
    elif guide.align == "right":
        room = guide.x1 - target.low
    else:
        room = target.high - target.x0
    room = max(room, target.x1 - target.x0)
    scale = min(1.0, room / width) if width else 1.0
    if scale < minimum_scale:
        return False

    x = {
        "center": center - width * scale / 2,
        "right": guide.x1 - width * scale,
        "left": target.x0,
    }[guide.align]
    for line in lines:
        line.place(x, target.baseline, scale)
        x += (line.width + space) * scale
    return True


def _is_wrapped(upper: _LineLayout, lower: _LineLayout) -> bool:
    """Whether a separator was left dangling where one line broke into two."""
    return (
        (upper.last_character in CONTACT_SEPARATORS
         or lower.first_character in CONTACT_SEPARATORS)
        and upper.at_band_end and lower.at_band_start
        and not upper.has_icons and not lower.has_icons
        and 0.5 * upper.size < lower.baseline - upper.baseline < 2.2 * upper.size
        and abs(upper.size - lower.size) < 0.5
        and lower.x0 < upper.x1 and upper.x0 < lower.x1
    )


def _neighbour(chars, line: _LineLayout, direction: int) -> Optional[int]:
    """First character of the next line below (1) or above (-1) this one."""
    found = [
        i for i, char in enumerate(chars)
        if char and not char["c"].isspace()
        and 0.5 * line.size
        < (char["origin"].y - line.baseline) * direction
        < 2.2 * line.size
    ]
    if not found:
        return None
    nearest = min(abs(chars[i]["origin"].y - line.baseline) for i in found)
    return min(
        (i for i in found if abs(chars[i]["origin"].y - line.baseline) < nearest + 1),
        key=lambda i: chars[i]["origin"].x,
    )


def _redact_characters(page, chars, indices) -> None:
    """Remove exactly these characters, leaving images and line art alone."""
    selected = set(indices)
    for rect in _line_rects([
        char if i in selected else None for i, char in enumerate(chars)
    ]):
        # Stay inside the glyph boxes so neighbouring text is not removed.
        inset_x = min(0.5, rect.width * 0.1)
        inset_y = rect.height * 0.35
        page.add_redact_annot(
            rect + (inset_x, inset_y, -inset_x, -inset_y), fill=False, cross_out=False
        )
    page.apply_redactions(
        images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE
    )


def _isolate_pieces(source, page_number: int, chars, layouts) -> Dict[int, int]:
    """
    Make a page holding only one piece of original text, for each piece, so it
    can be placed again with its own font. Nothing else is left on those pages.
    """
    pages = {}
    for layout in layouts:
        for item in layout.items:
            if item["masked"]:
                continue
            source.fullcopy_page(page_number)
            page = source[-1]
            kept = set(item["ids"])
            _redact_characters(
                page, chars, [i for i, char in enumerate(chars) if char and i not in kept]
            )
            page.add_redact_annot(page.rect, fill=False, cross_out=False)
            page.apply_redactions(
                images=fitz.PDF_REDACT_IMAGE_REMOVE,
                graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                text=fitz.PDF_REDACT_TEXT_NONE,
            )
            pages[item["ids"][0]] = page.number
    return pages


def _rgb(span: Dict[str, Any]) -> Tuple[float, ...]:
    color = span.get("color", 0)
    return tuple(((color >> shift) & 255) / 255.0 for shift in (16, 8, 0))


def _remove_underlines(page, layouts) -> None:
    rects = [line["rect"] for layout in layouts for line in layout.underlines]
    for rect in rects:
        page.add_redact_annot(rect + (-0.5, -0.5, 0.5, 0.5), fill=False, cross_out=False)
    if rects:
        page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_NONE,
            graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
            text=fitz.PDF_REDACT_TEXT_NONE,
        )


def mask_pdf(file_bytes: bytes) -> Tuple[bytes, Dict[str, Any]]:
    """
    Mask sensitive information and redirect external links while preserving PDF layout.
    """
    stats = _new_stats()
    normalized_bytes, expected_page_count = normalize_pdf(file_bytes)
    doc = fitz.open(stream=normalized_bytes, filetype="pdf")
    pieces_doc = fitz.open(stream=normalized_bytes, filetype="pdf")
    originals_by_page = {}
    expected_links_by_page = {}

    for page in doc:
        text, chars = _page_characters(page)
        original_links = [link for link in page.get_links() if _external_target(link)]

        handle_spans = []
        link_pieces: Dict[str, List[Tuple[int, int]]] = {}
        for link in original_links:
            inside = [
                i for i, char in enumerate(chars)
                if char and link["from"].contains((char["rect"].tl + char["rect"].br) / 2)
            ]
            if inside:
                handle_spans += _linked_handle_spans(
                    text, inside[0], inside[-1] + 1, _external_target(link)
                )
                link_pieces.setdefault(_external_target(link), []).append(
                    (inside[0], inside[-1] + 1)
                )
        for pieces in link_pieces.values():
            handle_spans += _wrapped_address_span(text, pieces)

        spans = find_entity_spans(text, handle_spans)
        originals_by_page[page.number] = {text[start:end] for _, start, end, _ in spans}

        # Lay out every line that contains a mask. The visible digits of a phone
        # number keep their own font; only hidden characters are replaced.
        labels = {}
        dropped = set()
        entity_of = {}
        for index, (ent_type, start, end, masked) in enumerate(spans):
            kept = _phone_mask_start(text[start:end]) if ent_type == "phone" else 0
            if kept and abs(chars[start]["origin"].y - chars[end - 1]["origin"].y) > 1:
                kept = 0  # Wrapped onto a second line: write the whole mask on the first.
            entity_of.update((i, index) for i in range(start, end) if chars[i])
            dropped.update(
                i for i in range(start, start + kept) if chars[i] and text[i].isspace()
            )
            label = PHONE_MASK_SUFFIX if kept else masked
            for i in range(start + kept, end):
                if chars[i]:
                    labels[i] = (index, label)
                    label = ""
            _count(stats, ent_type)

        drawings = page.get_drawings() if spans else []
        graphics = [drawing["rect"] for drawing in drawings]
        if spans:
            graphics += [fitz.Rect(image["bbox"]) for image in page.get_image_info()]
        page_fonts = " ".join(font[3] for font in page.get_fonts()).lower()
        layouts = []
        line_of = {}

        def add_line(anchor):
            layout = _LineLayout(
                page, chars, anchor, labels, dropped, entity_of,
                drawings, graphics, page_fonts,
            )
            layouts.append(layout)
            line_of.update((member, layout) for member in layout.members)
            return layout

        for i in sorted(labels):
            if i not in line_of and not text[i].isspace():
                add_line(i)

        # Rejoin a contact line that wrapped because the original details were long.
        placed = set()
        for layout in list(layouts):
            if id(layout) in placed:
                continue
            block = [layout]
            for direction in (-1, 1):
                while True:
                    edge = block[0] if direction < 0 else block[-1]
                    anchor = _neighbour(chars, edge, direction)
                    if anchor is None:
                        break
                    other = line_of.get(anchor) or _LineLayout(
                        page, chars, anchor, labels, dropped, entity_of,
                        drawings, graphics, page_fonts,
                    )
                    pair = (other, edge) if direction < 0 else (edge, other)
                    if id(other) in placed or not _is_wrapped(*pair):
                        break
                    block.insert(0 if direction < 0 else len(block), other)
            kinds = {
                spans[entity_of[i]][0]
                for line in block for i in line.members if i in entity_of
            }
            if len(block) > 1 and len(kinds) > 1 and _fit_lines(block, MIN_JOINED_SCALE):
                for line in block:
                    placed.add(id(line))
                    if line not in layouts:
                        layouts.append(line)
                        line_of.update((member, line) for member in line.members)
                # Write joined lines in reading order.
                layouts = [line for line in layouts if line not in block] + block
            else:
                _fit_lines([layout])
                placed.add(id(layout))

        masked_areas = []
        for ent_type, start, end, _ in spans:
            layout = line_of[start]
            line = [i for i in range(start, end) if line_of.get(i) is layout]
            original_area = _line_rects([chars[i] for i in line])[0]
            masked_areas.append((ent_type, original_area, layout.move_rect(original_area)))

        # Redirect links before removing text: redactions can delete link
        # annotations and leave the remaining ones without a usable reference.
        final_links = []
        for link in original_links:
            rect = fitz.Rect(link["from"])
            overlaps = [
                (abs(rect & area), ent_type)
                for ent_type, area, _ in masked_areas
                if rect.intersects(area)
            ]
            ent_type = (
                max(overlaps)[1] if overlaps
                else _classify_target(_external_target(link))
            )
            destination = _destination(ent_type)
            for layout in layouts:
                moved = layout.move_rect(rect)
                if moved:
                    rect = moved
                    break
            final_links.append((rect, destination))
            if link.get("uri"):
                link["from"] = rect
                link["uri"] = destination
                page.update_link(link)
            else:
                page.delete_link(link)

        # Details that were plain text, or shared one wide link, get their own link.
        for ent_type, _, area in masked_areas:
            destination = _destination(ent_type)
            covered = any(
                uri == destination and abs(rect & area) >= abs(area) * 0.5
                for rect, uri in final_links
                if rect.intersects(area)
            )
            if not covered:
                final_links.append((area, destination))

        if layouts:
            piece_pages = _isolate_pieces(pieces_doc, page.number, chars, layouts)
            _redact_characters(page, chars, line_of)
            _remove_underlines(page, layouts)
            for layout in layouts:
                layout.draw(page, pieces_doc, piece_pages)

        # Add the new links and restore any that the redactions removed.
        present = [(link["from"], link.get("uri")) for link in page.get_links()]
        for rect, destination in final_links:
            match = next(
                (
                    item for item in present
                    if item[1] == destination
                    and all(abs(x - y) < 0.01 for x, y in zip(item[0], rect))
                ),
                None,
            )
            if match:
                present.remove(match)
            else:
                page.insert_link({"kind": fitz.LINK_URI, "from": rect, "uri": destination})
        expected_links_by_page[page.number] = [uri for _, uri in final_links]

    output_stream = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    pieces_doc.close()
    _verify_masked_pdf(
        output_stream,
        expected_page_count,
        originals_by_page,
        expected_links_by_page,
    )
    return output_stream, stats


def _closest(element, tag: str):
    """Return the nearest ancestor with the given tag, or None."""
    element = element.getparent()
    while element is not None and element.tag != qn(tag):
        element = element.getparent()
    return element


def _paragraph_text_nodes(p):
    """Text nodes belonging to this paragraph, not to a text box nested in it."""
    return [node for node in p.iter(qn("w:t")) if _closest(node, "w:p") is p]



def _set_text_node_value(node, text: str) -> None:
    node.text = text
    space_attr = qn("xml:space")
    if text[:1].isspace() or text[-1:].isspace():
        node.set(space_attr, "preserve")
    else:
        node.attrib.pop(space_attr, None)


def _run_segment(run, target_node, text: str, keep_before: bool):
    children = list(run)
    target_index = children.index(target_node)
    segment = copy.deepcopy(run)
    segment_children = list(segment)
    segment_target = segment_children[target_index]

    for index, child in enumerate(segment_children):
        if child.tag == qn("w:rPr"):
            continue
        if (keep_before and index > target_index) or (
            not keep_before and index < target_index
        ):
            segment.remove(child)

    _set_text_node_value(segment_target, text)
    return segment


def _has_run_content(run) -> bool:
    return any(child.tag != qn("w:rPr") for child in run)


def _make_mask_run(source_run, masked: str):
    mask_run = OxmlElement("w:r")
    source_properties = source_run.find(qn("w:rPr"))
    if source_properties is not None:
        mask_run.append(copy.deepcopy(source_properties))
    text_node = OxmlElement("w:t")
    text_node.text = masked
    mask_run.append(text_node)
    return mask_run


def _in_field(p, run) -> bool:
    """Whether a run is inside a Word field, such as a HYPERLINK field."""
    if _closest(run, "w:fldSimple") is not None:
        return True
    depth = 0
    for element in p.iter(qn("w:fldChar"), qn("w:r")):
        if element is run:
            return depth > 0
        if element.tag == qn("w:fldChar"):
            kind = element.get(qn("w:fldCharType"))
            depth += {"begin": 1, "end": -1}.get(kind, 0)
    return False


def _link_mask_run(p, source_run, mask_run, ent_type: str, part):
    """Make a mask clickable, reusing the link it already sits in."""
    relationship_id = part.relate_to(
        _destination(ent_type), RT.HYPERLINK, is_external=True
    )
    existing = _closest(source_run, "w:hyperlink")
    if existing is not None:
        existing.set(qn("r:id"), relationship_id)
        existing.attrib.pop(qn("w:anchor"), None)
        return mask_run
    if _in_field(p, source_run) or source_run.getparent().tag not in (
        qn("w:p"), qn("w:sdtContent"), qn("w:smartTag")
    ):
        return mask_run
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)
    hyperlink.append(mask_run)
    return hyperlink


def _replace_run(run, replacements) -> None:
    parent = run.getparent()
    run_index = parent.index(run)
    parent.remove(run)
    for offset, replacement in enumerate(replacements):
        parent.insert(run_index + offset, replacement)


def mask_paragraph(p, part, original_targets: Dict[str, str], stats: Dict[str, int]) -> None:
    """
    Mask details across normal and hyperlink runs while preserving run formatting.
    """
    text_nodes = _paragraph_text_nodes(p)
    node_texts = [node.text or "" for node in text_nodes]
    paragraph_text = "".join(node_texts)

    handle_spans = []
    offset = 0
    for node, value in zip(text_nodes, node_texts):
        hyperlink = _closest(node, "w:hyperlink")
        if hyperlink is not None:
            target = original_targets.get(hyperlink.get(qn("r:id")), "")
            handle_spans += _linked_handle_spans(
                paragraph_text, offset, offset + len(value), target
            )
        offset += len(value)

    # Work backwards so earlier offsets stay valid.
    for ent_type, start, end, masked in reversed(
        find_entity_spans(paragraph_text, handle_spans)
    ):
        text_nodes = _paragraph_text_nodes(p)
        node_texts = [node.text or "" for node in text_nodes]
        offsets = []
        offset = 0
        for value in node_texts:
            offsets.append((offset, offset + len(value)))
            offset += len(value)

        start_node = next(
            i for i, (_, node_end) in enumerate(offsets) if node_end > start
        )
        end_node = next(
            i for i, (node_start, node_end) in enumerate(offsets)
            if node_start < end <= node_end
        )
        start_node_element = text_nodes[start_node]
        end_node_element = text_nodes[end_node]
        start_run = _closest(start_node_element, "w:r")
        end_run = _closest(end_node_element, "w:r")
        if start_run is None or end_run is None:
            raise ValueError("Text node is not contained in a Word run.")

        prefix = node_texts[start_node][:start - offsets[start_node][0]]
        suffix = node_texts[end_node][end - offsets[end_node][0]:]
        mask_element = _link_mask_run(
            p, start_run, _make_mask_run(start_run, masked), ent_type, part
        )
        prefix_run = _run_segment(start_run, start_node_element, prefix, keep_before=True)
        suffix_run = _run_segment(end_run, end_node_element, suffix, keep_before=False)
        before = [prefix_run] if _has_run_content(prefix_run) else []
        after = [suffix_run] if _has_run_content(suffix_run) else []

        if start_run is end_run:
            _replace_run(start_run, before + [mask_element] + after)
        else:
            for index in range(start_node + 1, end_node):
                _set_text_node_value(text_nodes[index], "")
            _replace_run(start_run, before + [mask_element])
            _replace_run(end_run, after)
        _count(stats, ent_type)


def _redirect_instruction(instruction: str) -> str:
    """Redirect the target of a HYPERLINK field instruction."""
    m = re.match(r'\s*HYPERLINK\s+"([^"]*)"', instruction, re.IGNORECASE)
    if not m:
        return instruction
    return f' HYPERLINK "{_destination(_classify_target(m.group(1)))}" '


def _redirect_field_links(root) -> None:
    """Redirect links stored as Word fields, which keep the URL in the document text."""
    for field in root.iter(qn("w:fldSimple")):
        field.set(qn("w:instr"), _redirect_instruction(field.get(qn("w:instr"), "")))

    pending = []

    def flush():
        if pending:
            original = "".join(node.text or "" for node in pending)
            redirected = _redirect_instruction(original)
            if redirected != original:
                for node in pending:
                    node.text = ""
                _set_text_node_value(pending[0], redirected)
            pending.clear()

    for element in root.iter(qn("w:instrText"), qn("w:fldChar")):
        if element.tag == qn("w:instrText"):
            pending.append(element)
        else:
            flush()
    flush()


def mask_docx(file_bytes: bytes) -> Tuple[bytes, Dict[str, Any]]:
    """
    Mask sensitive information and redirect external links while preserving DOCX structure.
    """
    stats = _new_stats()
    doc = docx.Document(io.BytesIO(file_bytes))

    for part in list(doc.part.package.iter_parts()):
        # Redirect every external hyperlink, including those in documents
        # without any text that requires masking.
        original_targets = {}
        for relationship_id, relationship in part.rels.items():
            if relationship.reltype == RT.HYPERLINK and relationship.is_external:
                original_targets[relationship_id] = relationship.target_ref
                relationship._target = _destination(
                    _classify_target(relationship.target_ref)
                )

        # The body, headers and footers, with their tables and text boxes.
        root = getattr(part, "element", None)
        if root is None or root.tag not in (qn("w:document"), qn("w:hdr"), qn("w:ftr")):
            continue
        _redirect_field_links(root)
        for hyperlink in root.iter(qn("w:hyperlink")):
            if hyperlink.get(qn("r:id")) in original_targets:
                hyperlink.attrib.pop(qn("w:tooltip"), None)
        for p in list(root.iter(qn("w:p"))):
            mask_paragraph(p, part, original_targets, stats)

    out_io = io.BytesIO()
    doc.save(out_io)
    return out_io.getvalue(), stats



def mask_resume_file(filename: str, file_bytes: bytes) -> Dict[str, Any]:
    """
    Main entry point for processing a resume file (PDF or DOCX).
    Produces masked content and generates the masked filename preserving original name + _Masked.
    """
    name_root, ext = os.path.splitext(filename)
    ext_lower = ext.lower()
    masked_filename = f"{name_root}_Masked{ext}"

    if ext_lower == ".pdf":
        masked_bytes, stats = mask_pdf(file_bytes)
    elif ext_lower in [".docx", ".doc"]:
        masked_bytes, stats = mask_docx(file_bytes)
    else:
        raise ValueError(f"Unsupported file format: {ext}. Only PDF and DOCX formats are supported.")

    file_id = uuid.uuid4().hex

    return {
        "success": True,
        "file_id": file_id,
        "original_filename": filename,
        "masked_filename": masked_filename,
        "file_type": ext_lower.replace(".", "").upper(),
        "original_size": len(file_bytes),
        "masked_size": len(masked_bytes),
        "stats": stats,
        "masked_bytes": masked_bytes,
    }

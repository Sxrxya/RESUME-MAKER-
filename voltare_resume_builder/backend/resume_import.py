"""Local-only text extraction and best-effort resume analysis."""
import io
import re
import zipfile
from typing import Any, Dict, List, Optional, Tuple


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_DOCUMENT_PAGES = 30
MAX_EXTRACTED_CHARACTERS = 200_000


class ResumeImportError(ValueError):
    """A safe, user-facing resume import error."""


SECTION_ALIASES = {
    "summary": {
        "summary", "professional summary", "profile", "professional profile",
        "career objective", "career summary", "objective", "about me",
    },
    "education": {
        "education", "education qualifications", "educational qualifications",
        "education and training", "academic background", "academic qualifications",
    },
    "projects": {
        "projects", "selected projects", "academic projects", "research",
        "research projects", "research project experience",
        "research project", "project experience", "key projects",
    },
    "experience": {
        "experience", "work experience", "professional experience",
        "employment", "employment history", "internships", "internship experience",
        "work history", "professional background", "work experience and internships",
        "professional experience and internships", "career history",
    },
    "skills": {
        "skills", "technical skills", "core skills", "key skills",
        "skills and competencies", "competencies", "professional skills",
        "technical professional skills", "areas of expertise", "core competencies",
    },
    "certifications": {
        "certifications", "certificates", "licenses and certifications",
        "certifications and licenses", "licenses and certificates", "licenses",
    },
    "achievements": {
        "achievements", "awards", "honors and awards", "honours and awards",
        "awards and achievements", "honors", "honours", "leadership",
        "achievements and leadership", "achievement and leadership",
        "extracurricular activities", "volunteering", "volunteer experience",
        "community involvement",
    },
    "publications": {"publications", "papers", "research publications", "patents"},
    "languages": {"languages", "language skills"},
    "additional": {
        "additional information", "interests", "interests and activities",
        "additional experience", "hobbies", "hobbies and interests", "references",
        "personal details", "contact details",
    },
}

STRICT_HEADINGS = {
    "professional summary",
    "education",
    "research project experience",
    "professional experience",
    "achievement and leadership",
}

TECHNICAL_SIGNALS = (
    r"\bsoftware (?:development|engineer|engineering)\b",
    r"\bprogramming\b",
    r"\bpython\b", r"\bjavascript\b", r"\btypescript\b", r"\bjava\b",
    r"\bc\+\+\b", r"\bsql\b", r"\b(?:machine learning|deep learning)\b",
    r"\bartificial intelligence\b", r"\bdata science\b",
    r"\bdata analytics?\b", r"\bdevops\b", r"\bcloud computing\b",
    r"\baws\b", r"\bazure\b", r"\bdocker\b", r"\bkubernetes\b",
    r"\bapi development\b", r"\bweb development\b",
    r"\bcybersecurity\b", r"\bnetwork engineering\b",
)

NON_TECHNICAL_SIGNALS = (
    r"\bhuman resources\b", r"\brecruit(?:ing|ment)\b",
    r"\bmarketing\b", r"\bsales\b", r"\bbusiness development\b",
    r"\bfinance\b", r"\baccounting\b", r"\badministration\b",
    r"\boperations\b", r"\bmanagement\b", r"\bconsulting\b",
    r"\bcustomer success\b", r"\bsupply chain\b", r"\blogistics\b",
    r"\bpublic relations\b", r"\bcommunications\b",
)

MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)"
)
YEAR = r"(?:19|20)\d{2}"
DATE_RANGE_RE = re.compile(
    rf"\b(?:(?:{MONTH})\s+)?{YEAR}"
    rf"(?:\s*(?:-|–|—|to)\s*(?:(?:{MONTH})\s+)?(?:{YEAR}|present|current))?\b",
    re.IGNORECASE,
)


def _normal_heading(line: str) -> str:
    value = re.sub(r"^\s*\d+[\s.)-]+", "", line.strip())
    if ":" in value:
        value = value.split(":", 1)[0]
    value = value.replace("&", " and ").replace("/", " ")
    value = re.sub(r"[^A-Za-z0-9 ]", " ", value)
    return re.sub(r"\s+", " ", value).strip().lower()


def _section_for_heading(line: str) -> Optional[str]:
    heading = _normal_heading(line)
    for section, aliases in SECTION_ALIASES.items():
        if heading in aliases:
            return section
    return None


def _extract_sections(text: str) -> Tuple[List[str], Dict[str, List[str]], List[str], List[str]]:
    header_lines: List[str] = []
    sections: Dict[str, List[str]] = {}
    section_order: List[str] = []
    headings: List[str] = []
    current: Optional[str] = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        section = _section_for_heading(line) if line else None
        if section:
            current = section
            sections.setdefault(section, [])
            if not section_order or section_order[-1] != section:
                section_order.append(section)
            headings.append(_normal_heading(line))
            if ":" in line:
                inline_content = line.split(":", 1)[1].strip()
                if inline_content:
                    sections[section].append(inline_content)
        elif current:
            sections[current].append(line)
        else:
            header_lines.append(line)

    return header_lines, sections, section_order, headings


def _extract_pdf(content: bytes) -> Tuple[str, Dict[str, Any]]:
    import fitz

    try:
        document = fitz.open(stream=content, filetype="pdf")
    except (fitz.FileDataError, RuntimeError, ValueError, OSError) as exc:
        raise ResumeImportError("The PDF is damaged or could not be opened.") from exc

    try:
        if document.needs_pass:
            raise ResumeImportError(
                "This PDF is password-protected. Remove its password and try again."
            )
        if len(document) == 0:
            raise ResumeImportError("The PDF contains no pages.")
        if len(document) > MAX_DOCUMENT_PAGES:
            raise ResumeImportError(
                f"The PDF has more than {MAX_DOCUMENT_PAGES} pages. Please upload a shorter resume."
            )

        page_texts = [page.get_text("text", sort=True) for page in document]
        text = "\n".join(page_texts)
        page = document[0]
        rect = page.rect
        is_single_a4 = (
            len(document) == 1
            and abs(rect.width - 595.28) <= 24
            and abs(rect.height - 841.89) <= 24
        )
        metadata = {
            "file_type": "PDF",
            "page_count": len(document),
            "single_page_a4": is_single_a4,
        }
    finally:
        document.close()

    return text, metadata


def _extract_docx(content: bytes) -> Tuple[str, Dict[str, Any]]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if "word/document.xml" not in archive.namelist():
                raise ResumeImportError("The DOCX file is not a valid Word document.")
            if len(entries) > 2000 or sum(entry.file_size for entry in entries) > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise ResumeImportError("The DOCX file expands beyond the supported size.")
    except ResumeImportError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise ResumeImportError("The DOCX file is damaged or could not be opened.") from exc

    try:
        document = Document(io.BytesIO(content))
    except Exception as exc:
        raise ResumeImportError("The DOCX file is damaged or could not be opened.") from exc

    blocks: List[str] = []
    for child in document.element.body.iterchildren():
        if child.tag.endswith("}p"):
            paragraph = Paragraph(child, document)
            if paragraph.text.strip():
                blocks.append(paragraph.text.strip())
        elif child.tag.endswith("}tbl"):
            table = Table(child, document)
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    blocks.append(" | ".join(cells))

    for section in document.sections:
        for paragraph in list(section.header.paragraphs) + list(section.footer.paragraphs):
            if paragraph.text.strip():
                blocks.insert(0, paragraph.text.strip())

    return "\n".join(blocks), {"file_type": "DOCX", "page_count": None, "single_page_a4": False}


def extract_resume_text(filename: str, content: bytes) -> Tuple[str, Dict[str, Any]]:
    if not content:
        raise ResumeImportError("The uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ResumeImportError("The file is larger than the 10 MB upload limit.")

    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension == "pdf":
        if b"%PDF-" not in content[:1024]:
            raise ResumeImportError("The file extension is PDF, but the file is not a valid PDF.")
        text, metadata = _extract_pdf(content)
    elif extension == "docx":
        if not content.startswith(b"PK"):
            raise ResumeImportError("The file extension is DOCX, but the file is not a valid Word document.")
        text, metadata = _extract_docx(content)
    else:
        raise ResumeImportError("Unsupported file format. Upload a PDF or DOCX resume.")

    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > MAX_EXTRACTED_CHARACTERS:
        raise ResumeImportError("The extracted resume text is too long to analyze safely.")
    if not text.strip():
        raise ResumeImportError(
            "No selectable text was found. This may be a scanned resume; scanned-image OCR is not available in local analysis."
        )
    return text, metadata


def classify_resume(text: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    _, sections, section_order, headings = _extract_sections(text)
    metadata = metadata or {}

    strict_hits = [section for section in section_order if section in {
        "summary", "education", "projects", "experience", "achievements",
    }]
    exact_strict_hits = [heading for heading in headings if heading in STRICT_HEADINGS]
    expected_order = ["summary", "education", "projects", "experience", "achievements"]
    positions = [expected_order.index(section) for section in strict_hits]
    ordered_pairs = sum(
        1 for left, right in zip(positions, positions[1:]) if left < right
    )
    order_score = ordered_pairs / max(1, len(positions) - 1)

    strict_match = (
        len(set(strict_hits)) >= 4
        and len(set(exact_strict_hits)) >= 3
        and order_score >= 0.75
    )
    if strict_match:
        layout_match = bool(metadata.get("single_page_a4"))
        confidence = 0.88 if layout_match and len(set(exact_strict_hits)) >= 4 else 0.72
        return {
            "category": "strict",
            "confidence": confidence,
            "needs_confirmation": confidence < 0.78,
            "signals": list(dict.fromkeys(exact_strict_hits)),
            "detected_sections": list(dict.fromkeys(section_order)),
        }

    technical_matches = [
        pattern for pattern in TECHNICAL_SIGNALS if re.search(pattern, text, re.IGNORECASE)
    ]
    non_technical_matches = [
        pattern for pattern in NON_TECHNICAL_SIGNALS if re.search(pattern, text, re.IGNORECASE)
    ]
    technical_score = len(technical_matches)
    non_technical_score = len(non_technical_matches)
    if technical_score == non_technical_score:
        category = None
        confidence = 0.0 if technical_score == 0 else 0.45
        signals: List[str] = []
        needs_confirmation = True
    else:
        category = "technical" if technical_score > non_technical_score else "non_technical"
        winner = max(technical_score, non_technical_score)
        margin = abs(technical_score - non_technical_score)
        confidence = min(0.94, 0.52 + min(winner, 6) * 0.04 + min(margin, 5) * 0.045)
        needs_confirmation = confidence < 0.78 or margin < 2
        matches = technical_matches if category == "technical" else non_technical_matches
        signals = [
            pattern.replace(r"\b", "")
            .replace(r"\s+", " ")
            .replace("(?:", "")
            .replace(")", "")
            .replace("|", "/")
            for pattern in matches[:8]
        ]

    return {
        "category": category,
        "confidence": round(confidence, 2),
        "needs_confirmation": needs_confirmation,
        "signals": signals,
        "detected_sections": list(dict.fromkeys(section_order)),
    }


def _section_text(sections: Dict[str, List[str]], name: str) -> str:
    lines = [line.strip() for line in sections.get(name, []) if line.strip()]
    return "\n".join(lines)


def _labeled_value(lines: List[str], labels: str) -> Tuple[str, Optional[int]]:
    pattern = re.compile(rf"^\s*(?:{labels})\s*[:\-–]\s*(.+?)\s*$", re.IGNORECASE)
    for index, line in enumerate(lines):
        match = pattern.match(line.strip())
        if match:
            return match.group(1).strip(), index
    return "", None


def _strip_bullet(line: str) -> str:
    return re.sub(r"^\s*(?:[•●▪◦‣*-]\s*)+", "", line).strip()


def _date_values(lines: List[str]) -> Tuple[str, str, str]:
    for line in lines:
        match = DATE_RANGE_RE.search(line)
        if match:
            value = match.group(0).strip()
            parts = re.split(r"\s*(?:-|–|—|to)\s*", value, maxsplit=1, flags=re.IGNORECASE)
            return value, parts[0].strip(), parts[1].strip() if len(parts) > 1 else ""
    return "", "", ""


def _remove_date_text(line: str) -> str:
    return DATE_RANGE_RE.sub("", line).strip(" |,–—-")


def _entry_blocks(lines: List[str]) -> List[List[str]]:
    blocks: List[List[str]] = []
    current: List[str] = []
    for line in lines:
        if not line.strip():
            if current:
                blocks.append(current)
                current = []
        else:
            current.append(line.strip())
    if current:
        blocks.append(current)

    if len(blocks) == 1:
        lines_with_dates = [line for line in blocks[0] if DATE_RANGE_RE.search(line)]
        if len(lines_with_dates) > 1:
            split_blocks: List[List[str]] = []
            active: List[str] = []
            has_date = False
            for line in blocks[0]:
                if DATE_RANGE_RE.search(line) and has_date and active:
                    split_blocks.append(active)
                    active = []
                    has_date = False
                active.append(line)
                has_date = has_date or bool(DATE_RANGE_RE.search(line))
            if active:
                split_blocks.append(active)
            return split_blocks
    return blocks


def _nonempty_lines(lines: List[str], excluded: set) -> List[str]:
    return [_strip_bullet(line) for index, line in enumerate(lines) if index not in excluded and line.strip()]


def _education_entries(lines: List[str]) -> List[Dict[str, str]]:
    entries = []
    for block in _entry_blocks(lines):
        institution, institution_index = _labeled_value(
            block, r"institution|university|school|college"
        )
        degree, degree_index = _labeled_value(block, r"degree|program|qualification")
        location, location_index = _labeled_value(block, r"location|city")
        date_range, _, _ = _date_values(block)
        gpa = ""
        gpa_index = None
        for index, line in enumerate(block):
            match = re.search(r"\b(?:GPA|CGPA|grade|score|percentage|marks)\s*[:\-]?\s*(.+)$", line, re.I)
            if match:
                gpa, gpa_index = match.group(1).strip(), index
                break

        excluded = {
            index for index in (
                institution_index, degree_index, location_index, gpa_index
            ) if index is not None
        }
        remaining = _nonempty_lines(block, excluded)
        if date_range:
            remaining = [cleaned for line in remaining if (cleaned := _remove_date_text(line))]

        if not degree:
            for index, line in enumerate(remaining):
                if re.search(r"\b(bachelor|master|ph\.?d|b\.?tech|m\.?tech|b\.?sc|m\.?sc|mba|diploma|degree|class\s+(?:x|xi|xii))\b", line, re.I):
                    degree = line
                    remaining.pop(index)
                    break
        if not institution and remaining:
            institution = remaining.pop(0)

        highlights = "\n".join(remaining)
        if not any((institution, degree, date_range, highlights, location, gpa)):
            continue
        entries.append({
            "institution": institution,
            "location": location,
            "degree": degree,
            "grad_date": date_range,
            "gpa": gpa,
            "highlights": highlights,
        })
    return entries


def _experience_entries(lines: List[str]) -> List[Dict[str, str]]:
    entries = []
    for block in _entry_blocks(lines):
        company, company_index = _labeled_value(block, r"company|employer|organization|organisation")
        role, role_index = _labeled_value(block, r"role|title|position|job title")
        location, location_index = _labeled_value(block, r"location|city")
        date_range, start_date, end_date = _date_values(block)

        if not role:
            for index, line in enumerate(block):
                clean = _remove_date_text(_strip_bullet(line))
                if clean and not re.match(
                    r"^(?:company|employer|organization|organisation|location)\s*:",
                    clean, re.I,
                ):
                    role, role_index = clean, index
                    break

        if not company and role:
            role_without_dates = DATE_RANGE_RE.sub("", role).strip(" |,–—-")
            match = re.match(r"(.+?)\s+at\s+([^|,]+)", role_without_dates, re.I)
            if match:
                role, company = match.group(1).strip(), match.group(2).strip()

        excluded = {
            index for index in (company_index, role_index, location_index)
            if index is not None
        }
        remaining = _nonempty_lines(block, excluded)
        remaining = [cleaned for line in remaining if (cleaned := _remove_date_text(line))]
        if not any((company, role, location, date_range, remaining)):
            continue

        entries.append({
            "company": company,
            "role": role,
            "location": location,
            "start_date": start_date,
            "end_date": end_date,
            "bullets": remaining,
            "bullet_1": remaining[0] if remaining else "",
            "bullet_2": remaining[1] if len(remaining) > 1 else "",
            "bullet_3": remaining[2] if len(remaining) > 2 else "",
        })
    return entries


def _project_entries(lines: List[str]) -> List[Dict[str, str]]:
    entries = []
    for block in _entry_blocks(lines):
        title, title_index = _labeled_value(block, r"project|project title|publication|research")
        organization, organization_index = _labeled_value(
            block, r"organization|organisation|institution|client"
        )
        stack, stack_index = _labeled_value(
            block, r"technologies|technology|tech stack|tools|platform"
        )
        if not title:
            for index, line in enumerate(block):
                clean = _remove_date_text(_strip_bullet(line))
                if clean:
                    title, title_index = clean, index
                    break

        date_range, start_date, end_date = _date_values(block)
        links = re.findall(r"(?:(?:https?://)?(?:www\.)?linkedin\.com/[^\s,|]+|(?:https?://)?(?:www\.)?[A-Za-z0-9.-]+\.[A-Za-z]{2,}/[^\s,|]+)", "\n".join(block), re.I)
        link = next((value for value in links if "linkedin.com" not in value.lower()), "")
        excluded = {
            index for index in (title_index, organization_index, stack_index)
            if index is not None
        }
        remaining = _nonempty_lines(block, excluded)
        remaining = [cleaned for line in remaining if (cleaned := _remove_date_text(line))]
        if link:
            remaining = [line for line in remaining if link not in line]
        if not any((title, organization, stack, date_range, remaining)):
            continue

        entries.append({
            "title": title,
            "tech_stack": stack,
            "role_or_org": organization,
            "date_range": date_range,
            "start_date": start_date,
            "end_date": end_date,
            "link": link,
            "bullets": remaining,
            "bullet_1": remaining[0] if remaining else "",
            "bullet_2": remaining[1] if len(remaining) > 1 else "",
        })
    return entries


def _contact_info(text: str, header_lines: List[str]) -> Dict[str, str]:
    email_match = re.search(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", text, re.I)
    email = email_match.group(0) if email_match else ""

    phone = ""
    for line in text.splitlines():
        for match in re.finditer(r"(?<!\w)\+?\d[\d\s().-]{5,}\d(?!\w)", line):
            candidate = match.group(0).strip()
            digits = re.sub(r"\D", "", candidate)
            if 7 <= len(digits) <= 15 and not re.fullmatch(r"(?:19|20)\d{2}\s*[-–]\s*(?:19|20)\d{2}", candidate):
                phone = candidate
                break
        if phone:
            break

    urls = re.findall(
        r"(?:(?:https?://)?(?:www\.)?linkedin\.com/[^\s,|]+|https?://[^\s,|]+|www\.[^\s,|]+)",
        text,
        re.I,
    )
    linkedin = next((url.rstrip(").,;") for url in urls if "linkedin.com" in url.lower()), "")
    portfolio = next((url.rstrip(").,;") for url in urls if "linkedin.com" not in url.lower()), "")

    name = ""
    for line in header_lines:
        labeled_name = re.match(r"^\s*(?:full name|name)\s*[:\-]\s*(.+)$", line, re.I)
        candidates = [labeled_name.group(1).strip()] if labeled_name else re.split(r"[|•·]", line)
        for candidate in candidates:
            candidate = candidate.strip()
            if not candidate or "@" in candidate or re.search(r"\d|https?://|www\.", candidate, re.I):
                continue
            if "," in candidate or len(candidate) > 60:
                continue
            if re.fullmatch(r"[^\W\d_][\w.'’-]*(?:\s+[^\W\d_][\w.'’-]*){1,3}", candidate, re.UNICODE):
                if candidate.lower() not in {"resume", "curriculum vitae", "professional resume"}:
                    name = candidate
                    break
        if name:
            break

    location = ""
    for line in header_lines:
        match = re.match(r"^\s*(?:location|address|based in|city)\s*[:\-]\s*(.+)$", line, re.I)
        if match:
            location = match.group(1).strip()
            break

    name_parts = name.split(maxsplit=1)
    return {
        "first_name": name_parts[0] if name_parts else "",
        "last_name": name_parts[1] if len(name_parts) > 1 else "",
        "email": email,
        "phone": phone,
        "city_state": location,
        "linkedin": linkedin,
        "portfolio": portfolio,
    }


def _skills_data(sections: Dict[str, List[str]]) -> Dict[str, str]:
    skills_lines = sections.get("skills", [])
    skill_values = {"languages": "", "frameworks": "", "tools_cloud": "", "concepts": ""}
    unlabelled = []
    for line in skills_lines:
        value, _ = _labeled_value([line], r"programming languages|languages")
        if value:
            skill_values["languages"] = value
            continue
        value, _ = _labeled_value(
            [line], r"frameworks?(?:\s*(?:and|&)\s*libraries)?|technical skills|platforms"
        )
        if value:
            skill_values["frameworks"] = value
            continue
        value, _ = _labeled_value([line], r"tools|software|technologies")
        if value:
            skill_values["tools_cloud"] = value
            continue
        value, _ = _labeled_value([line], r"soft skills|core competencies|competencies")
        if value:
            skill_values["concepts"] = value
            continue
        unlabelled.append(_strip_bullet(line))

    if unlabelled:
        skill_values["concepts"] = "\n".join(
            value for value in (skill_values["concepts"], *unlabelled) if value
        )
    language_details = [
        _strip_bullet(line)
        for line in sections.get("languages", [])
        if line.strip()
    ]
    skill_values["languages"] = "\n".join(dict.fromkeys(
        value for value in (skill_values["languages"], *language_details) if value
    ))
    return skill_values


def _count_nonempty(value: Any) -> int:
    if isinstance(value, dict):
        return sum(_count_nonempty(item) for item in value.values())
    if isinstance(value, list):
        return sum(_count_nonempty(item) for item in value)
    return int(isinstance(value, str) and bool(value.strip()))


def map_resume_information(text: str) -> Dict[str, Any]:
    header_lines, sections, _, _ = _extract_sections(text)
    personal = _contact_info(text, header_lines)
    summary_parts = [
        _section_text(sections, name)
        for name in ("summary",)
        if _section_text(sections, name)
    ]
    skills = _skills_data(sections)
    education = _education_entries(sections.get("education", []))
    projects = _project_entries(sections.get("projects", []))
    experience = _experience_entries(sections.get("experience", []))
    certifications = _section_text(sections, "certifications")
    achievements = _section_text(sections, "achievements")
    publications = _section_text(sections, "publications")
    languages = _section_text(sections, "languages")
    additional = _section_text(sections, "additional")

    extra_sections = [value for value in (achievements, publications, additional) if value]
    custom_section: Dict[str, Any] = {"title": "", "subhead_1": {}, "subhead_2": {}}
    if extra_sections:
        custom_section = {
            "title": "Additional Information",
            "subhead_1": {
                "title": "Achievements, Awards & Publications",
                "subtitle_or_date": "",
                "bullet_1": "\n".join(value for value in (achievements, publications) if value),
                "bullet_2": "",
            },
            "subhead_2": {
                "title": "Languages & Other Information",
                "subtitle_or_date": "",
                "bullet_1": "\n".join(value for value in (languages, additional) if value),
                "bullet_2": "",
            },
        }

    first_name = personal["first_name"]
    last_name = personal["last_name"]
    flexible_data = {
        "personal": personal,
        "summary": "\n".join(summary_parts),
        "skills": skills,
        "education": education,
        "projects": projects,
        "experience": experience,
        "certifications": certifications,
        "custom_section": custom_section,
    }

    standard_data = {
        "personal_info": {
            "first_name": first_name,
            "second_name": last_name,
            "city_country": personal["city_state"],
            "linkedin_url": personal["linkedin"],
            "phone": personal["phone"],
            "email": personal["email"],
        },
        "professional_summary": {
            "summary": flexible_data["summary"],
            "skills": "\n".join(value for value in skills.values() if value),
        },
        "education": [
            {
                "university": entry["institution"],
                "city_country": entry["location"],
                "program": entry["degree"],
                "gpa": entry["gpa"],
                "graduation_date": entry["grad_date"],
                "relevant_courses": entry["highlights"],
            }
            for entry in education
        ],
        "research_projects": [
            {
                "title": entry["title"],
                "organization": entry["role_or_org"],
                "additional_info": entry["tech_stack"],
                "start_date": entry["start_date"],
                "end_date": entry["end_date"],
                "bullets": entry["bullets"],
                "bullet_1": entry["bullet_1"],
                "bullet_2": entry["bullet_2"],
            }
            for entry in projects
        ],
        "professional_experience": [
            {
                "company": entry["company"],
                "domain": entry["location"],
                "role": entry["role"],
                "start_date": entry["start_date"],
                "end_date": entry["end_date"],
                "bullets": entry["bullets"],
            }
            for entry in experience
        ],
        "achievements_leadership": {
            "awards": achievements,
            "leadership_1": publications,
            "leadership_2": "",
            "achievement": certifications,
            "community_1": "",
            "community_2": additional,
            "interests": "",
        },
    }

    if not education:
        standard_data["education"] = []
    if not projects:
        standard_data["research_projects"] = []
    if not experience:
        standard_data["professional_experience"] = []

    available_fields = []
    for label, value in (
        ("Name", " ".join((first_name, last_name)).strip()),
        ("Email", personal["email"]),
        ("Phone", personal["phone"]),
        ("Summary", flexible_data["summary"]),
        ("Education", education),
        ("Experience / internships", experience),
        ("Skills", skills),
        ("Projects / research", projects),
        ("Certifications", certifications),
        ("Achievements / publications / languages", extra_sections),
    ):
        if _count_nonempty(value):
            available_fields.append(label)

    warnings = ["Local extraction is best-effort. Review the generated resume against your original before downloading."]
    if not personal["first_name"]:
        warnings.append("A name could not be identified confidently; the name field was left blank.")
    if not personal["email"]:
        warnings.append("No email address was found; the email field was left blank.")
    if not summary_parts:
        warnings.append("No summary or career objective section was found.")
    if not education:
        warnings.append("No education section was detected.")

    return {
        "data_by_category": {
            "strict": standard_data,
            "technical": flexible_data,
            "non_technical": flexible_data,
        },
        "available_fields": available_fields,
        "warnings": warnings,
        "detected_sections": list(dict.fromkeys(
            section for section, lines in sections.items() if any(line.strip() for line in lines)
        )),
    }


def analyze_resume(filename: str, content: bytes) -> Dict[str, Any]:
    text, metadata = extract_resume_text(filename, content)
    classification = classify_resume(text, metadata)
    mapped = map_resume_information(text)
    return {
        **classification,
        **mapped,
        "file_type": metadata["file_type"],
        "page_count": metadata["page_count"],
        "analysis_method": "local_rules",
    }

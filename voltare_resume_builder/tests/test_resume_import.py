import io

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient

from backend import api_server
from backend.flexible_renderer import render_flexible_html
from backend.resume_renderer import render_resume_html
from backend.resume_import import (
    ResumeImportError,
    analyze_resume,
    classify_resume,
    extract_resume_text,
    map_resume_information,
)

client = TestClient(api_server.app)


TECHNICAL_RESUME = """Morgan Lee
morgan.lee@example.com
+1 415 555 0134
PROFESSIONAL SUMMARY
Software engineer with experience in Python, cloud computing, and API development.
EDUCATION
Bachelor of Science in Computer Science
Example University | 2024
TECHNICAL SKILLS
Programming Languages: Python, Java
Tools: Docker, AWS
PROJECTS
Inventory API | Jan 2023 - Mar 2023
• Built an API for inventory reporting.
EXPERIENCE
Software Engineer at Example Labs | 2022 - Present
• Developed internal reporting tools.
"""


def _make_pdf(text):
    document = fitz.open()
    page = document.new_page(width=595.28, height=841.89)
    page.insert_text((50, 50), text)
    data = document.tobytes()
    document.close()
    return data


def test_local_analysis_classifies_from_resume_content_and_extracts_fields():
    result = analyze_resume("unrelated-name.pdf", _make_pdf(TECHNICAL_RESUME))

    assert result["category"] == "technical"
    assert result["needs_confirmation"] is False
    data = result["data_by_category"]["technical"]
    assert data["personal"]["first_name"] == "Morgan"
    assert data["personal"]["last_name"] == "Lee"
    assert data["personal"]["email"] == "morgan.lee@example.com"
    assert data["education"][0]["degree"] == "Bachelor of Science in Computer Science"
    assert data["education"][0]["institution"] == "Example University"
    assert data["projects"][0]["title"] == "Inventory API"
    assert data["experience"][0]["company"] == "Example Labs"


def test_strict_classification_uses_section_structure_and_page_layout():
    strict_resume = """Taylor Example
PROFESSIONAL SUMMARY
Experienced professional.
EDUCATION
Example University
RESEARCH/PROJECT EXPERIENCE
Research project
PROFESSIONAL EXPERIENCE
Example role
ACHIEVEMENT AND LEADERSHIP
Community leadership
"""

    result = classify_resume(
        strict_resume,
        {"file_type": "PDF", "page_count": 1, "single_page_a4": True},
    )

    assert result["category"] == "strict"
    assert result["confidence"] >= 0.78
    assert result["needs_confirmation"] is False


def test_uncertain_classification_requires_confirmation():
    result = classify_resume("Jordan Lee\nExperienced professional with strong communication skills.")

    assert result["category"] is None
    assert result["needs_confirmation"] is True


def test_missing_information_stays_empty_instead_of_being_invented():
    result = map_resume_information("Alex Doe\nSKILLS\nPython\n")
    data = result["data_by_category"]["technical"]

    assert data["personal"]["first_name"] == "Alex"
    assert data["personal"]["email"] == ""
    assert data["personal"]["phone"] == ""
    assert data["summary"] == ""


def test_import_maps_all_resume_sections_and_preserves_every_experience_and_project_bullet():
    text = """Sam Example
sam@example.com
    +1 415 555 0134
CAREER OBJECTIVE: Experienced engineer seeking a new opportunity.
    EDUCATION
    Institution: Example University
    Degree: Bachelor of Science in Engineering
    2020 - 2024
EXPERIENCE
Company: Example Labs
Role: Software Engineer
2020 - Present
- Built the reporting platform.
- Improved service reliability.
- Mentored three engineers.
- Documented deployment procedures.
PROJECT EXPERIENCE
Project: Inventory API
Technologies: Python, FastAPI
- Designed the API.
- Added automated tests.
- Improved query performance.
TECHNICAL SKILLS
Programming Languages: Python, Java
Frameworks & Libraries: FastAPI, React
CERTIFICATIONS & LICENSES
Cloud Practitioner, 2024
AWARDS & ACHIEVEMENTS
Engineering Excellence Award, 2023
PUBLICATIONS
Reliable Services in Practice, 2022
LANGUAGES
English, Spanish
"""

    result = map_resume_information(text)
    data = result["data_by_category"]["technical"]

    assert data["summary"] == "Experienced engineer seeking a new opportunity."
    assert data["skills"]["languages"] == "Python, Java\nEnglish, Spanish"
    assert data["skills"]["frameworks"] == "FastAPI, React"
    assert data["certifications"] == "Cloud Practitioner, 2024"
    assert len(data["experience"][0]["bullets"]) == 4
    assert data["experience"][0]["bullets"][-1] == "Documented deployment procedures."
    assert len(data["projects"][0]["bullets"]) == 3
    assert data["projects"][0]["bullets"][-1] == "Improved query performance."
    assert "Engineering Excellence Award, 2023" in data["custom_section"]["subhead_1"]["bullet_1"]
    assert "Reliable Services in Practice, 2022" in data["custom_section"]["subhead_1"]["bullet_1"]
    assert {
        "Name",
        "Email",
        "Phone",
        "Summary",
        "Education",
        "Experience / internships",
        "Skills",
        "Projects / research",
        "Certifications",
        "Achievements / publications / languages",
    }.issubset(result["available_fields"])
    flexible_html = render_flexible_html(data)
    strict_html = render_resume_html(result["data_by_category"]["strict"])
    for detail in (
        "Documented deployment procedures.",
        "Improved query performance.",
        "Cloud Practitioner, 2024",
    ):
        assert detail in flexible_html
        assert detail in strict_html


def test_docx_text_is_extracted_and_upload_extension_is_checked():
    document = Document()
    document.add_paragraph("Casey Example")
    document.add_paragraph("casey@example.com")
    document.add_paragraph("Marketing Manager")
    buffer = io.BytesIO()
    document.save(buffer)

    text, metadata = extract_resume_text("resume.docx", buffer.getvalue())

    assert "Casey Example" in text
    assert metadata["file_type"] == "DOCX"
    with pytest.raises(ResumeImportError, match="Unsupported file format"):
        extract_resume_text("resume.txt", b"not a resume")


def test_scanned_or_empty_pdf_returns_a_clear_local_ocr_error():
    document = fitz.open()
    document.new_page()
    data = document.tobytes()
    document.close()

    with pytest.raises(ResumeImportError, match="No selectable text"):
        extract_resume_text("scan.pdf", data)


def test_analyze_endpoint_returns_local_classification_and_template_preview():
    response = client.post(
        "/api/resume-import/analyze",
        files={"file": ("unrelated-name.pdf", _make_pdf(TECHNICAL_RESUME), "application/pdf")},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["category"] == "technical"
    assert result["analysis_method"] == "local_rules"
    assert result["preview_html"]
    assert "Morgan" in result["preview_html"]


def test_analyze_endpoint_rejects_unsupported_uploads():
    response = client.post(
        "/api/resume-import/analyze",
        files={"file": ("resume.txt", b"resume text", "text/plain")},
    )

    assert response.status_code == 400
    assert "PDF or DOCX" in response.json()["detail"]


def test_pdf_download_returns_file_directly_without_a_download_url(monkeypatch):
    def fake_generate_pdf(html, output_path):
        document = fitz.open()
        page = document.new_page()
        page.insert_text((50, 50), "Generated resume")
        document.save(output_path)
        document.close()
        return output_path

    monkeypatch.setattr(api_server, "generate_pdf_sync", fake_generate_pdf)
    response = client.post(
        "/api/resume-import/download",
        json={
            "category": "technical",
            "data": {
                "personal": {
                    "first_name": "Morgan",
                    "last_name": "Lee",
                }
            },
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["x-resume-page-count"] == "1"
    assert "Resume_Morgan_Lee.pdf" in response.headers["content-disposition"]


def test_pdf_download_explains_when_playwright_chromium_is_missing(monkeypatch):
    def fail_generation(html, output_path):
        raise RuntimeError(
            "PDF generation failed (Error): BrowserType.launch: Executable doesn't exist"
        )

    monkeypatch.setattr(api_server, "generate_pdf_sync", fail_generation)
    response = client.post(
        "/api/resume-import/download",
        json={"category": "technical", "data": {"personal": {}}},
    )

    assert response.status_code == 503
    assert "python -m playwright install chromium" in response.json()["detail"]

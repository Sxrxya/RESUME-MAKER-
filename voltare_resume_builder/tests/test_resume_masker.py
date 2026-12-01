import io
import logging
import os
import re
import sys

import fitz
import pytest
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Pt
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend import api_server
from backend.resume_masker import (
    PDFProcessingError,
    _find_pdf_text_rects,
    mask_docx,
    mask_pdf,
    mask_text_content,
    normalize_pdf,
)

REDIRECT_URL = "https://www.voltare.in/"


def _admin_auth_headers(client):
    username, password, _ = api_server.ADMIN_CREDENTIALS["akashvoltare"]
    response = client.post(
        "/api/admin/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def _create_pdf(text):
    document = fitz.open()
    page = document.new_page(width=1000, height=300)
    page.insert_text((72, 72), text)
    content = document.tobytes()
    document.close()
    return content


def _insert_pdf_link(page, label, target, y):
    page.insert_text((72, y), label)
    page.insert_link({
        "kind": fitz.LINK_URI,
        "from": page.search_for(label)[0],
        "uri": target,
    })


def _add_hyperlink(paragraph, text, target):
    relationship_id = paragraph.part.relate_to(
        target, RT.HYPERLINK, is_external=True
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)
    run = OxmlElement("w:r")
    text_node = OxmlElement("w:t")
    text_node.text = text
    run.append(text_node)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def test_pdf_masks_phone_email_and_profile_urls():
    original = (
        "Education: 2021-2025, 2021 2025, 2018.2020, 2018 - 2020  "
        "Email: alex@example.com  Phone: +1 415 555 2671  "
        "LinkedIn: linkedin.com/in/alex-smith  GitHub: github.com/alexsmith"
    )

    masked_bytes, stats = mask_pdf(_create_pdf(original))
    document = fitz.open(stream=masked_bytes, filetype="pdf")
    masked_text = document[0].get_text()
    document.close()

    assert "alex@example.com" not in masked_text
    assert masked_text.count("XXXX") == 4
    assert "+1 415 555 2671" not in masked_text
    assert "2021-2025" in masked_text
    assert "2021 2025" in masked_text
    assert "2018.2020" in masked_text
    assert "2018 - 2020" in masked_text
    assert "linkedin.com/in/alex-smith" not in masked_text
    assert "github.com/alexsmith" not in masked_text
    assert stats["emails"] == 1
    assert stats["linkedin_profiles"] == 1
    assert stats["github_profiles"] == 1
    assert stats["phone_numbers"] == 1


def test_pdf_masks_use_fixed_ten_point_font_size():
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "alex@example.com", fontsize=7)
    page.insert_text((72, 110), "+1 415 555 2671", fontsize=18)
    source_bytes = document.tobytes()
    document.close()

    masked_bytes, _ = mask_pdf(source_bytes)
    masked_document = fitz.open(stream=masked_bytes, filetype="pdf")
    mask_spans = [
        span
        for block in masked_document[0].get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line.get("spans", [])
        if span["text"] == "XXXX"
    ]

    assert len(mask_spans) == 2
    assert all(abs(span["size"] - 10) < 0.01 for span in mask_spans)
    masked_document.close()


def test_pdf_with_broken_startxref_is_repaired_and_page_count_preserved():
    document = fitz.open()
    page = document.new_page(width=1000, height=300)
    page.insert_text((72, 72), "alex@example.com")
    document.new_page(width=1000, height=300)
    original_bytes = document.tobytes()
    document.close()

    startxref = list(re.finditer(rb"startxref\s+(\d+)", original_bytes))[-1]
    broken_pdf = (
        original_bytes[:startxref.start(1)]
        + b"99999999"
        + original_bytes[startxref.end(1):]
    )

    masked_bytes, stats = mask_pdf(broken_pdf)
    output = fitz.open(stream=masked_bytes, filetype="pdf")
    assert output.page_count == 2
    assert "alex@example.com" not in output[0].get_text()
    assert "XXXX" in output[0].get_text()
    assert stats["emails"] == 1
    output.close()


def test_password_protected_pdf_has_a_clear_error():
    document = fitz.open()
    document.new_page()
    encrypted_bytes = document.tobytes(
        encryption=fitz.PDF_ENCRYPT_AES_256,
        owner_pw="owner-password",
        user_pw="user-password",
    )
    document.close()

    with pytest.raises(PDFProcessingError, match="password-protected"):
        mask_pdf(encrypted_bytes)


def test_unrecoverable_pdf_has_a_clear_error():
    with pytest.raises(PDFProcessingError) as error:
        normalize_pdf(b"this is not a PDF")
    assert "could not be repaired" in error.value.user_message


def test_pdf_api_returns_safe_error_and_logs_traceback(caplog):
    client = TestClient(api_server.app)
    with caplog.at_level(logging.ERROR):
        response = client.post(
            "/api/admin/mask-resumes",
            files={"files": ("invalid.pdf", b"this is not a PDF", "application/pdf")},
            headers=_admin_auth_headers(client),
        )

    result = response.json()["results"][0]
    assert response.status_code == 200
    assert result["status"] == "error"
    assert "could not be repaired" in result["error"]
    assert "PyMuPDF" not in result["error"]
    assert "Traceback (most recent call last)" in caplog.text
    assert "PyMuPDF normalization failed" in caplog.text


def test_pdf_span_fallback_locates_profile_url():
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "linkedin.com/in/", fontname="helv")
    x = 72 + fitz.get_text_length("linkedin.com/in/", fontname="helv")
    page.insert_text((x, 72), "alex-smith", fontname="hebo")

    rects = _find_pdf_text_rects(page, "linkedin.com/in/alex-smith")
    document.close()

    assert len(rects) == 1
    assert rects[0].width > 0


def test_pdf_redirects_all_external_links_including_pages_without_pii():
    document = fitz.open()
    link_only_page = document.new_page(width=1000, height=300)
    _insert_pdf_link(link_only_page, "Portfolio", "https://portfolio.example/", 72)
    contact_page = document.new_page(width=1000, height=300)
    contact_page.insert_text((72, 72), "alex@example.com")
    _insert_pdf_link(
        contact_page,
        "linkedin.com/in/alex",
        "https://linkedin.example/alex",
        100,
    )
    source_bytes = document.tobytes()
    document.close()

    masked_bytes, _ = mask_pdf(source_bytes)
    original = fitz.open(stream=source_bytes, filetype="pdf")
    masked = fitz.open(stream=masked_bytes, filetype="pdf")
    original_uris = [
        link["uri"]
        for page in original
        for link in page.get_links()
    ]
    masked_uris = [
        link["uri"]
        for page in masked
        for link in page.get_links()
    ]

    assert original_uris == [
        "https://portfolio.example/",
        "https://linkedin.example/alex",
    ]
    assert masked_uris == [REDIRECT_URL, REDIRECT_URL]
    assert "Portfolio" in masked[0].get_text()
    assert "XXXX" in masked[1].get_text()
    original.close()
    masked.close()


def test_linkedin_and_github_shorthand_use_fixed_four_character_masks():
    original = "Linkedin/Akashkumarsingh.o|Github/Ak26creator"

    masked, stats = mask_text_content(original)

    linkedin, github = masked.split("|")
    assert linkedin == "XXXX"
    assert github == "XXXX"
    assert stats["linkedin_profiles"] == 1
    assert stats["github_profiles"] == 1


def test_year_ranges_are_not_masked_as_phone_numbers():
    original = (
        "Education: 2021-2025, 2021 2025, 2018.2020, 2018 - 2020 "
        "| Phone: +1 415 555 2671"
    )

    masked, stats = mask_text_content(original)

    assert "2021-2025" in masked
    assert "2021 2025" in masked
    assert "2018.2020" in masked
    assert "2018 - 2020" in masked
    assert "+1 415 555 2671" not in masked
    assert stats["phone_numbers"] == 1


def test_docx_masks_visible_urls_and_hyperlink_targets():
    document = Document()
    paragraph = document.add_paragraph()
    paragraph.add_run(
        "Education: 2021-2025, 2021 2025, 2018.2020, 2018 - 2020  "
        "Email: alex@example.com  Phone: +1 415 555 2671  "
    )
    paragraph.add_run("LinkedIn: linkedin.com/in/")
    paragraph.add_run("alex-smith  GitHub: github.com/alexsmith")
    _add_hyperlink(
        paragraph,
        "https://linkedin.com/in/alex-smith",
        "https://linkedin.com/in/alex-smith",
    )
    paragraph.add_run(" ")
    _add_hyperlink(paragraph, "Portfolio", "https://portfolio.example/profile")
    source = io.BytesIO()
    document.save(source)

    masked_bytes, stats = mask_docx(source.getvalue())
    masked_document = Document(io.BytesIO(masked_bytes))
    text = "".join(
        node.text or ""
        for paragraph in masked_document.paragraphs
        for node in paragraph._p.iter(qn("w:t"))
    )
    link_targets = [
        relationship.target_ref
        for relationship in masked_document.part.rels.values()
        if relationship.reltype == RT.HYPERLINK
    ]
    original_document = Document(io.BytesIO(source.getvalue()))
    original_link_targets = [
        relationship.target_ref
        for relationship in original_document.part.rels.values()
        if relationship.reltype == RT.HYPERLINK
    ]

    assert "alex@example.com" not in text
    assert "2021-2025" in text
    assert "2021 2025" in text
    assert "2018.2020" in text
    assert "2018 - 2020" in text
    assert "linkedin.com/in/alex-smith" not in text
    assert "github.com/alexsmith" not in text
    assert "Portfolio" in text
    assert text.count("XXXX") >= 4
    assert link_targets == [REDIRECT_URL, REDIRECT_URL]
    assert original_link_targets == [
        "https://linkedin.com/in/alex-smith",
        "https://portfolio.example/profile",
    ]
    assert stats["emails"] == 1
    assert stats["linkedin_profiles"] >= 1
    assert stats["github_profiles"] == 1
    assert stats["phone_numbers"] == 1


def test_docx_masks_use_fixed_ten_point_font_and_preserve_neighbor_size():
    document = Document()
    paragraph = document.add_paragraph()
    source_run = paragraph.add_run(
        "Email: alex@example.com ; Phone: +1 415 555 2671"
    )
    source_run.font.size = Pt(16)
    source = io.BytesIO()
    document.save(source)

    masked_bytes, _ = mask_docx(source.getvalue())
    masked_paragraph = Document(io.BytesIO(masked_bytes)).paragraphs[0]

    assert masked_paragraph.text == "Email: XXXX ; Phone: XXXX"
    mask_runs = [run for run in masked_paragraph.runs if run.text == "XXXX"]
    surrounding_runs = [run for run in masked_paragraph.runs if run.text != "XXXX"]
    assert len(mask_runs) == 2
    assert all(run.font.size == Pt(10) for run in mask_runs)
    assert all(run.font.size == Pt(16) for run in surrounding_runs)


def test_docx_redirects_hyperlinks_without_other_maskable_content():
    document = Document()
    paragraph = document.add_paragraph()
    _add_hyperlink(paragraph, "Personal website", "https://candidate.example")
    source = io.BytesIO()
    document.save(source)

    masked_bytes, stats = mask_docx(source.getvalue())
    masked_document = Document(io.BytesIO(masked_bytes))
    original_document = Document(io.BytesIO(source.getvalue()))
    masked_targets = [
        relationship.target_ref
        for relationship in masked_document.part.rels.values()
        if relationship.reltype == RT.HYPERLINK
    ]
    original_targets = [
        relationship.target_ref
        for relationship in original_document.part.rels.values()
        if relationship.reltype == RT.HYPERLINK
    ]

    assert masked_targets == [REDIRECT_URL]
    assert original_targets == ["https://candidate.example"]
    assert masked_document.paragraphs[0].text == "Personal website"
    assert stats["total_masked"] == 0


def test_admin_can_permanently_remove_processed_resume():
    original = (
        "Education: 2021-2025, 2021 2025, 2018.2020, 2018 - 2020  "
        "Email: alex@example.com  Phone: +1 415 555 2671  "
        "LinkedIn: linkedin.com/in/alex-smith  GitHub: github.com/alexsmith"
    )
    client = TestClient(api_server.app)
    headers = _admin_auth_headers(client)
    upload_response = client.post(
        "/api/admin/mask-resumes",
        files={"files": ("resume.pdf", _create_pdf(original), "application/pdf")},
        headers=headers,
    )

    assert upload_response.status_code == 200
    result = upload_response.json()["results"][0]
    assert result["status"] == "success"
    assert result["stats"]["linkedin_profiles"] == 1
    assert result["stats"]["github_profiles"] == 1

    download_response = client.get(result["download_url"], headers=headers)
    assert download_response.status_code == 200
    downloaded = fitz.open(stream=download_response.content, filetype="pdf")
    downloaded_text = downloaded[0].get_text()
    downloaded.close()
    assert "alex@example.com" not in downloaded_text
    assert "2021-2025" in downloaded_text
    assert "2021 2025" in downloaded_text
    assert "2018.2020" in downloaded_text
    assert "2018 - 2020" in downloaded_text
    assert downloaded_text.count("XXXX") == 4
    assert "+1 415 555 2671" not in downloaded_text
    assert "linkedin.com/in/alex-smith" not in downloaded_text
    assert "github.com/alexsmith" not in downloaded_text

    file_id = result["file_id"]
    stored_path = api_server.MASKED_STORE[file_id]["path"]
    delete_response = client.delete(
        f"/api/admin/masked-resumes/{file_id}",
        headers=headers,
    )

    assert delete_response.status_code == 200
    assert delete_response.json()["success"] is True
    assert not os.path.exists(stored_path)
    assert file_id not in api_server.MASKED_STORE
    assert client.get(result["download_url"], headers=headers).status_code == 404


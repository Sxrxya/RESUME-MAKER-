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
    mask_docx,
    mask_pdf,
    mask_text_content,
    normalize_pdf,
)

REDIRECT_URL = "https://www.voltare.in/"
PHONE_URL = "https://www.voltare.in/university"
EMAIL_URL = "mailto:connect@voltare.in"
LINKEDIN_URL = "https://www.linkedin.com/company/voltaretalent"
GITHUB_URL = "https://www.voltare.in/"
MASKS = ("+141555xxxxx", "xxxx@gmail.com", "Linxxxin", "gitxxhubxxx")


def _admin_auth_headers(client):
    username, password, _ = api_server.ADMIN_CREDENTIALS["akashvoltare"]
    response = client.post(
        "/api/admin/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def _each_mask_appears_once(text):
    return all(text.count(mask) == 1 for mask in MASKS)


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
    assert _each_mask_appears_once(masked_text)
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


def test_pdf_masks_keep_original_size_baseline_and_colour():
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "alex@example.com", fontsize=7, color=(1, 0, 0))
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
        if "xxxx" in span["text"]
    ]

    email, phone = mask_spans
    assert abs(email["size"] - 7) < 0.01
    assert email["color"] == 0xFF0000
    assert email["origin"] == pytest.approx((72, 72), abs=0.01)
    assert abs(phone["size"] - 18) < 0.01
    assert phone["origin"][1] == pytest.approx(110, abs=0.01)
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
    assert "xxxx@gmail.com" in output[0].get_text()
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


def test_pdf_masks_profile_url_split_across_fonts():
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "linkedin.com/in/", fontname="helv")
    x = 72 + fitz.get_text_length("linkedin.com/in/", fontname="helv")
    page.insert_text((x, 72), "alex-smith", fontname="hebo")

    masked_bytes, _ = mask_pdf(document.tobytes())
    document.close()

    masked = fitz.open(stream=masked_bytes, filetype="pdf")
    assert masked[0].get_text().strip() == "Linxxxin"
    masked.close()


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
    assert masked_uris == [REDIRECT_URL, LINKEDIN_URL, EMAIL_URL]
    assert "Portfolio" in masked[0].get_text()
    assert "Linxxxin" in masked[1].get_text()
    original.close()
    masked.close()


def test_linkedin_and_github_shorthand_use_their_masks():
    original = "Linkedin/Akashkumarsingh.o|Github/Ak26creator"

    masked, stats = mask_text_content(original)

    linkedin, github = masked.split("|")
    assert linkedin == "Linxxxin"
    assert github == "gitxxhubxxx"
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
    assert all(mask in text for mask in MASKS)
    assert set(link_targets) == {
        PHONE_URL, EMAIL_URL, LINKEDIN_URL, GITHUB_URL
    }
    assert original_link_targets == [
        "https://linkedin.com/in/alex-smith",
        "https://portfolio.example/profile",
    ]
    assert stats["emails"] == 1
    assert stats["linkedin_profiles"] >= 1
    assert stats["github_profiles"] == 1
    assert stats["phone_numbers"] == 1


def test_docx_masks_keep_original_font_size_and_are_clickable():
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

    assert masked_paragraph.text == "Email: xxxx@gmail.com ; Phone: +141555xxxxx"
    links = [(link.text, link.address) for link in masked_paragraph.hyperlinks]
    assert links == [("xxxx@gmail.com", EMAIL_URL), ("+141555xxxxx", PHONE_URL)]
    runs = masked_paragraph.runs + [
        run for link in masked_paragraph.hyperlinks for run in link.runs
    ]
    assert all(run.font.size == Pt(16) for run in runs)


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
    assert _each_mask_appears_once(downloaded_text)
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


@pytest.mark.parametrize("original, expected", [
    ("9876543210", "98765xxxxx"),
    ("98765 43210", "98765xxxxx"),
    ("+91 9876543210", "+9198765xxxxx"),
    ("2025\n9876543210", "2025\n98765xxxxx"),
    ("a@gmail.com", "xxxx@gmail.com"),
    ("xxxx@gmail.com", "xxxx@gmail.com"),
])
def test_mask_formats(original, expected):
    assert mask_text_content(original)[0] == expected


def test_pdf_each_plain_text_detail_links_to_its_own_destination():
    document = fitz.open()
    page = document.new_page()
    details = {
        "9876543210": ("98765xxxxx", PHONE_URL),
        "a@gmail.com": ("xxxx@gmail.com", EMAIL_URL),
        "linkedin.com/in/alex": ("Linxxxin", LINKEDIN_URL),
        "github.com/alex": ("gitxxhubxxx", GITHUB_URL),
    }
    for index, detail in enumerate(details):
        page.insert_text((72, 72 + index * 40), detail)
    masked_bytes, _ = mask_pdf(document.tobytes())

    masked = fitz.open(stream=masked_bytes, filetype="pdf")
    links = masked[0].get_links()
    assert len(links) == 4
    for label, destination in details.values():
        rect = masked[0].search_for(label)[0]
        middle = (rect.tl + rect.br) / 2
        assert [x["uri"] for x in links if x["from"].contains(middle)] == [destination]


def test_pdf_username_used_as_link_label_is_masked():
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "alexsmith wrote this")
    _insert_pdf_link(page, "alexsmith99", "https://github.com/alexsmith99", 120)
    masked_bytes, _ = mask_pdf(document.tobytes())

    masked = fitz.open(stream=masked_bytes, filetype="pdf")
    text = masked[0].get_text()
    assert "alexsmith99" not in text
    assert "gitxxhubxxx" in text
    assert "alexsmith wrote this" in text


def test_docx_masks_tables_and_field_links():
    document = Document()
    nested = document.add_table(1, 1).cell(0, 0).add_table(1, 1)
    nested.cell(0, 0).text = "9876543210"
    run = document.add_paragraph().add_run()
    for kind, value in (
        ("begin", None),
        (None, ' HYPERLINK "mailto:alex@example.com" '),
        ("separate", None),
    ):
        node = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            node.set(qn("w:fldCharType"), kind)
        else:
            node.text = value
        run._r.append(node)
    paragraph = document.paragraphs[-1]
    paragraph.add_run("alex@example.com")
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    paragraph.add_run()._r.append(end)
    source = io.BytesIO()
    document.save(source)

    masked_bytes, stats = mask_docx(source.getvalue())
    xml = Document(io.BytesIO(masked_bytes)).element.xml
    assert "alex@example.com" not in xml
    assert "98765xxxxx" in xml
    assert f'HYPERLINK "{EMAIL_URL}"' in xml.replace("&quot;", '"')
    assert stats["emails"] == stats["phone_numbers"] == 1


def test_batch_masks_every_resume_and_downloads():
    client = TestClient(api_server.app)
    headers = _admin_auth_headers(client)
    document = Document()
    document.add_paragraph("9876543210")
    docx_source = io.BytesIO()
    document.save(docx_source)
    uploads = [
        ("files", ("one.pdf", _create_pdf("9876543210"), "application/pdf")),
        ("files", ("two.pdf", _create_pdf("alex@example.com"), "application/pdf")),
        ("files", ("three.docx", docx_source.getvalue(), "application/octet-stream")),
    ]
    results = client.post(
        "/api/admin/mask-resumes", files=uploads, headers=headers
    ).json()["results"]

    assert [result["status"] for result in results] == ["success"] * 3
    for result in results:
        response = client.get(result["download_url"], headers=headers)
        assert response.status_code == 200
        assert len(response.content) == result["masked_size"]
        client.delete(f"/api/admin/masked-resumes/{result['file_id']}", headers=headers)


def test_pdf_link_kept_when_neighbouring_link_text_is_redacted():
    """Printed PDFs have unnamed links; removing one used to break the others."""
    document = fitz.open()
    page = document.new_page(width=1000)
    _insert_pdf_link(page, "alex@example.com", "mailto:alex@example.com", 72)
    _insert_pdf_link(page, "LinkedIn", "https://linkedin.com/in/alex", 100)
    _insert_pdf_link(page, "Portfolio", "https://portfolio.example/", 130)
    for link in page.get_links():
        document.xref_set_key(link["xref"], "NM", "null")

    masked_bytes, _ = mask_pdf(document.tobytes())
    masked = fitz.open(stream=masked_bytes, filetype="pdf")
    assert sorted(link["uri"] for link in masked[0].get_links()) == sorted(
        [EMAIL_URL, LINKEDIN_URL, REDIRECT_URL]
    )


LONG_LINKEDIN = "https://www.linkedin.com/in/alex-smith-712a192b5/"


def _contact_line_pdf(align):
    """A contact line written the way browsers and Word do, above a full-width rule."""
    parts = ["Lucknow, India | ", LONG_LINKEDIN, " | +919555412345 |"]
    width = fitz.get_text_length("".join(parts), fontsize=10)
    x = {"left": 40, "center": 300 - width / 2, "right": 560 - width}[align]
    document = fitz.open()
    page = document.new_page(width=600)
    page.draw_line((40, 90), (560, 90))
    page.insert_text((40, 110), "Body text")
    for part in parts:
        page.insert_text((x, 72), part, fontsize=10)
        end = x + fitz.get_text_length(part, fontsize=10)
        if part == LONG_LINKEDIN:
            page.insert_link({
                "kind": fitz.LINK_URI,
                "from": fitz.Rect(x, 62, end, 75),
                "uri": LONG_LINKEDIN,
            })
        x = end
    return document.tobytes()


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_pdf_masked_line_has_no_gaps_and_keeps_its_alignment(align):
    masked_bytes, _ = mask_pdf(_contact_line_pdf(align))
    page = fitz.open(stream=masked_bytes, filetype="pdf")[0]
    line = "Lucknow, India | Linxxxin | +9195554xxxxx |"
    assert line in page.get_text()

    words = [word for word in page.get_text("words") if word[3] < 90]
    left, right = min(word[0] for word in words), max(word[2] for word in words)
    assert right - left == pytest.approx(fitz.get_text_length(line, fontsize=10), abs=1)
    position = {"left": left - 40, "center": (left + right) / 2 - 300, "right": right - 560}
    assert position[align] == pytest.approx(0, abs=1)

    for link in page.get_links():
        label = page.get_textbox(link["from"]).strip(" |\n")
        assert (label, link["uri"]) in [
            ("Linxxxin", LINKEDIN_URL), ("+9195554xxxxx", PHONE_URL)
        ]
    assert len(page.get_links()) == 2


def test_pdf_masking_does_not_move_other_columns():
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "alexander.smith@example.com")
    page.insert_text((400, 72), "Experience")
    masked_bytes, _ = mask_pdf(document.tobytes())
    masked = fitz.open(stream=masked_bytes, filetype="pdf")
    assert masked[0].search_for("Experience")[0].x0 == pytest.approx(400, abs=0.5)


@pytest.mark.parametrize("positions", [
    [(72, 72), (105, 72), (170, 72)],   # stretched by justified text
    [(72, 72), (100, 72), (72, 90)],    # wrapped onto a second line
])
def test_pdf_split_phone_number_is_masked_on_one_line(positions):
    document = fitz.open()
    page = document.new_page()
    for position, part in zip(positions, ("+91 ", "95554 ", "12345")):
        page.insert_text(position, part)
    masked_bytes, stats = mask_pdf(document.tobytes())
    masked = fitz.open(stream=masked_bytes, filetype="pdf")
    assert masked[0].get_text().strip() == "+9195554xxxxx"
    assert stats["phone_numbers"] == 1


def _lines_pdf(lines, align="center", rule=True):
    document = fitz.open()
    page = document.new_page(width=600)
    if rule:
        page.draw_line((40, 200), (560, 200))
    for index, line in enumerate(lines):
        width = fitz.get_text_length(line, fontsize=10)
        x = 300 - width / 2 if align == "center" else 40
        page.insert_text((x, 72 + index * 14), line, fontsize=10)
    page.insert_text((40, 220), "Body text")
    return document.tobytes()


@pytest.mark.parametrize("align", ["center", "left"])
@pytest.mark.parametrize("lines", [
    [f"Lucknow, Uttar Pradesh, India | {LONG_LINKEDIN} | +919555412345 |", "alex@example.com"],
    [f"Lucknow, Uttar Pradesh, India | {LONG_LINKEDIN} | +919555412345", "| alex@example.com"],
    ["Lucknow, Uttar Pradesh, India |", f"{LONG_LINKEDIN} | +919555412345 |", "alex@example.com"],
])
def test_pdf_wrapped_contact_details_are_joined_on_one_line(lines, align):
    masked_bytes, _ = mask_pdf(_lines_pdf(lines, align))
    page = fitz.open(stream=masked_bytes, filetype="pdf")[0]
    expected = (
        "Lucknow, Uttar Pradesh, India | Linxxxin | +9195554xxxxx | xxxx@gmail.com"
    )
    assert expected in page.get_text()

    words = [word for word in page.get_text("words") if word[1] < 200]
    assert max(word[1] for word in words) - min(word[1] for word in words) < 1
    left, right = min(word[0] for word in words), max(word[2] for word in words)
    assert 40 <= round(left, 1) and right <= 560
    if align == "center":
        assert (left + right) / 2 == pytest.approx(300, abs=1)
    else:
        assert left == pytest.approx(40, abs=0.5)

    for label, destination in (
        ("Linxxxin", LINKEDIN_URL),
        ("+9195554xxxxx", PHONE_URL),
        ("xxxx@gmail.com", EMAIL_URL),
    ):
        rect = page.search_for(label)[0]
        middle = (rect.tl + rect.br) / 2
        assert [
            link["uri"] for link in page.get_links() if link["from"].contains(middle)
        ] == [destination]


def test_pdf_deliberately_stacked_contact_details_stay_stacked():
    lines = ["Phone: 9876543210", "Email: alex@example.com", "GitHub: github.com/alex"]
    masked_bytes, _ = mask_pdf(_lines_pdf(lines, "left"))
    page = fitz.open(stream=masked_bytes, filetype="pdf")[0]
    tops = [round(page.search_for(name)[0].y0) for name in ("Phone", "Email", "GitHub")]
    assert tops[1] - tops[0] == tops[2] - tops[1] == 14


def test_pdf_address_broken_over_two_lines_is_fully_masked():
    document = fitz.open()
    page = document.new_page(width=600)
    target = "https://www.linkedin.com/in/alex-smith-712a"
    for y, part in ((72, "https://www.linkedin.com/in/alex-"), (90, "smith-712a")):
        page.insert_text((72, y), part)
        page.insert_link({
            "kind": fitz.LINK_URI,
            "from": fitz.Rect(72, y - 10, 72 + fitz.get_text_length(part), y + 3),
            "uri": target,
        })
    masked_bytes, _ = mask_pdf(document.tobytes())
    masked = fitz.open(stream=masked_bytes, filetype="pdf")
    assert masked[0].get_text().strip() == "Linxxxin"

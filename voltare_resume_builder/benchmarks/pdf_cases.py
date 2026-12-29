"""Synthetic inputs shared by the PDF engine tests, comparison and benchmark.

Every person and company here is invented. `resume_cases()` covers the real
product templates; `engine_cases()` holds multi-page, photo and SVG documents
that no product template can produce (templates are always one A4 page) but
which the rendering engines must still handle.
"""
import base64
import copy
import io
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backend.flexible_renderer import render_flexible_html
from backend.resume_renderer import render_resume_html
from backend.watermark_extractor import get_watermark_base64

SENTENCES = [
    "Designed and shipped a fault-tolerant ingestion service handling 40 million events per day across three regions.",
    "Reduced median API latency from 420 ms to 95 ms by introducing request coalescing and a layered caching strategy.",
    "Led a cross-functional group of six engineers through a phased migration with no customer-visible downtime.",
    "Automated regression testing for the billing platform, cutting the release cycle from two weeks to two days.",
    "Partnered with product and compliance teams to document data-retention rules and close 14 audit findings.",
    "Mentored four junior developers, introducing weekly design reviews and a shared on-call playbook.",
]


def _text(length, offset=0):
    text = ""
    index = offset
    while len(text) < length:
        text += SENTENCES[index % len(SENTENCES)] + " "
        index += 1
    return text[:length].rsplit(" ", 1)[0].rstrip(" ,.") + "."


def strict_data(scale=1.0):
    """Nested strict-mode payload. `scale` multiplies the free-text lengths."""
    n = lambda chars: max(20, int(chars * scale))
    projects = [
        ("Distributed Task Scheduler", "Westbrook Institute", "Research Internship Project", "Jan 2024", "Apr 2024"),
        ("Real-Time Code Editor", "Westbrook Institute", "Academic Capstone Project", "Aug 2023", "Dec 2023"),
        ("Cloud Telemetry Engine", "Open Source", "Community Contribution", "Jan 2023", "May 2023"),
    ]
    jobs = [
        ("Acme Technologies", "FinTech", "Software Engineer", "May 2023", "Present", 1),
        ("Vertex Solutions", "Cloud SaaS", "Backend Developer", "Dec 2021", "Apr 2023", 2),
        ("Nova Systems", "AI & Data", "Research Assistant", "May 2020", "Nov 2021", 1),
    ]
    return {
        "personal_info": {
            "first_name": "Taylor", "second_name": "Example",
            "city_country": "Mumbai, Maharashtra, India",
            "linkedin_url": "linkedin.com/in/taylor-example",
            "phone": "+91 98765 43210", "email": "taylor@example.com",
        },
        "professional_summary": {"summary": _text(n(480)), "skills": _text(n(125), 3)},
        "education": [
            {"university": "Westbrook Institute of Technology", "city_country": "Mumbai, India",
             "program": "B.Tech Computer Science", "gpa": "(GPA – 8.9/10)", "graduation_date": "May 2024",
             "relevant_courses": "Algorithms, Distributed Systems, Databases"},
            {"university": "Lakeside Public School", "city_country": "Mumbai, India",
             "program": "CBSE Class XII", "gpa": "", "graduation_date": "May 2020",
             "relevant_courses": "Physics, Chemistry, Mathematics"},
            {"university": "Hillview School", "city_country": "Mumbai, India",
             "program": "CBSE Class X", "gpa": "", "graduation_date": "May 2018",
             "relevant_courses": "Science, Mathematics, English"},
        ],
        "research_projects": [
            {"title": t, "organization": o, "additional_info": a, "start_date": s, "end_date": e,
             "bullet_1": _text(n(230), i), "bullet_2": _text(n(150), i + 2)}
            for i, (t, o, a, s, e) in enumerate(projects)
        ],
        "professional_experience": [
            {"company": c, "domain": d, "role": r, "start_date": s, "end_date": e,
             "bullets": [_text(n(240), i + b) for b in range(count)]}
            for i, (c, d, r, s, e, count) in enumerate(jobs)
        ],
        "achievements_leadership": {
            "awards": _text(n(110), 1), "leadership_1": _text(n(200), 2),
            "leadership_2": _text(n(200), 3), "achievement": _text(n(100), 4),
            "community_1": _text(n(200), 5), "community_2": _text(n(200)),
            "interests": "Hiking, chess, long-distance cycling, amateur astronomy",
        },
    }


def flexible_data(projects=1, jobs=0, bullet_chars=120, summary_chars=260, custom=False):
    data = {
        "personal": {
            "first_name": "Taylor", "last_name": "Example", "email": "taylor@example.com",
            "phone": "+91 98765 43210", "city_state": "Pune, Maharashtra",
            "linkedin": "linkedin.com/in/taylor-example", "portfolio": "github.com/taylor-example",
        },
        "summary": _text(summary_chars),
        "skills": {
            "concepts": "System Design, Object-Oriented Architecture, RESTful APIs, Algorithms",
            "tools_cloud": "Docker, Git, PostgreSQL, Redis, Linux, Postman",
            "languages": "Python, JavaScript, TypeScript, C++, SQL",
            "frameworks": "React, FastAPI, Node.js, Express.js",
        },
        "education": [
            {"institution": "Westbrook Institute of Technology", "location": "Pune, India",
             "degree": "B.E. in Computer Engineering", "grad_date": "2020 – 2024",
             "gpa": "CGPA: 8.9 / 10", "highlights": "Coursework: Operating Systems, Databases, Networks"},
            {"institution": "Lakeside Junior College", "location": "Pune, India",
             "degree": "Higher Secondary Certificate (Science)", "grad_date": "2018 – 2020",
             "gpa": "Score: 92%", "highlights": ""},
            {"institution": "Hillview School", "location": "Pune, India",
             "degree": "Secondary School Certificate", "grad_date": "2018",
             "gpa": "Score: 94%", "highlights": ""},
        ],
        "projects": [
            {"title": f"Campus Platform {i + 1}", "tech_stack": "Python, FastAPI, PostgreSQL",
             "date_range": f"{2021 + i} – {2022 + i}", "link": "github.com/taylor-example/platform",
             "bullet_1": _text(bullet_chars, i), "bullet_2": _text(bullet_chars, i + 3)}
            for i in range(projects)
        ],
        "experience": [
            {"company": f"Sample Company {i + 1}", "location": "Bengaluru, India",
             "role": "Software Engineer", "start_date": f"Jan {2022 + i}", "end_date": f"Dec {2022 + i}",
             "bullet_1": _text(bullet_chars, i + 1), "bullet_2": _text(bullet_chars, i + 4)}
            for i in range(jobs)
        ],
        "certifications": "Cloud Developer Associate, Certified Kubernetes Administrator" if custom else "",
        "custom_section": {},
    }
    if custom:
        data["custom_section"] = {
            "title": "Leadership & Activities",
            "subhead_1": {"title": "Convenor — Annual Hackathon", "subtitle_or_date": "2023 – 2024",
                          "bullet_1": _text(110), "bullet_2": _text(110, 2)},
            "subhead_2": {"title": "President — Open Source Community", "subtitle_or_date": "2022",
                          "bullet_1": _text(110, 1), "bullet_2": ""},
        }
    return data


# What the React previews send after fitting a page (see layoutOptimizer.js / LiveResumePreview.jsx).
FLEXIBLE_OVERRIDES = {
    "paddingY": 38,
    "cssVariables": {
        "--flex-font-size": "13.90px", "--flex-line-height": "1.28", "--flex-summary-lh": "1.30",
        "--flex-sec-gap": "16px", "--flex-item-gap": "7px", "--flex-bullet-gap": "3.2px",
        "--flex-skill-row-gap": "3.2px", "--flex-h2-margin": "5px",
    },
}
STRICT_OVERRIDES = {
    "font_size": "9.8pt", "line_height": "1.16", "section_margin_top": "6pt",
    "section_body_margin": "2.5pt", "entry_margin_bottom": "3pt", "bullet_margin_bottom": "0.5pt",
    "content_padding": "27pt 36pt 19pt 21pt", "summary_margin_bottom": "2pt",
}


def non_latin_data():
    data = copy.deepcopy(flexible_data(1, 1))
    data["personal"]["first_name"] = "Zoë"
    data["personal"]["last_name"] = "Exämple"
    data["projects"][0]["title"] = "भाषा परियोजना — தமிழ்"
    data["projects"][0]["bullet_1"] = "Raised ₹45 lakh; café “naïve” façade – 日本語 Привет Ω ≥ 95%."
    return data


def resume_cases():
    """name -> HTML exactly as the API endpoints produce it."""
    wm = get_watermark_base64()
    flex = lambda data, **kw: render_flexible_html(data, watermark_base64=wm, **kw)
    strict = lambda data, **kw: render_resume_html(data, watermark_base64=wm, **kw)
    return {
        "strict_sparse": strict(strict_data(0.3)),
        "strict_typical": strict(strict_data(0.75)),
        "strict_dense": strict(strict_data(1.0)),
        "strict_overrides": strict(strict_data(0.9), layout_overrides=STRICT_OVERRIDES),
        "technical_simple": flex(flexible_data(1, 0)),
        "technical_moderate": flex(flexible_data(2, 1)),
        "technical_dense": flex(flexible_data(3, 2, 150, 420)),
        "technical_all_sections": flex(flexible_data(1, 1, custom=True)),
        "technical_overrides": flex(flexible_data(2, 2), layout_overrides=FLEXIBLE_OVERRIDES),
        "non_technical": flex(flexible_data(1, 3, 140, 340), is_non_technical=True),
        "non_latin_text": flex(non_latin_data()),
        "strict_overflow": strict(strict_data(1.6)),
        "technical_overflow": flex(flexible_data(4, 5, 220, 600)),
    }


def _photo_data_uri():
    from PIL import Image

    image = Image.linear_gradient("L").resize((480, 600)).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


SVG_ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
    '<circle cx="8" cy="8" r="7" fill="#7D1128"/>'
    '<path d="M4 8l3 3 5-6" stroke="#fff" stroke-width="2" fill="none"/></svg>'
)


def paged_document(entries, photo=False):
    """Flowing multi-page document for checking pagination in either engine."""
    svg = "data:image/svg+xml;base64," + base64.b64encode(SVG_ICON.encode()).decode()
    photo_html = f'<img class="photo" src="{_photo_data_uri()}" alt="">' if photo else ""
    items = "".join(
        f'<section><h2><img src="{svg}" alt=""> Engagement {i + 1}</h2><ul>'
        + "".join(f"<li>marker-{i + 1}-{b + 1} {_text(210, i + b)}</li>" for b in range(4))
        + "</ul></section>"
        for i in range(entries)
    )
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Paged</title>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,600;0,700;1,400&family=Cormorant+SC:wght@600;700&family=Tinos:wght@400;700&display=swap" rel="stylesheet">
<style>@page {{ size: A4; margin: 15mm }} body {{ font: 13px/1.35 'Tinos', serif; margin: 0 }}
h1 {{ font-family: 'Cormorant SC'; color: #7D1128 }} h2 {{ font: 700 16px 'Cormorant Garamond'; break-after: avoid }}
section {{ break-inside: avoid; margin-bottom: 10px }} .photo {{ float: right; width: 96px; height: 120px; object-fit: cover }}
</style></head><body>{photo_html}<h1>Taylor Example</h1><p>{_text(500)}</p>{items}</body></html>"""


def engine_cases():
    return {
        "paged_two_pages": paged_document(12),
        "paged_three_pages": paged_document(19),
        "paged_photo_svg": paged_document(4, photo=True),
    }


def all_cases():
    return {**resume_cases(), **engine_cases()}


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for name, html in all_cases().items():
        with open(os.path.join(out, name + ".html"), "w", encoding="utf-8") as handle:
            handle.write(html)
    print("\n".join(all_cases()))

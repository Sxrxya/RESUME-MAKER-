# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Voltare Resume Builder: a FastAPI backend plus a React frontend that produce branded resumes on **exactly one A4 page**. The git root is the parent directory; it holds only deploy config (`vercel.json`, `.github/`), wrapper npm scripts and a reference PDF. Paths and commands below are relative to this directory.

## Commands

```bash
# Setup
pip install -r requirements.txt                 # requirements-streamlit.txt for the legacy UI
python -m playwright install chromium           # required for PDF export
npm --prefix frontend_react install

# Develop (two terminals); open http://localhost:3000, Vite proxies /api to :8000
python -m uvicorn backend.api_server:app --port 8000 --reload
npm --prefix frontend_react run dev

# Frontend lint (oxlint) and build
npm --prefix frontend_react run lint
npm --prefix frontend_react run build

# Python tests (no frontend tests exist)
python -m pytest tests
python -m pytest tests/test_validation.py::TestCharacterLimits::test_valid_data_passes

# Legacy Streamlit UI
python -m streamlit run app.py
```

If `frontend_react/dist` exists when the API starts, FastAPI serves it at `/`, so port 8000 can show a stale build.

Known test failures (as of December 2026):
- `tests/test_api_server.py::TestApiServer::test_validate_sample_data`: the sample `linkedin_url` in `frontend/candidate_form.py` is the literal `"LinkedIn"`, which `backend/validation.py` rejects as a URL.
- `test_adaptive_scenarios.py` is an async Playwright script, not a pytest test. It fails if pytest is run without the `tests` path.

## Architecture

### Three modes, two data shapes

| Route | `resumeMode` | Import `category` | Pipeline |
|---|---|---|---|
| `/builder/strict` | `standard` | `strict` | strict |
| `/builder/technical` | `flexible` | `technical` | flexible |
| `/builder/non-technical` | `non_technical` | `non_technical` | flexible, with `is_non_technical=True` |

`ResumeBuilder.jsx` implements all three and saves each mode's draft in its own `localStorage` key.

- **Strict** has fixed slots (3 education, 3 research, 3 experience entries with 1/2/1 bullets). React and Streamlit hold it as a *flat* dict (`edu_1_university`, `exp_2_b1`); the API takes a *nested* dict (`personal_info`, `education[]`, ...). `toStructuredData()` in `constants/limits.js` converts. Backend: `validation.py` + `layout_engine.py` + `resume_renderer.py`.
- **Flexible** uses one nested shape everywhere (`personal`, `summary`, `skills`, `education[]`, `projects[]`, `experience[]`, `custom_section`). Backend: `flexible_validation.py` + `flexible_renderer.py`.

Field names differ between shapes, e.g. `second_name` (strict) and `last_name` (flexible).

### Logic duplicated in Python and JavaScript

Nothing is generated or shared, so change both sides together:

- Strict limits: `config/field_limits.json` ↔ `LIMITS` in `frontend_react/src/constants/limits.js`. `CHARS_PER_LINE = 130` is also in `validation.py` and `layout_engine.py`.
- Flexible rules and page budget: `backend/flexible_validation.py` ↔ `src/utils/flexibleValidation.js` and `src/constants/flexibleLimits.js`.
- Resume markup and styling: `resume_renderer.py` ↔ `LiveResumePreview.jsx`, and `flexible_renderer.py` ↔ `FlexibleResumePreview.jsx`. The live preview is a React reimplementation, not the backend HTML, so a visual change to one alone makes the PDF differ from the preview.

The renderers build HTML and CSS inline in Python. `templates/resume.html`, `templates/resume.css` and the Pydantic models in `backend/resume_data.py` are not used by the app; endpoints accept plain dicts.

### One-page fitting and PDF export

1. The preview component measures the rendered DOM and picks spacing and font values. Flexible mode uses `src/utils/layout/` (entry point `layoutOptimizer.js`); strict mode does it inside `LiveResumePreview.jsx`.
2. `onLayoutComputed` stores the result in a ref, sent as `layout_overrides` with the PDF request. The formats differ: strict sends snake_case keys (`line_height`, `font_size`), flexible sends `paddingY` plus a `cssVariables` map of `--flex-*` names. Without overrides, the renderers fall back to their own density heuristics.
3. The backend re-validates (400 on failure), renders HTML, and `pdf_generator.py` prints it with the engine in `PDF_ENGINE`: `chromium` (default; Playwright in a separate thread with a Proactor event loop because of Windows) or `weasyprint`.
4. The PDF is a temp file fetched through a returned `download_url` and deleted after download.

`verify_pdf()` reports page count but does not block an overflowing export; the frontend overflow check is what disables the download. Rendered HTML loads Google Fonts, so Chromium PDF output depends on network access; WeasyPrint uses the copies in `backend/pdf_assets/fonts`.

WeasyPrint engine (`weasyprint_engine.py` is the worker pool in the API process, `weasyprint_worker.py` the child process):

- `pdf_assets/weasyprint.css` overrides template CSS for this engine only. Vertical flex columns must be listed there as block flow: nested flex takes WeasyPrint 15 to 40+ seconds per page.
- It runs no JavaScript, so `Renderer._auto_fit()` ports the fitting `<script>` in `flexible_renderer.py`. Change both together.
- The fetcher allows only `data:image/` URLs. Anything else fails the export rather than being dropped.
- After any template change, run `tests/test_pdf_engines.py` in the Docker image and `benchmarks/compare_engines.py`.

### Other subsystems

- **Resume import** (`backend/resume_import.py`, `/api/resume-import/*`): local regex-based extraction and classification of PDF/DOCX, mapped to all three categories. The UI, `pages/ResumeImport.jsx`, is currently not routed (`/upload` redirects to `/`).
- **Admin masking** (`backend/resume_masker.py`, `/api/admin/*`, `/admin`): masks phone, email, LinkedIn and GitHub details in uploaded PDF/DOCX files, each with its own mask text and link destination (`LINK_DESTINATIONS`); other links go to voltare.in. If PyMuPDF cannot repair a PDF, it uses the `qpdf` binary when one is on PATH.
- **Visitor analytics** (`backend/analytics.py`, `/api/analytics/event`, `/api/admin/analytics`, `pages/AdminAnalytics.jsx`): two anonymous daily counters in a Teable table, sent from `src/utils/trackVisit.js`. Failures must never affect visitors. Correct only with one API instance.
- Admin sessions and the masked-file registry are in-memory dicts in `api_server.py`, so they are lost on restart and not shared between workers or instances. Admin credentials are hardcoded in the same file.
- **`frontend/`** is the legacy Streamlit UI, but `api_server.py` imports `LIMITS` and `SAMPLE_CANDIDATE_DATA` from `frontend/candidate_form.py`. Do not delete it, and keep it importable without Streamlit installed.

## Deployment

- **Railway** runs the backend from `Dockerfile`. New runtime directories need a `COPY` line there.
- **Vercel** has two configs: `../vercel.json` (frontend and FastAPI as services) and `frontend_react/vercel.json` (static frontend, with `/api` rewritten to a hardcoded Railway URL).
- **GitHub Pages** deploys the frontend on every push to `main`. Under GitHub Actions the Vite `base` becomes `/RESUME-MAKER-/`, while the frontend's API calls use root-relative `/api/...` paths.

"""PDF generation (Chromium or WeasyPrint) and verification using PyMuPDF.

The PDF_ENGINE environment variable selects the renderer: `chromium` (default)
or `weasyprint`. It is read on every call and both write the same A4 output.
"""
import os
import re
import sys
import tempfile
import threading
import time

ENGINES = ("chromium", "weasyprint")
EXPORT_TTL_SECONDS = 60 * 60


def get_pdf_engine() -> str:
    engine = (os.environ.get("PDF_ENGINE") or "chromium").strip().lower()
    if engine not in ENGINES:
        raise ValueError(f"PDF_ENGINE must be one of {', '.join(ENGINES)}")
    return engine


def generate_pdf_sync(html_content: str, output_path: str) -> str:
    """Render HTML to a PDF file with the configured engine."""
    _remove_stale_exports()
    if get_pdf_engine() == "weasyprint":
        from backend.weasyprint_engine import generate_pdf

        return generate_pdf(html_content, output_path)
    return _generate_with_chromium(html_content, output_path)


def _remove_stale_exports() -> None:
    """Delete exports that were generated but never downloaded."""
    cutoff = time.time() - EXPORT_TTL_SECONDS
    try:
        with os.scandir(tempfile.gettempdir()) as entries:
            for entry in entries:
                if (
                    re.fullmatch(r"voltare_(flex_)?[a-f0-9]{32}\.pdf", entry.name)
                    and entry.stat().st_mtime < cutoff
                ):
                    os.remove(entry.path)
    except OSError:
        pass


def _generate_pdf(html_content: str, output_path: str) -> str:
    if sys.platform == "win32":
        import asyncio
        try:
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        except Exception:
            pass

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.set_content(html_content, wait_until="networkidle", timeout=60000)
            try:
                page.evaluate("() => document.fonts.ready")
                page.wait_for_function("() => window.__voltareAutoFitDone === true", timeout=5000)
            except Exception:
                pass
            page.wait_for_timeout(300)
            page.pdf(
                path=output_path,
                format="A4",
                print_background=True,
                margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
                prefer_css_page_size=True,
            )
        finally:
            browser.close()

    return output_path


def _generate_with_chromium(html_content: str, output_path: str) -> str:
    """Generate a PDF in an isolated thread with Proactor event loop on Windows."""
    result = []
    errors = []

    def run():
        if sys.platform == "win32":
            import asyncio
            try:
                asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
                loop = asyncio.ProactorEventLoop()
                asyncio.set_event_loop(loop)
            except Exception:
                pass

        try:
            result.append(_generate_pdf(html_content, output_path))
        except Exception as error:
            errors.append(error)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout=90)

    if thread.is_alive():
        raise TimeoutError("PDF generation timed out after 90 seconds")
    if errors:
        error = errors[0]
        raise RuntimeError(f"PDF generation failed ({type(error).__name__}): {error}") from error
    if not result:
        raise RuntimeError("PDF generation ended without returning an output path")

    return result[0]


def verify_pdf(pdf_path: str) -> dict:
    """Verify generated PDF meets requirements."""
    result = {
        "valid": True,
        "page_count": 0,
        "width": 0,
        "height": 0,
        "has_content": False,
        "errors": []
    }
    
    try:
        import fitz
        doc = fitz.open(pdf_path)
        result["page_count"] = len(doc)
        
        if len(doc) != 1:
            result["valid"] = False
            result["errors"].append(f"Expected 1 page, got {len(doc)}")
        
        if len(doc) > 0:
            page = doc[0]
            rect = page.rect
            result["width"] = round(rect.width, 2)
            result["height"] = round(rect.height, 2)
            
            # Check dimensions (A4: ~595x842, allow tolerance)
            if abs(rect.width - 595.28) > 10 or abs(rect.height - 841.89) > 10:
                result["errors"].append(f"Page dimensions {rect.width:.0f}x{rect.height:.0f} don't match A4 (595x842)")
            
            # Check for content
            text = page.get_text()
            images = page.get_images()
            if text.strip() or images:
                result["has_content"] = True
            else:
                result["errors"].append("No content detected in PDF")
        
        doc.close()
        
        if result["errors"]:
            result["valid"] = False
            
    except ImportError:
        result["errors"].append("PyMuPDF not installed for verification")
    except Exception as e:
        result["valid"] = False
        result["errors"].append(f"Verification error: {str(e)}")
    
    return result

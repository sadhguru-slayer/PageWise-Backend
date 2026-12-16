import os
import re
import uuid
import asyncio
import pymupdf as fitz  # PyMuPDF

from .config import EXPORTS_DIR


# ---------------------------------------------------------------------------
# PDF Generation — WeasyPrint (with PyMuPDF fallback)
# WeasyPrint renders exact CSS, typography, and active clickable hyperlinks
# with a tiny footprint (~30 MB RAM, 0 browser/GUI dependencies).
# ---------------------------------------------------------------------------

def _sync_render_pdf_weasyprint(html_content: str, file_path: str):
    import weasyprint
    weasyprint.HTML(string=html_content).write_pdf(file_path)


def _sync_render_pdf_pymupdf(html_content: str, file_path: str):
    """
    Fallback: Converts HTML resume content to a PDF using PyMuPDF's Story engine.
    """
    story = fitz.Story(html=html_content)

    # A4 page: 595 x 842 points (1 pt = 1/72 inch)
    mediabox = fitz.Rect(0, 0, 595, 842)
    where = fitz.Rect(0, 0, 595, 842)

    writer = fitz.DocumentWriter(file_path)

    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()

    writer.close()


def _sync_render_pdf(html_content: str, file_path: str):
    """
    Primary renderer: uses WeasyPrint for pixel-accurate layout and clickable links.
    Falls back to PyMuPDF if WeasyPrint is unavailable.
    """
    try:
        _sync_render_pdf_weasyprint(html_content, file_path)
    except Exception as e:
        print(f"WeasyPrint rendering failed ({e}), falling back to PyMuPDF.")
        _sync_render_pdf_pymupdf(html_content, file_path)


async def generate_pdf_from_html(html_content: str, base_filename: str = "resume") -> tuple[str, str, int]:
    """
    Generates a PDF from HTML resume content using WeasyPrint.
    Returns: (file_path, file_name, file_size)
    """
    safe_name = re.sub(r'[^a-zA-Z0-9_\- ]', '', base_filename).strip() or "resume"
    unique_id = uuid.uuid4().hex[:8]
    file_name = f"{safe_name}_{unique_id}.pdf"
    file_path = os.path.join(EXPORTS_DIR, file_name)

    await asyncio.to_thread(_sync_render_pdf, html_content, file_path)

    file_size = os.path.getsize(file_path)
    return file_path, file_name, file_size


def _sync_render_image(html_content: str, file_path: str):
    """
    Renders high-res PNG image from all pages of the PDF rendered via WeasyPrint.
    Multi-page resumes are stitched vertically with a subtle separator.
    """
    temp_pdf = file_path + ".tmp.pdf"
    try:
        _sync_render_pdf(html_content, temp_pdf)
        doc = fitz.open(temp_pdf)
        if len(doc) == 1:
            pix = doc[0].get_pixmap(dpi=200)
            pix.save(file_path)
        elif len(doc) > 1:
            pixmaps = [page.get_pixmap(dpi=180) for page in doc]
            max_w = max(p.width for p in pixmaps)
            gap = 16
            total_h = sum(p.height for p in pixmaps) + gap * (len(pixmaps) - 1)
            combined = fitz.Pixmap(pixmaps[0].colorspace, (0, 0, max_w, total_h), pixmaps[0].alpha)
            combined.set_rect(combined.irect, (226, 232, 240))  # subtle slate separator
            y_offset = 0
            for p in pixmaps:
                p.set_origin(0, y_offset)
                combined.copy(p, p.irect)
                y_offset += p.height + gap
            combined.save(file_path)
        doc.close()
    finally:
        if os.path.exists(temp_pdf):
            try:
                os.remove(temp_pdf)
            except Exception:
                pass


async def generate_image_from_html(html_content: str, base_filename: str = "resume") -> tuple[str, str, int]:
    """
    Renders high-res PNG image from HTML content.
    Returns: (file_path, file_name, file_size)
    """
    safe_name = re.sub(r'[^a-zA-Z0-9_\- ]', '', base_filename).strip() or "resume"
    unique_id = uuid.uuid4().hex[:8]
    file_name = f"{safe_name}_{unique_id}.png"
    file_path = os.path.join(EXPORTS_DIR, file_name)

    await asyncio.to_thread(_sync_render_image, html_content, file_path)

    file_size = os.path.getsize(file_path)
    return file_path, file_name, file_size


# ---------------------------------------------------------------------------
# HTML Export — Save standalone HTML file
# ---------------------------------------------------------------------------

async def generate_html_file(html_content: str, base_filename: str = "resume") -> tuple[str, str, int]:
    """
    Saves standalone clean HTML export.
    Returns: (file_path, file_name, file_size)
    """
    safe_name = re.sub(r'[^a-zA-Z0-9_\- ]', '', base_filename).strip() or "resume"
    unique_id = uuid.uuid4().hex[:8]
    file_name = f"{safe_name}_{unique_id}.html"
    file_path = os.path.join(EXPORTS_DIR, file_name)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    file_size = os.path.getsize(file_path)
    return file_path, file_name, file_size

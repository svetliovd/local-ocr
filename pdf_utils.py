
import fitz  # PyMuPDF
from PIL import Image
import io
from typing import Dict, List

def _img_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def make_searchable_pdf(
    img: Image.Image,
    ocr: Dict,
    dpi: int = 200,
) -> bytes:
    """
    Creates searchable PDF from image + OCR data.
    If OCR contains word/line boxes -> good copy/paste behavior.
    If OCR contains only 'text' -> puts text in one invisible block.
    """
    # Convert to RGB (avoid issues with palettes/alpha)
    img = img.convert("RGB")

    # Compute page size in points (1 inch = 72 pt)
    width_px, height_px = img.size
    width_pt = width_px / dpi * 72
    height_pt = height_px / dpi * 72

    doc = fitz.open()
    page = doc.new_page(width=width_pt, height=height_pt)

    # Place image covering whole page
    png_bytes = _img_to_png_bytes(img)
    rect = fitz.Rect(0, 0, width_pt, height_pt)
    page.insert_image(rect, stream=png_bytes)

    # Helper: map image pixel coords -> page points
    def px_to_pt(x, y):
        return (x / dpi * 72, y / dpi * 72)

    # Insert invisible text (render_mode=3 makes it invisible)
    # Prefer word boxes, then line boxes, else fallback to plain text.
    words: List[dict] = ocr.get("words") or []
    lines: List[dict] = ocr.get("lines") or []

    if words:
        for w in words:
            text = (w.get("text") or "").strip()
            if not text:
                continue
            x0, y0 = px_to_pt(w["x0"], w["y0"])
            x1, y1 = px_to_pt(w["x1"], w["y1"])
            box = fitz.Rect(x0, y0, x1, y1)

            # Choose a font size that roughly fits the box height
            font_size = max(4, min(40, box.height * 0.9))

            page.insert_textbox(
                box,
                text,
                fontsize=font_size,
                fontname="helv",
                color=(0, 0, 0),
                render_mode=3,  # invisible text
                align=0,
            )

    elif lines:
        for ln in lines:
            text = (ln.get("text") or "").strip()
            if not text:
                continue
            x0, y0 = px_to_pt(ln["x0"], ln["y0"])
            x1, y1 = px_to_pt(ln["x1"], ln["y1"])
            box = fitz.Rect(x0, y0, x1, y1)
            font_size = max(6, min(48, box.height * 0.85))

            page.insert_textbox(
                box,
                text,
                fontsize=font_size,
                fontname="helv",
                color=(0, 0, 0),
                render_mode=3,
                align=0,
            )

    else:
        # Fallback: searchable but not nicely positioned
        text = (ocr.get("text") or "").strip()
        if text:
            margin = 12
            box = fitz.Rect(margin, margin, width_pt - margin, height_pt - margin)
            page.insert_textbox(
                box,
                text,
                fontsize=10,
                fontname="helv",
                color=(0, 0, 0),
                render_mode=3,
            )

    pdf_bytes = doc.tobytes(deflate=True)
    doc.close()
    return pdf_bytes

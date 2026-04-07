
import requests

def run_ocr(image_bytes: bytes, ocr_url: str) -> dict:
    """
    Calls local OCR backend and returns OCR results as dict.
    Expected JSON examples:
      - {"text": "..."}  # minimal
      - {"text": "...", "words": [{"text":"Hello","x0":10,"y0":20,"x1":50,"y1":35}, ...]}
      - {"lines": [{"text":"...", "x0":..., "y0":..., "x1":..., "y1":...}, ...]}
    """
    files = {"file": ("upload.png", image_bytes, "application/octet-stream")}
    r = requests.post(ocr_url.rstrip("/") + "/ocr", files=files, timeout=180)
    r.raise_for_status()
    return r.json()

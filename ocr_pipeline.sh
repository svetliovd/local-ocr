
#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-dictionary}"     # dictionary | math
INZIP="${2:?input zip missing}"
OUTDIR="${3:?output dir missing}"
JOBS="${4:-6}"
LANGS="${5:-bul+eng+ron}"
EXPORT_DOCX="${6:-0}"       # 0 or 1

mkdir -p "$OUTDIR"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# Unzip pages
mkdir -p "$WORK/pages"
unzip -q "$INZIP" -d "$WORK/pages"

cd "$WORK/pages"

# Expect files like 0001.png, 0002.png, ...
# Create NUL-separated list in correct order for img2pdf --from-file
find . -maxdepth 1 -type f -name '*.png' -print0 | sort -z -V > "$WORK/pages.list"

# 1) Lossless PDF from PNG pages
img2pdf --from-file "$WORK/pages.list" -o "$OUTDIR/book_raw.pdf"

# 2) Searchable PDF/A for archiving
ocrmypdf -l "$LANGS" --deskew --rotate-pages --jobs "$JOBS" --output-type pdfa \
  "$OUTDIR/book_raw.pdf" "$OUTDIR/book_searchable_pdfa.pdf"

# 3) Math mode: Pix2Text Markdown + Pandoc DOCX
if [ "$MODE" = "math" ]; then
  source ~/venvs/ocr/bin/activate

  python - << PY
import glob
from pix2text import Pix2Text

p2t = Pix2Text()
pngs = sorted(glob.glob("*.png"))  # relies on 0001.png naming

md_parts = []
for i, fn in enumerate(pngs, 1):
    page = p2t.recognize_page(fn, page_id=f"page_{i}")
    # Many Pix2Text page objects can export markdown; fallback to str(...)
    md = page.to_markdown(None) if hasattr(page, "to_markdown") else str(page)
    md_parts.append(md)

open("$OUTDIR/book_math.md", "w", encoding="utf-8").write("\\n\\n---\\n\\n".join(md_parts))
print("OK")
PY

  # Markdown -> DOCX
  pandoc -s "$OUTDIR/book_math.md" -o "$OUTDIR/book_math.docx"
fi

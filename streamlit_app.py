
import streamlit as st
import tempfile
from pathlib import Path
import zipfile
import re
import time
import hashlib

from wsl_runner import win_to_wsl_path, run_in_wsl_stream, copy_file_to_wsl, remove_wsl_path


# ----------------------------
# HARD-CODED SETTINGS (hidden from user)
# ----------------------------
WSL_DISTRO = "Ubuntu-24.04"
LANGS = "bul+ron"

# ----------------------------
# UI CONFIG
# ----------------------------
st.set_page_config(page_title="Book OCR (WSL2)", layout="centered")
st.title("📚 Преобразуване на картинки в PDF или редактируми текстови документи (плюс математика)")

st.caption(
    "Качване на ZIP архив със сканирани страници, именувани 0001.png, 0002.png, ... "
)

# ----------------------------
# SESSION STATE (persist results across reruns in the same browser session)
# ----------------------------
if "outputs" not in st.session_state:
    # key -> {"label": str, "bytes": bytes, "filename": str, "mime": str}
    st.session_state.outputs = {}

if "done" not in st.session_state:
    st.session_state.done = False

if "status" not in st.session_state:
    st.session_state.status = "idle"  # idle | running | done | error

if "last_error" not in st.session_state:
    st.session_state.last_error = None

if "last_input_hash" not in st.session_state:
    st.session_state.last_input_hash = None

if "md_preview" not in st.session_state:
    st.session_state.md_preview = ""


# ----------------------------
# USER CONTROLS (keep only what matters)
# ----------------------------
jobs = st.slider("Използвани процесорни ядра", min_value=1, max_value=12, value=6)

mode = st.radio(
    "Метод на работа",
    ["Нормален текст (само PDF)", "Математика (PDF + Markdown + DOCX)"],
    index=0
)
mode_key = "math" if "Математика" in mode else "dictionary"

export_docx = st.checkbox(
    "Създай редактируем DOCX (обикновен текст или математика от Markdown)",
    value=False
)
export_docx_flag = "1" if export_docx else "0"

keep_raw_pdf = st.checkbox(
    "Предложи за изтегляне и междинния (временен) PDF, направен без загуба на качество (lossless)",
    value=False
)

uploaded = st.file_uploader(
    "Качване на png картинките (0001.png, 0002.png, ...в ZIP архив)",
    type=["zip"]
)

# Ако има нов ZIP -> изчистваме предишните резултати (за да не се бъркат файловете)
zip_bytes = None
if uploaded is not None:
    zip_bytes = uploaded.getbuffer().tobytes()
    cur_hash = hashlib.sha1(zip_bytes).hexdigest()
    if st.session_state.last_input_hash != cur_hash:
        st.session_state.last_input_hash = cur_hash
        st.session_state.outputs = {}
        st.session_state.done = False
        st.session_state.status = "idle"
        st.session_state.last_error = None
        st.session_state.md_preview = ""


# ----------------------------
# HELPERS
# ----------------------------
def validate_zip_contains_pngs(zip_path: Path):
    with zipfile.ZipFile(zip_path, "r") as z:
        names = [n for n in z.namelist() if not n.endswith("/")]

    pngs = [n for n in names if n.lower().endswith(".png")]
    if not pngs:
        raise ValueError("ZIP не съдържа никакви .png файлове.")

    base_names = [Path(p).name for p in pngs]
    good = [bn for bn in base_names if re.fullmatch(r"\d{4}\.png", bn, flags=re.IGNORECASE)]
    if len(good) == 0:
        st.warning(
            "PNG имената не изглеждат като 0001.png, 0002.png, ... "
            "Подреждането може да е грешно. Запълване с нули е препоръчително."
        )


def parse_p2t_progress(line: str):
    m = re.search(r"\[P2T\]\s+Page\s+(\d+)\s*/\s*(\d+)", line)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


# ----------------------------
# DOWNLOAD PANEL (persistent)
# ----------------------------
@st.fragment
def render_download_panel():
    st.divider()
    st.subheader("Изтегляне на резултати")

    if st.session_state.status == "error" and st.session_state.last_error:
        st.error(f"❌ Грешка: {st.session_state.last_error}")

    if st.session_state.done and st.session_state.outputs:
        if st.session_state.md_preview:
            st.subheader("Math Markdown preview (first part)")
            st.text_area("Markdown", st.session_state.md_preview, height=260)

        for k, meta in st.session_state.outputs.items():
            st.download_button(
                meta["label"],
                data=meta["bytes"],
                file_name=meta["filename"],
                mime=meta["mime"],
                key=f"dl_{k}",
            )
    else:
        st.info("Няма готови резултати за изтегляне (натисни ▶ Старт).")


# ----------------------------
# MAIN
# ----------------------------
st.divider()
st.subheader("Започни обработката")

start_clicked = st.button(
    "▶ Старт",
    type="primary",
    disabled=(uploaded is None or st.session_state.status == "running")
)

if start_clicked:
    st.session_state.status = "running"
    st.session_state.last_error = None
    st.session_state.md_preview = ""

    log_box = st.empty()
    p2t_prog = None

    if mode_key == "math":
        p2t_prog = st.progress(0.0, text="Pix2Text progress: waiting…")

    logs = []
    max_lines = 250
    started = time.time()

    def push(line: str):
        logs.append(line)
        tail = "\n".join(logs[-max_lines:])
        log_box.code(tail)

        if p2t_prog is not None:
            pt = parse_p2t_progress(line)
            if pt:
                cur, total = pt
                frac = min(1.0, cur / max(1, total))
                p2t_prog.progress(frac, text=f"Pix2Text: page {cur}/{total}")

    try:
        # Работим във временна директория, но резултатите ги записваме в session_state като bytes
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)

            in_zip = td_path / "pages.zip"
            in_zip.write_bytes(zip_bytes if zip_bytes is not None else uploaded.getbuffer().tobytes())

            validate_zip_contains_pngs(in_zip)

            out_dir = td_path / "out"
            out_dir.mkdir(exist_ok=True)

            # Convert Windows paths -> WSL paths (using the fixed distro)
            in_zip_wsl = None
            out_dir_wsl = win_to_wsl_path(str(out_dir), WSL_DISTRO)
            
            try:
                # Copy ZIP into WSL /tmp to avoid /mnt/c permission or mount issues.
                in_zip_wsl = copy_file_to_wsl(str(in_zip), WSL_DISTRO, suffix=".zip")
                langs_for_run = LANGS if mode_key == "dictionary" else "bul+ron+eng"

                # Call the WSL pipeline script (must exist at ~/ocr_pipeline.sh inside WSL)
                wsl_cmd = (
                    f"bash ~/ocr_pipeline.sh "
                    f"{mode_key} "
                    f"'{in_zip_wsl}' "
                    f"'{out_dir_wsl}' "
                    f"{jobs} "
                    f"'{langs_for_run}' "
                    f"{export_docx_flag}"
                )

                with st.spinner("Работим по въпроса... (по-големите книги може да отнемат време)"):
                    run_in_wsl_stream(
                        wsl_cmd,
                        distro=WSL_DISTRO,
                        on_line=push,
                        timeout=8 * 3600
                    )
            finally:
                if in_zip_wsl:
                    remove_wsl_path(in_zip_wsl, WSL_DISTRO)
            elapsed = time.time() - started
            st.success(f"✅ Done in {elapsed/60:.1f} minutes")

            # Събираме изходите в memory (session_state), за да останат download бутоните активни след rerun
            outputs = {}

            pdfa = out_dir / "book_searchable_pdfa.pdf"
            rawpdf = out_dir / "book_raw.pdf"
            sidecar = out_dir / "book_text.txt"
            md = out_dir / "book_math.md"
            math_docx = out_dir / "book_math.docx"
            dict_docx = out_dir / "book_text.docx"

            if not pdfa.exists():
                raise RuntimeError("Не е намерен изходен PDF. Проверете доклада за грешки.")

            outputs["pdfa"] = {
                "label": "⬇️ Изтегли маркируем PDF",
                "bytes": pdfa.read_bytes(),
                "filename": "book_searchable_pdfa.pdf",
                "mime": "application/pdf",
            }

            if keep_raw_pdf and rawpdf.exists():
                outputs["raw"] = {
                    "label": "⬇️ Изтегли PDF без загуба (raw)",
                    "bytes": rawpdf.read_bytes(),
                    "filename": "book_raw.pdf",
                    "mime": "application/pdf",
                }

            if sidecar.exists():
                outputs["txt"] = {
                    "label": "⬇️ Изтегли OCR текст (TXT) – най-добро за NotebookLM",
                    "bytes": sidecar.read_bytes(),
                    "filename": "book_text.txt",
                    "mime": "text/plain",
                }

            if dict_docx.exists():
                outputs["docx"] = {
                    "label": "⬇️ Изтегли речник DOCX (само текст)",
                    "bytes": dict_docx.read_bytes(),
                    "filename": "book_text.docx",
                    "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                }

            if md.exists():
                md_text = md.read_text(encoding="utf-8")
                st.session_state.md_preview = md_text[:15000]
                outputs["md"] = {
                    "label": "⬇️ Изтегли Markdown с математиката",
                    "bytes": md_text.encode("utf-8"),
                    "filename": "book_math.md",
                    "mime": "text/markdown",
                }

            if math_docx.exists():
                outputs["math_docx"] = {
                    "label": "⬇️ Изтегли математически DOCX",
                    "bytes": math_docx.read_bytes(),
                    "filename": "book_math.docx",
                    "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                }

            st.session_state.outputs = outputs
            st.session_state.done = True
            st.session_state.status = "done"

    except Exception as e:
        st.session_state.status = "error"
        st.session_state.last_error = str(e)
        st.error(f"❌ Грешка в операцията: {e}")
        st.info("Tip: check that ~/ocr_pipeline.sh exists in WSL and is executable (chmod +x).")

# Винаги рендерираме панела за изтегляне – той гледа session_state
render_download_panel()


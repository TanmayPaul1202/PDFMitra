"""Reads text from pictures with Tesseract. The language files ship with the app."""
import tempfile
from pathlib import Path

from .core import ConvertError
from .engines import resource

LANGS = [("eng", "English"), ("hin+eng", "Hindi and English"), ("guj+eng", "Gujarati and English"),
         ("eng+hin+guj", "English, Hindi and Gujarati")]
DPI = 300


def _api(lang):
    import tesserocr
    try:
        return tesserocr.PyTessBaseAPI(path=str(resource("tessdata")) + "/", lang=lang)
    except RuntimeError:
        raise ConvertError("missing_part", "A part of this app is missing", "Install PDFMitra again.")


def _picture(page):
    from PIL import Image
    dpi = min(DPI, 6000 * 72 / max(page.rect.width, page.rect.height))    # keeps huge pages manageable
    pix = page.get_pixmap(dpi=int(dpi), alpha=False)
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    im.info["dpi"] = (int(dpi), int(dpi))
    return im, int(dpi)


def read_paragraphs(page, lang):
    im, dpi = _picture(page)
    with _api(lang) as api:
        api.SetImage(im)
        api.SetSourceResolution(dpi)
        text = api.GetUTF8Text()
    return [" ".join(p.split()) for p in text.split("\n\n") if p.strip()]


def add_text_layer(page, lang):
    """Put invisible, selectable text over a scanned page. Returns True if any was found."""
    import pymupdf
    if page.rotation:
        page.remove_rotation()
    im, dpi = _picture(page)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        png = Path(tmp) / "p.png"
        im.save(png, dpi=(dpi, dpi))
        with _api(lang) as api:
            api.SetVariable("tessedit_create_pdf", "1")
            api.SetVariable("textonly_pdf", "1")
            api.ProcessPages(str(Path(tmp) / "t"), str(png))
        layer = Path(tmp) / "t.pdf"
        if not layer.exists():
            return False
        with pymupdf.open(stream=layer.read_bytes(), filetype="pdf") as text:
            found = bool(text[0].get_text().strip())
            if found:
                page.show_pdf_page(page.rect, text, 0, keep_proportion=False)
    return found

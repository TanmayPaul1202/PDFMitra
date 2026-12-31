"""File checks and conversions. No GUI code and no network use in here."""
import io
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
OFFICE_EXT = {".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx"}
HTML_EXT = {".html", ".htm"}
ALL_EXT = IMAGE_EXT | OFFICE_EXT | HTML_EXT | {".pdf"}

A4 = (595.276, 841.89)
MARGIN = 18


class ConvertError(Exception):
    """A problem explained in words a student can act on."""

    def __init__(self, code, title, help_text):
        super().__init__(title)
        self.code, self.title, self.help = code, title, help_text
        self.path = None      # set when one file out of several is the problem


def damaged(name):
    return ConvertError("damaged", "This file is damaged",
                        f"“{name}” can't be opened, even after trying to repair it. "
                        "Download it again, or ask the sender for a new copy.")


def need_password(wrong=False):
    if wrong:
        return ConvertError("password", "That password didn't work",
                            "Check capital letters and try again.")
    return ConvertError("password", "This file has a password",
                        "Enter the password to convert it. It is used once and not saved.")


# ---------------------------------------------------------------- file checks

def detect(path):
    """Return 'image', 'pdf', 'word' or 'slides' by looking inside the file,
    because a file's name can be wrong."""
    path = Path(path)
    try:
        if path.stat().st_size == 0:
            raise ConvertError("empty", "This file is empty",
                               "It has no content, so the download or copy probably stopped early. "
                               "Get the file again.")
        with open(path, "rb") as f:
            head = f.read(2048)
    except FileNotFoundError:
        raise ConvertError("missing", "File not found", "It was moved, renamed or deleted. Add it again.")
    except PermissionError:
        raise ConvertError("locked", "Windows won't let the app read this file",
                           "Close it in other programs, then try again.")
    except OSError:
        raise ConvertError("unreadable", "This file can't be read",
                           "If it is stored in OneDrive, open it once while online so it is saved on this laptop.")

    if b"%PDF-" in head[:1024]:
        return "pdf"
    if head.startswith(b"PK"):
        return _detect_zip(path)
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return _detect_ole(path)
    ext = path.suffix.lower()
    if ext in HTML_EXT:
        return "html"
    if _is_image(path):
        return "image"

    if ext == ".pdf" or ext in OFFICE_EXT or ext in IMAGE_EXT:
        raise damaged(path.name)
    raise ConvertError("type", "This type of file isn't supported",
                       "Add photos, PDF, Word, PowerPoint, Excel or web page files.")


def _detect_zip(path):
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
    except zipfile.BadZipFile:
        raise damaged(path.name)
    if any(n.startswith("word/") for n in names):
        return "word"
    if any(n.startswith("ppt/") for n in names):
        return "slides"
    if any(n.startswith("xl/") for n in names):
        return "sheet"
    raise ConvertError("type", "This type of file isn't supported",
                       "Add photos, PDF, Word, PowerPoint, Excel or web page files.")


def _detect_ole(path):
    import olefile
    try:
        with olefile.OleFileIO(str(path)) as ole:
            if ole.exists("EncryptedPackage"):
                return {".ppt": "slides", ".xls": "sheet"}.get(path.suffix.lower()[:4], "word")
            if ole.exists("WordDocument"):
                return "word"
            if ole.exists("PowerPoint Document"):
                return "slides"
            if ole.exists("Workbook") or ole.exists("Book"):
                return "sheet"
    except ConvertError:
        raise
    except Exception:
        raise damaged(path.name)
    raise ConvertError("type", "This type of file isn't supported",
                       "Add photos, PDF, Word, PowerPoint, Excel or web page files.")


def _register_heif():
    from pillow_heif import register_heif_opener
    register_heif_opener()


def _is_image(path):
    from PIL import Image
    _register_heif()
    try:
        with Image.open(path) as im:
            im.size
        return True
    except Exception:
        return False


# ------------------------------------------------------------------- outputs

def free_name(folder, stem, ext):
    """A name that is not used yet, so an existing file is never replaced."""
    folder = Path(folder)
    out, n = folder / f"{stem}{ext}", 1
    while out.exists():
        out = folder / f"{stem} ({n}){ext}"
        n += 1
    return out


def _deliver(tmp, folder, stem, ext):
    """Move a finished file into place. Half-written files never reach the user."""
    out = free_name(folder, stem, ext)
    try:
        shutil.copyfile(tmp, out)
    except OSError as e:
        out.unlink(missing_ok=True)
        if getattr(e, "errno", None) == 28:
            raise ConvertError("disk", "The disk is full", "Free some space, then try again.")
        raise ConvertError("save", "Can't save in this folder",
                           "Choose another folder under “Save in”, such as Documents.")
    return str(out)


# ------------------------------------------------------------- photos to PDF

def _image_bytes(path):
    """Return (bytes, width, height, warning) for one photo, upright."""
    from PIL import Image, ImageFile, ImageOps
    _register_heif()
    raw = Path(path).read_bytes()
    warning = None
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception:
        ImageFile.LOAD_TRUNCATED_IMAGES = True
        try:
            im = Image.open(io.BytesIO(raw))
            im.load()
            warning = f"“{Path(path).name}” is damaged. Part of the photo may be missing."
        except Exception:
            raise damaged(Path(path).name)
        finally:
            ImageFile.LOAD_TRUNCATED_IMAGES = False

    turned = im.getexif().get(0x0112, 1) not in (0, 1)
    if im.format == "JPEG" and im.mode in ("RGB", "L") and not turned and not warning:
        return raw, im.width, im.height, None        # original quality, untouched

    fmt = im.format
    im = ImageOps.exif_transpose(im)
    if "A" in im.mode or "transparency" in im.info:
        rgba = im.convert("RGBA")
        im = Image.new("RGB", rgba.size, "white")
        im.paste(rgba, mask=rgba.getchannel("A"))
    elif im.mode not in ("RGB", "L"):
        im = im.convert("RGB")
    buf = io.BytesIO()
    if fmt in ("JPEG", "MPO", "HEIF", "WEBP"):
        im.save(buf, "JPEG", quality=93)
    else:
        im.save(buf, "PNG")
    return buf.getvalue(), im.width, im.height, warning


def photos_to_pdf(paths, folder, stem, progress=lambda done, total: None):
    import pymupdf
    warnings = []
    with pymupdf.open() as doc:
        for i, p in enumerate(paths):
            progress(i, len(paths))
            data, w, h, warn = _image_bytes(p)
            if warn:
                warnings.append(warn)
            size = A4 if h >= w else A4[::-1]
            page = doc.new_page(width=size[0], height=size[1])
            page.insert_image(page.rect + (MARGIN, MARGIN, -MARGIN, -MARGIN), stream=data)
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp) / "out.pdf"
            doc.save(t, garbage=3, deflate=True)
            out = _deliver(t, folder, stem, ".pdf")
    progress(len(paths), len(paths))
    return out, warnings


# ------------------------------------------------------- Word / slides to PDF

def _unlock_office(src, dst, password):
    """Copy src to dst, removing the password if there is one."""
    import msoffcrypto
    with open(src, "rb") as f:
        try:
            office = msoffcrypto.OfficeFile(f)
            encrypted = office.is_encrypted()
        except Exception:
            encrypted = False
        if not encrypted:
            shutil.copyfile(src, dst)
            return
        if not password:
            raise need_password()
        try:
            office.load_key(password=password)
            with open(dst, "wb") as out:
                office.decrypt(out)
        except Exception:
            raise need_password(wrong=True)


def used_fonts(path):
    """Fonts named directly in a .docx or .pptx file."""
    found = set()
    try:
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if re.fullmatch(r"word/(document|styles|header\d*|footer\d*)\.xml", n):
                    found |= set(re.findall(r'w:(?:ascii|cs)="([^"]+)"', z.read(n).decode("utf8", "ignore")))
                elif re.fullmatch(r"ppt/slides/slide\d+\.xml", n):
                    found |= set(re.findall(r'<a:(?:latin|cs)[^>]*typeface="([^"]+)"',
                                            z.read(n).decode("utf8", "ignore")))
                elif re.fullmatch(r"(word|ppt)/theme/theme1\.xml", n):
                    found |= set(re.findall(r'<a:latin[^>]*typeface="([^"]+)"',
                                            z.read(n).decode("utf8", "ignore")))
    except (zipfile.BadZipFile, OSError):
        pass
    return {f for f in found if f and not f.startswith("+")}


def office_to_pdf(path, folder, stem, kind, password=None, installed_fonts=None):
    from . import engines
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        ext = Path(path).suffix.lower()
        if ext not in OFFICE_EXT:
            ext = {"word": ".docx", "slides": ".pptx", "sheet": ".xlsx"}[kind]
        work = Path(tmp) / f"input{ext}"
        _unlock_office(path, work, password)
        made = engines.to_pdf(work, kind, Path(tmp))
        if not made or not _pdf_ok(made):
            raise damaged(Path(path).name)
        warnings = []
        if installed_fonts:
            have = {f.lower() for f in installed_fonts}
            missing = sorted(f for f in used_fonts(work) if f.lower() not in have)
            if missing:
                warnings.append("Font not on this laptop: " + ", ".join(missing[:4]) +
                                ". Check the layout, because lines may have moved.")
        return _deliver(made, folder, stem, ".pdf"), warnings


def _pdf_ok(path):
    import pymupdf
    try:
        with pymupdf.open(path) as d:
            return len(d) > 0
    except Exception:
        return False


# --------------------------------------------------------------- PDF to Word

def _open_pdf(path, password):
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        doc = pymupdf.open(path, filetype="pdf")
        if doc.needs_pass:
            if not password:
                raise need_password()
            if not doc.authenticate(password):
                raise need_password(wrong=True)
        if len(doc) == 0:
            raise damaged(Path(path).name)
    except ConvertError:
        raise
    except Exception:
        raise damaged(Path(path).name)
    return doc


def scanned_pages(doc):
    """Numbers (from 0) of pages that are pictures with no real text."""
    return [i for i, p in enumerate(doc) if not p.get_text().strip() and p.get_images()]


def _page_as_picture(docx, pdf_page):
    from docx.enum.section import WD_SECTION
    from docx.shared import Pt
    empty = len(docx.element.body) <= 1
    sec = docx.sections[0] if empty else docx.add_section(WD_SECTION.NEW_PAGE)
    w, h = pdf_page.rect.width, pdf_page.rect.height
    sec.page_width, sec.page_height = Pt(w), Pt(h)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Pt(18))
    png = io.BytesIO(pdf_page.get_pixmap(dpi=150).tobytes("png"))
    para = docx.add_paragraph()
    para.paragraph_format.space_after = para.paragraph_format.space_before = Pt(0)
    # a little under full height, so Word never pushes it to a second page
    scale = min((w - 36) / w, (h - 60) / h)
    para.add_run().add_picture(png, width=Pt(w * scale))


def _page_as_text(docx, pdf_page, lang):
    from docx.enum.section import WD_SECTION
    from . import ocr
    paragraphs = ocr.read_paragraphs(pdf_page, lang)
    if not paragraphs:
        return False
    if len(docx.element.body) > 1:
        docx.add_section(WD_SECTION.NEW_PAGE)
    for p in paragraphs:
        docx.add_paragraph(p)
    return True


def _list_pages(numbers):
    n = [str(i + 1) for i in numbers]
    return ("page " if len(n) == 1 else "pages ") + ", ".join(n[:8]) + (" and more" if len(n) > 8 else "")


def pdf_to_word(path, folder, stem, password=None, progress=lambda done, total: None, ocr_lang=None):
    import logging
    from docx import Document
    doc = _open_pdf(path, password)
    warnings = []
    with doc:
        total = len(doc)
        scans = scanned_pages(doc)
        if len(scans) == total and not ocr_lang:
            raise ConvertError("scan", "This PDF is a scan",
                               "Its pages are photos. Turn on “Read text in scanned pages” and try again.")
        if doc.is_repaired:
            warnings.append("This PDF was damaged and has been repaired. Check that every page is there.")

        from pdf2docx import Converter
        logging.disable(logging.CRITICAL)
        cv = Converter(str(path), password=password)
        try:
            opts = cv.default_settings
            as_picture = set(scans)
            try:
                if len(as_picture) < total:
                    cv.load_pages(pages=[i for i in range(total) if i not in as_picture])
                    cv.parse_document(**opts)
            except Exception:
                raise ConvertError("layout", "This PDF's layout couldn't be read",
                                   "Open it, choose Print, then “Microsoft Print to PDF”, and convert that new copy.")
            out = Document()
            failed, read = [], []
            for i in range(total):
                progress(i, total)
                if i not in as_picture:
                    before = len(out.element.body)
                    page = cv.pages[i]
                    try:
                        page.parse(**opts)
                        if not page.finalized:
                            raise ValueError("page not parsed")
                        page.make_docx(out)
                        continue
                    except Exception:
                        # drop whatever part of the page was written, keep the section settings
                        for el in list(out.element.body)[max(before - 1, 0):-1]:
                            out.element.body.remove(el)
                        failed.append(i)
                elif ocr_lang and _page_as_text(out, doc[i], ocr_lang):
                    read.append(i)
                    continue
                _page_as_picture(out, doc[i])
        finally:
            cv.close()
            logging.disable(logging.NOTSET)
        scans = [i for i in scans if i not in read]
        if read:
            warnings.append(f"Text on scanned {_list_pages(read)} was read from the picture. Check it for mistakes.")
        if failed and len(failed) + len(scans) == total:
            raise ConvertError("layout", "This PDF's layout couldn't be read",
                               "Open it, choose Print, then “Microsoft Print to PDF”, and convert that new copy.")
        if scans:
            warnings.append(f"Scanned {_list_pages(scans)} added as a picture, so that text can't be edited.")
        if failed:
            warnings.append(f"Complex layout: {_list_pages(failed)} added as a picture, so that text can't be edited.")
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp) / "out.docx"
            out.save(t)
            result = _deliver(t, folder, stem, ".docx")
    progress(total, total)
    return result, warnings

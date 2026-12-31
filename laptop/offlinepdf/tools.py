"""Every tool in the app: what it is called, which files it takes, its choices, and the work itself."""
import base64
import difflib
import io
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import core, engines, ocr
from .core import ConvertError, _deliver, _list_pages, _open_pdf, free_name


class Ctx:
    """What a tool needs to know about one run, and what it wants to tell the person."""

    def __init__(self, folder, stem, passwords=None, fonts=None, progress=None):
        self.folder, self.stem, self.fonts = folder, stem, fonts
        self.passwords = passwords or {}
        self.progress = progress or (lambda done, total: None)
        self.notes, self.warnings = [], []

    def open(self, path):
        try:
            doc = _open_pdf(path, self.passwords.get(str(path)))
        except ConvertError as e:
            e.path = str(path)
            raise
        if doc.is_repaired:
            self.warnings.append(f"“{Path(path).name}” was damaged and has been repaired. Check that every page is there.")
        return doc

    def save(self, doc, suffix="", **kw):
        """Save a PDF next to the original under a new name."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            t = Path(tmp) / "out.pdf"
            doc.save(t, **{"garbage": 3, "deflate": True, **kw})
            return _deliver(t, self.folder, self.stem + suffix, ".pdf")

    def many(self, suffix):
        """A new folder for results that are more than one file."""
        d = free_name(self.folder, self.stem + suffix, "")
        try:
            d.mkdir()
        except OSError:
            raise ConvertError("save", "Can't save in this folder",
                               "Choose another folder under “Save in”, such as Documents.")
        return d


def pages_from(text, total):
    """'1-3, 5, 8-' becomes [[0,1,2],[4],[7,...]]."""
    groups = []
    for part in re.split(r"[,;\s]+(?![-–])", re.sub(r"\s*[-–]\s*", "-", (text or "").strip())):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)(-?)(\d*)", part)
        if not m or part == "-":
            raise ConvertError("pages", "Those page numbers aren't clear", "Write them like this: 1-3, 5, 8-10")
        a = int(m[1] or 1)
        b = int(m[3] or total) if m[2] else a
        if not (1 <= a <= total and 1 <= b <= total):
            raise ConvertError("pages", "That page isn't in this file", f"This file has pages 1 to {total}.")
        groups.append(list(range(a - 1, b)) if a <= b else list(range(a - 1, b - 2, -1)))
    return groups


def some_pages(text, total):
    """The chosen pages in order, or all pages when the box is empty."""
    chosen = [p for g in pages_from(text, total) for p in g]
    return list(dict.fromkeys(chosen)) or list(range(total))


def _size(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


def _upright(page):
    if page.rotation:
        page.remove_rotation()
    if not page.is_wrapped:
        page.wrap_contents()


# ------------------------------------------------------------------ organise

def merge(paths, o, c):
    import pymupdf
    if len(paths) < 2:
        raise ConvertError("count", "Add at least two PDFs", "Then put them in the order you want.")
    with pymupdf.open() as out:
        toc = []
        for i, p in enumerate(paths):
            c.progress(i, len(paths))
            with c.open(p) as d:
                toc.append([1, Path(p).stem, len(out) + 1])
                out.insert_pdf(d)
        out.set_toc(toc)
        c.stem = Path(paths[0]).stem
        return [c.save(out, " - merged")]


def split(path, o, c):
    import pymupdf
    with c.open(path) as d:
        n = len(d)
        if o["how"] == "each":
            groups = [[i] for i in range(n)]
        elif o["how"] == "every":
            groups = [list(range(i, min(i + o["every"], n))) for i in range(0, n, o["every"])]
        else:
            groups = pages_from(o["pages"], n)
            if not groups:
                raise ConvertError("pages", "Which pages?", "Write them like this: 1-3, 5, 8-10")
        folder = c.many(" - split")
        out = []
        for k, g in enumerate(groups):
            c.progress(k, len(groups))
            with pymupdf.open() as new:
                for i in g:
                    new.insert_pdf(d, from_page=i, to_page=i)
                label = f"page {g[0] + 1}" if len(g) == 1 else f"pages {g[0] + 1}-{g[-1] + 1}"
                sub = Ctx(folder, c.stem)
                out.append(sub.save(new, f" - {label}"))
    return out


def extract(path, o, c):
    with c.open(path) as d:
        if not (o["pages"] or "").strip():
            raise ConvertError("pages", "Which pages do you want to keep?", "Write them like this: 1-3, 5, 8-10")
        d.select(some_pages(o["pages"], len(d)))
        return [c.save(d, " - pages")]


def remove_pages(path, o, c):
    with c.open(path) as d:
        if not (o["pages"] or "").strip():
            raise ConvertError("pages", "Which pages should go?", "Write them like this: 1-3, 5, 8-10")
        gone = set(some_pages(o["pages"], len(d)))
        keep = [i for i in range(len(d)) if i not in gone]
        if not keep:
            raise ConvertError("pages", "That would remove every page", "Leave at least one page in the file.")
        d.select(keep)
        return [c.save(d, " - pages removed")]


def rotate(path, o, c):
    with c.open(path) as d:
        for i in some_pages(o["pages"], len(d)):
            d[i].set_rotation((d[i].rotation + int(o["turn"])) % 360)
        return [c.save(d, " - rotated")]


def organise(paths, o, c):
    """o['order'] lists {src, page, turn} in the order the person arranged."""
    import pymupdf
    docs = {}
    try:
        for p in paths:
            docs[str(p)] = c.open(p)
        with pymupdf.open() as out:
            for k, item in enumerate(o["order"]):
                c.progress(k, len(o["order"]))
                out.insert_pdf(docs[item["src"]], from_page=item["page"], to_page=item["page"])
                pg = out[-1]
                pg.set_rotation((pg.rotation + item["turn"]) % 360)
            c.stem = Path(paths[0]).stem
            return [c.save(out, " - organised")]
    finally:
        for d in docs.values():
            d.close()


def compress(path, o, c):
    dpi, quality = {"light": (200, 85), "normal": (150, 70), "strong": (96, 50)}[o["level"]]
    before = Path(path).stat().st_size
    with c.open(path) as d:
        d.rewrite_images(dpi_threshold=dpi + 20, dpi_target=dpi, quality=quality)
        try:
            d.subset_fonts()
        except Exception:
            pass                       # smaller fonts are a bonus, not a must
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            t = Path(tmp) / "out.pdf"
            d.save(t, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1)
            after = t.stat().st_size
            if after >= before * 0.98:
                raise ConvertError("small", "This file is already about as small as it can get",
                                   "No new file was made." if o["level"] == "strong"
                                   else "No new file was made. You can try the “Smallest file” setting.")
            c.notes.append(f"{_size(before)} is now {_size(after)}")
            return [_deliver(t, c.folder, c.stem + " - compressed", ".pdf")]


def repair(path, o, c):
    d = None
    try:
        d = c.open(path)
        broken = d.is_repaired
    except ConvertError as e:
        if e.code != "damaged":
            raise
        import pikepdf
        import pymupdf
        try:
            buf = io.BytesIO()
            with pikepdf.open(path) as p:
                p.save(buf)
            d, broken = pymupdf.open(stream=buf.getvalue(), filetype="pdf"), True
            if not len(d):
                raise ValueError
        except Exception:
            raise e
    with d:
        good = [i for i in range(len(d)) if _page_loads(d, i)]
        if not good:
            raise core.damaged(Path(path).name)
        lost = len(d) - len(good)
        if lost:
            d.select(good)
            c.warnings.append(f"{lost} of the pages could not be saved.")
        c.warnings = [w for w in c.warnings if "was damaged" not in w]
        c.notes.append(f"Recovered {len(good)} pages" if broken else "No damage was found. This is a clean copy.")
        return [c.save(d, " - repaired", garbage=4, clean=True)]


def _page_loads(d, i):
    try:
        d[i].get_pixmap(dpi=20)
        return True
    except Exception:
        return False


# ------------------------------------------------------------ convert to PDF

def photos_to_pdf(paths, o, c):
    c.stem = Path(paths[0]).stem + (f" and {len(paths) - 1} more" if len(paths) > 1 else "")
    out, warn = core.photos_to_pdf(paths, c.folder, c.stem, c.progress)
    c.warnings += warn
    return [out]


def office_to_pdf(path, o, c):
    out, warn = core.office_to_pdf(path, c.folder, c.stem, core.detect(path), c.passwords.get(str(path)), c.fonts)
    c.warnings += warn
    return [out]


def html_to_pdf(path, o, c):
    address = str(path)
    if not re.match(r"https?://", address):
        address = Path(path).resolve().as_uri()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        made = engines.html_to_pdf(address, Path(tmp))
        if not made or not core._pdf_ok(made):
            raise ConvertError("page", "This web page couldn't be saved", "Check the address and your internet, then try again."
                               if address.startswith("http") else "Open the file in a browser to check it, then try again.")
        return [_deliver(made, c.folder, c.stem, ".pdf")]


def scan_photos(paths, o, c):
    """Straighten photos of pages and make them look scanned."""
    import cv2
    import numpy as np
    import pymupdf
    c.stem = Path(paths[0]).stem + " - scan"
    missed = []
    with pymupdf.open() as doc:
        for i, p in enumerate(paths):
            c.progress(i, len(paths))
            data, _, _, warn = core._image_bytes(p)
            if warn:
                c.warnings.append(warn)
            img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            flat, found = _straighten(img, cv2, np)
            if not found:
                missed.append(Path(p).name)
            if o["look"] != "photo":
                flat = _clean(flat, o["look"], cv2, np)
            h, w = flat.shape[:2]
            ok, buf = cv2.imencode(".png" if o["look"] == "bw" else ".jpg", flat)
            size = core.A4 if h >= w else core.A4[::-1]
            page = doc.new_page(width=size[0], height=size[1])
            page.insert_image(page.rect, stream=buf.tobytes())
            if o["read"]:
                ocr.add_text_layer(page, o["lang"])
        if missed:
            c.warnings.append("Page edges weren't clear in " + ", ".join(missed[:4]) +
                              ", so the whole photo was used. A dark table behind the page helps.")
        return [c.save(doc)]


def _straighten(img, cv2, np):
    h, w = img.shape[:2]
    k = 800 / max(h, w)
    small = cv2.resize(img, None, fx=k, fy=k)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    whole = small.shape[0] * small.shape[1]
    best, area = None, 0.25 * whole
    otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    edges = cv2.dilate(cv2.Canny(gray, 50, 150), np.ones((3, 3), np.uint8), iterations=2)
    for mask in (otsu, edges):
        for shape in cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
            quad = cv2.approxPolyDP(shape, 0.02 * cv2.arcLength(shape, True), True)
            if len(quad) == 4 and cv2.isContourConvex(quad) and area < cv2.contourArea(quad) < .97 * whole:
                best, area = quad, cv2.contourArea(quad)
    if best is None:
        return img, False
    pts = best.reshape(4, 2).astype("float32") / k
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    tl, br, tr, bl = pts[s.argmin()], pts[s.argmax()], pts[d.argmin()], pts[d.argmax()]
    W = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    H = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    m = cv2.getPerspectiveTransform(np.array([tl, tr, br, bl], "float32"),
                                    np.array([[0, 0], [W, 0], [W, H], [0, H]], "float32"))
    return cv2.warpPerspective(img, m, (W, H)), True


def _clean(img, look, cv2, np):
    """Even out shadows; keep colour or go to black and white."""
    planes = []
    for ch in cv2.split(img):
        size = max(15, (max(img.shape[:2]) // 40) | 1)
        paper = cv2.medianBlur(cv2.dilate(ch, np.ones((7, 7), np.uint8)), min(size, 255))
        planes.append(cv2.normalize(255 - cv2.absdiff(ch, paper), None, 0, 255, cv2.NORM_MINMAX))
    out = cv2.merge(planes)
    if look == "bw":
        g = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        out = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    return out


# ---------------------------------------------------------- convert from PDF

def pdf_to_word(path, o, c):
    out, warn = core.pdf_to_word(path, c.folder, c.stem, c.passwords.get(str(path)), c.progress,
                                 o["lang"] if o["read"] else None)
    c.warnings += warn
    return [out]


def pdf_to_jpg(path, o, c):
    with c.open(path) as d:
        out = []
        if o["what"] == "inside":
            seen = {im[0] for p in d for im in p.get_images(full=True)}
            if not seen:
                raise ConvertError("none", "There are no pictures inside this PDF", "Choose “Each page as a picture” instead.")
            folder = c.many(" - pictures")
            for k, xref in enumerate(sorted(seen), 1):
                c.progress(k - 1, len(seen))
                im = d.extract_image(xref)
                if im:
                    f = folder / f"picture {k}.{im['ext']}"
                    f.write_bytes(im["image"])
                    out.append(str(f))
            return out
        chosen = some_pages(o["pages"], len(d))
        folder = c.many(" - JPG") if len(chosen) > 1 else Path(c.folder)
        for k, i in enumerate(chosen):
            c.progress(k, len(chosen))
            f = free_name(folder, f"{c.stem} - page {i + 1}", ".jpg")
            f.write_bytes(d[i].get_pixmap(dpi=int(o["dpi"]), alpha=False).tobytes("jpeg", jpg_quality=92))
            out.append(str(f))
    return out


def _text_blocks(page):
    return [b for b in page.get_text("dict")["blocks"]
            if b["type"] == 0 and any(s["text"].strip() for ln in b["lines"] for s in ln["spans"])]


def _columns(block):
    """Split a text block where its lines sit side by side, as in a table row. Yields (box, lines)."""
    groups = []
    for ln in block["lines"]:
        if not any(s["text"].strip() for s in ln["spans"]):
            continue
        x0, y0, x1, y1 = ln["bbox"]
        if groups:
            p = groups[-1][-1]["bbox"]
            if y0 > p[1] + (p[3] - p[1]) * .5 and x0 < p[2] and x1 > p[0]:
                groups[-1].append(ln)
                continue
        groups.append([ln])
    for g in groups:
        yield [f(ln["bbox"][k] for ln in g) for k, f in enumerate((min, min, max, max))], g


def pdf_to_slides(path, o, c):
    """Each page becomes a slide: its look as a background, its text as boxes that can be edited."""
    import pymupdf
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Emu, Pt
    with c.open(path) as d:
        first = d[0].rect
        fit = min(1, 4000 / max(first.width, first.height))
        show = Presentation()
        show.slide_width, show.slide_height = Pt(first.width * fit), Pt(first.height * fit)
        blank, pictures = show.slide_layouts[6], []
        for i in range(len(d)):
            c.progress(i, len(d))
            page = d[i]
            _upright(page)
            blocks = _text_blocks(page)
            if not blocks:
                pictures.append(i)
            k = min(first.width / page.rect.width, first.height / page.rect.height) * fit
            dx = (first.width * fit - page.rect.width * k) / 2
            dy = (first.height * fit - page.rect.height * k) / 2
            for b in blocks:
                page.add_redact_annot(b["bbox"], fill=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            slide = show.slides.add_slide(blank)
            slide.shapes.add_picture(io.BytesIO(page.get_pixmap(dpi=150).tobytes("png")),
                                     Pt(dx), Pt(dy), Pt(page.rect.width * k), Pt(page.rect.height * k))
            for (x0, y0, x1, y1), lines in (g for b in blocks for g in _columns(b)):
                box = slide.shapes.add_textbox(Pt(dx + x0 * k), Pt(dy + y0 * k), Pt((x1 - x0) * k * 1.06 + 6), Pt((y1 - y0) * k))
                tf = box.text_frame
                tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Emu(0)
                tf.word_wrap = True
                for j, ln in enumerate(lines):
                    para = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
                    for s in ln["spans"]:
                        r = para.add_run()
                        r.text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", s["text"])
                        r.font.size = Pt(max(1, round(s["size"] * k, 1)))
                        r.font.name = re.split(r"[-,]", s["font"].split("+")[-1])[0]
                        r.font.bold, r.font.italic = bool(s["flags"] & 16), bool(s["flags"] & 2)
                        r.font.color.rgb = RGBColor.from_string(f"{s['color'] & 0xFFFFFF:06X}")
        if pictures:
            c.warnings.append(f"Scanned {_list_pages(pictures)} came in as a picture. "
                              "Use “Read scanned PDF” first to select its text.")
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp) / "out.pptx"
            show.save(t)
            return [_deliver(t, c.folder, c.stem, ".pptx")]


def _cell(v):
    """Numbers as numbers, but keep roll numbers like 007 and long IDs exactly as written."""
    v = " ".join((v or "").split())
    plain = v.replace(",", "")
    if re.fullmatch(r"-?(0|[1-9]\d{0,14})(\.\d+)?", plain) and re.fullmatch(r"-?\d{1,3}(,\d{2,3})*(\.\d+)?|-?\d+(\.\d+)?", v):
        return float(plain) if "." in plain else int(plain)
    return v


def _loose_rows(page):
    """Rows and columns guessed from the gaps between words, for pages without table lines."""
    rows = {}
    for x0, y0, x1, y1, w, *_ in page.get_text("words"):
        key = next((k for k in rows if abs(k - (y0 + y1) / 2) < (y1 - y0) * 0.5), (y0 + y1) / 2)
        rows.setdefault(key, []).append((x0, x1, y1 - y0, w))
    for k in sorted(rows):
        cells, last = [], None
        for x0, x1, h, w in sorted(rows[k]):
            if last is not None and x0 - last < h * 1.2:
                cells[-1] += " " + w
            else:
                cells.append(w)
            last = x1
        yield cells


def pdf_to_excel(path, o, c):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    book = Workbook()
    book.remove(book.active)
    loose, empty = [], []

    def sheet(name, rows, head):
        ws = book.create_sheet(name)
        widths = Counter()
        for r, row in enumerate(rows, 1):
            for col, v in enumerate(row, 1):
                cell = ws.cell(r, col)
                v = _cell(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", v or ""))
                cell.value = v
                if isinstance(v, str):
                    cell.data_type = "s"          # text starting with = stays text
                widths[col] = max(widths[col], min(60, len(str(v)) + 2))
                if head and r == 1:
                    cell.font = Font(bold=True)
        for col, w in widths.items():
            ws.column_dimensions[get_column_letter(col)].width = max(9, w)

    with c.open(path) as d:
        for i, page in enumerate(d):
            c.progress(i, len(d))
            tables = page.find_tables().tables
            for k, t in enumerate(tables, 1):
                sheet(f"Page {i + 1}" + (f" table {k}" if len(tables) > 1 else ""), t.extract(), True)
            if not tables:
                rows = list(_loose_rows(page))
                if rows:
                    sheet(f"Page {i + 1}", rows, False)
                    loose.append(i)
                else:
                    empty.append(i)
        if not book.worksheets:
            raise ConvertError("scan", "This PDF is a scan", "Use “Read scanned PDF” first, then convert the new file.")
    if loose:
        c.warnings.append(f"No table lines on {_list_pages(loose)}, so columns were guessed from the spacing.")
    if empty:
        c.warnings.append(f"No text on {_list_pages(empty)}.")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "out.xlsx"
        book.save(t)
        return [_deliver(t, c.folder, c.stem, ".xlsx")]


def pdf_to_markdown(path, o, c):
    import pymupdf
    parts, empty = [], []
    with c.open(path) as d:
        sizes = Counter()
        for p in d:
            for b in _text_blocks(p):
                for ln in b["lines"]:
                    for s in ln["spans"]:
                        sizes[round(s["size"])] += len(s["text"])
        body = sizes.most_common(1)[0][0] if sizes else 11
        heads = sorted((s for s in sizes if s > body * 1.15), reverse=True)[:4]
        for i, page in enumerate(d):
            c.progress(i, len(d))
            items = []
            tables = page.find_tables().tables
            for t in tables:
                items.append((t.bbox[1], t.to_markdown().strip()))
            links = [(pymupdf.Rect(k["from"]), k["uri"]) for k in page.get_links() if k.get("uri")]
            for b in _text_blocks(page):
                box = pymupdf.Rect(b["bbox"])
                if any(pymupdf.Rect(t.bbox).contains((box.tl + box.br) / 2) for t in tables):
                    continue
                items.append((box.y0, _md_block(b, heads, links, pymupdf)))
            if not items:
                empty.append(i)
            parts += [text for _, text in sorted(items, key=lambda x: x[0]) if text]
    if not parts:
        raise ConvertError("scan", "This PDF is a scan", "Use “Read scanned PDF” first, then convert the new file.")
    if empty:
        c.warnings.append(f"No text on {_list_pages(empty)}.")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "out.md"
        t.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
        return [_deliver(t, c.folder, c.stem, ".md")]


def _md_block(b, heads, links, pymupdf):
    lines = []
    for ln in b["lines"]:
        words = ""
        for s in ln["spans"]:
            t = s["text"]
            core_text = t.strip()
            if core_text:
                mark = core_text
                url = next((u for r, u in links if r.contains((pymupdf.Rect(s["bbox"]).tl + pymupdf.Rect(s["bbox"]).br) / 2)), None)
                if s["flags"] & 16 and round(s["size"]) not in heads:
                    mark = f"**{mark}**"
                if url:
                    mark = f"[{mark}]({url})"
                t = t.replace(core_text, mark, 1)
            words += t
        lines.append(words.strip())
    size = round(b["lines"][0]["spans"][0]["size"])
    if size in heads:
        return "#" * (heads.index(size) + 1) + " " + " ".join(lines)
    out = ""
    for ln in lines:
        bullet = re.match(r"[•●▪◦‣∙·]\s*(.*)", ln)
        if bullet:
            out += ("\n" if out else "") + "- " + bullet[1]
        elif re.match(r"\d+[.)]\s", ln):
            out += ("\n" if out else "") + ln
        else:
            out += (" " if out and not out.endswith("- ") else "") + ln
    return out


def pdf_to_pdfa(path, o, c):
    with c.open(path) as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        d.save(Path(tmp) / "in.pdf", garbage=3)
        made = engines.to_pdfa(Path(tmp))
        if not made or not core._pdf_ok(made):
            raise ConvertError("pdfa", "This file couldn't be changed to PDF/A", "Try “Repair PDF” first, then try again.")
        return [_deliver(made, c.folder, c.stem + " - PDFA", ".pdf")]


# ---------------------------------------------------------------------- edit

def _stamp(o, doc_w):
    """A one-page PDF holding only the watermark, so it can be placed at any angle."""
    import pymupdf
    s = pymupdf.open()
    if o["kind"] == "image":
        if not o.get("image"):
            raise ConvertError("choice", "Choose a picture first", "Use the “Picture” button in the settings.")
        from PIL import Image
        try:
            im = Image.open(o["image"]).convert("RGBA")
        except Exception:
            raise core.damaged(Path(o["image"]).name)
        im.thumbnail((1600, 1600))
        im.putalpha(im.getchannel("A").point(lambda a: int(a * o["strength"] / 100)))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        p = s.new_page(width=im.width, height=im.height)
        p.insert_image(p.rect, stream=buf.getvalue())
        return s, p.rect
    text = (o.get("text") or "").strip()
    if not text:
        raise ConvertError("choice", "Write the watermark text first", "Fill in the “Text” box in the settings.")
    p = s.new_page(width=200 + 80 * len(text), height=200)
    p.insert_htmlbox(p.rect, f'<p style="white-space:nowrap">{_esc(text)}</p>', opacity=o["strength"] / 100,
                     css=f"p {{font-family:sans-serif;font-weight:bold;font-size:60px;color:{o['color']};margin:0}}")
    r = pymupdf.Rect()
    for b in p.get_text("blocks"):
        r |= pymupdf.Rect(b[:4])
    return s, r


def _esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def watermark(path, o, c):
    import pymupdf
    with c.open(path) as d:
        stamp, clip = _stamp(o, d[0].rect.width)
        angle = int(o["angle"])
        for i in some_pages(o["pages"], len(d)):
            page = d[i]
            _upright(page)
            r = page.rect
            if o["place"] == "tile":
                w = r.width / 3
                spots = [((x + .5) * w, (y + .5) * w) for x in range(3) for y in range(int(r.height / w) + 1)]
                w *= .85
            else:
                w = r.width * (.75 if o["place"] == "middle" else .3)
                edge = 20 + w * (.36 if angle else .12)       # a slanted mark needs more room
                spots = [{"middle": (r.width / 2, r.height / 2), "top": (r.width - w / 2 - 20, edge),
                          "bottom": (r.width - w / 2 - 20, r.height - edge)}[o["place"]]]
            for x, y in spots:
                page.show_pdf_page(pymupdf.Rect(x - w / 2, y - w / 2, x + w / 2, y + w / 2), stamp, 0,
                                   clip=clip, rotate=angle, overlay=True)
        return [c.save(d, " - watermark")]


def page_numbers(path, o, c):
    import pymupdf
    with c.open(path) as d:
        chosen = some_pages(o["pages"], len(d))
        last = o["start"] + len(chosen) - 1
        for k, i in enumerate(chosen):
            page = d[i]
            _upright(page)
            n = o["start"] + k
            text = {"1": f"{n}", "p": f"Page {n}", "of": f"Page {n} of {last}", "-": f"- {n} -"}[o["style"]]
            w = pymupdf.get_text_length(text, "helv", o["size"])
            v, h = o["place"].split()
            x = {"left": 36, "middle": (page.rect.width - w) / 2, "right": page.rect.width - 36 - w}[h]
            page.insert_text((x, 30 if v == "top" else page.rect.height - 22), text, fontname="helv", fontsize=o["size"])
        return [c.save(d, " - numbered")]


def _rgb(c):
    return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)) if c else None


def apply_edits(path, o, c):
    """Things placed on the page by hand: text, pictures, shapes, drawings, signatures, form fields, blackouts."""
    import pymupdf
    with c.open(path) as d:
        redact, names = set(), set()
        for page in d:
            if page.rotation:
                page.remove_rotation()
        names = {w.field_name for p in d for w in p.widgets()}
        for it in o["items"]:
            page = d[it["page"]]
            if not page.is_wrapped:
                page.wrap_contents()
            t, r = it["type"], pymupdf.Rect(it["rect"]) if it.get("rect") else None
            color, width = _rgb(it.get("color")), it.get("width", 2)
            if t == "text":
                box = pymupdf.Rect(r.x0, r.y0, max(r.x1, r.x0 + 20) + 4, max(r.y1, page.rect.y1))
                page.insert_htmlbox(box, "<p>" + _esc(it["text"]).replace("\n", "<br/>") + "</p>",
                                    css=f"p {{font-family:sans-serif;font-size:{it['size']}px;color:{it['color']};margin:0;"
                                        f"font-weight:{'bold' if it.get('bold') else 'normal'}}}")
            elif t == "image":
                page.insert_image(r, stream=base64.b64decode(it["data"]))
            elif t == "box":
                page.draw_rect(r, color=color, width=width)
            elif t == "oval":
                page.draw_oval(r, color=color, width=width)
            elif t == "line":
                page.draw_line(it["points"][0], it["points"][1], color=color, width=width)
            elif t == "highlight":
                page.draw_rect(r, color=None, fill=color, fill_opacity=.4, stroke_opacity=0)
            elif t == "cover":
                page.draw_rect(r, color=(1, 1, 1), fill=(1, 1, 1))
            elif t == "draw":
                page.draw_polyline(it["points"], color=color, width=width, lineCap=1, lineJoin=1)
            elif t == "redact":
                page.add_redact_annot(r, fill=(0, 0, 0))
                redact.add(it["page"])
            elif t in ("field_text", "field_check"):
                w = pymupdf.Widget()
                w.rect, n = r, 1
                w.field_name = it.get("name") or "field"
                while w.field_name in names:
                    n += 1
                    w.field_name = f"{it.get('name') or 'field'} {n}"
                names.add(w.field_name)
                w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT if t == "field_text" else pymupdf.PDF_WIDGET_TYPE_CHECKBOX
                w.border_color, w.border_width = (.4, .4, .4), 1
                if t == "field_text":
                    w.text_fontsize = 0
                    if r.height > 40:
                        w.field_flags = pymupdf.PDF_TX_FIELD_IS_MULTILINE
                page.add_widget(w)
            elif t == "fill":
                for w in page.widgets():
                    if w.xref == it["xref"]:
                        w.field_value = it["value"]
                        w.update()
        words = [w.strip() for w in (o.get("find") or "").split(",") if w.strip()]
        found = 0
        for i, page in enumerate(d):
            for w in words:
                for hit in page.search_for(w):
                    trim = hit.height * .22          # letters that only touch the box are removed too, so stay clear of the next line
                    page.add_redact_annot(hit + (.3, trim, -.3, -trim), fill=(0, 0, 0))
                    redact.add(i)
                    found += 1
        if words:
            c.notes.append(f"Removed {found} matches for {', '.join(words)}" if found else f"No matches for {', '.join(words)}")
            blank = core.scanned_pages(d)
            if blank:
                c.warnings.append(f"Scanned {_list_pages(blank)} can't be searched. Cover the words there by hand.")
        for i in redact:
            d[i].apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
        if redact:
            d.scrub(redactions=False, reset_fields=False, reset_responses=False, attached_files=False,
                    embedded_files=False, remove_links=False)      # hidden copies: title, thumbnails, old text
        elif not o["items"]:
            raise ConvertError("choice", "Nothing to save yet", "Add something to a page first."
                               if not words else "None of those words are in this file.")
        return [c.save(d, o.get("suffix", " - edited"), garbage=4)]


def crop(path, o, c):
    import pymupdf
    with c.open(path) as d:
        for page in d:
            if page.rotation:
                page.remove_rotation()
        it = o["items"][-1] if o["items"] else None
        if not it:
            raise ConvertError("choice", "Draw the part to keep", "Drag a box on the page first.")
        src = d[it["page"]].rect
        f = [it["rect"][0] / src.width, it["rect"][1] / src.height, it["rect"][2] / src.width, it["rect"][3] / src.height]
        for i in (range(len(d)) if o["all"] else [it["page"]]):
            p = d[i]
            off, w, h = p.cropbox_position, p.rect.width, p.rect.height
            p.set_cropbox(pymupdf.Rect(off.x + f[0] * w, off.y + f[1] * h, off.x + f[2] * w, off.y + f[3] * h))
        c.notes.append("The cut parts are hidden, not deleted. Use “Redact PDF” for private details")
        return [c.save(d, " - cropped")]


def find_blanks(page):
    """Places in a printed form that look like blanks to fill in."""
    import pymupdf
    spots = []
    for x0, y0, x1, y1, w, *_ in page.get_text("words"):
        m = re.search(r"_{4,}", w)
        if m:
            per = (x1 - x0) / len(w)
            spots.append([x0 + m.start() * per, y0, x0 + m.end() * per, y1])
    for g in page.get_drawings():
        r = pymupdf.Rect(g["rect"])
        if 7 <= r.width <= 20 and 7 <= r.height <= 20 and abs(r.width - r.height) < 3:
            spots.append([*r, "check"])
        elif r.width > 60 and r.height < 1.5 and not page.get_text(clip=(r.x0, r.y0 - 13, r.x1, r.y0 - 1)).strip():
            spots.append([r.x0, r.y0 - 15, r.x1, r.y0])
    return spots


# ------------------------------------------------------------------ security

def protect(path, o, c):
    import pymupdf
    if len(o["new"] or "") < 4:
        raise ConvertError("choice", "Use a longer password", "Write at least 4 letters or numbers.")
    if o["new"] != o["again"]:
        raise ConvertError("choice", "The two passwords are different", "Type the same password in both boxes.")
    with c.open(path) as d:
        out = [c.save(d, " - protected", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=o["new"], owner_pw=o["new"])]
    c.notes.append("Keep the password safe. Nobody can open the new file without it")
    return out


def unlock(path, o, c):
    with c.open(path) as d:
        if not d.metadata.get("encryption"):
            raise ConvertError("none", "This file has no password", "You can use it as it is.")
        return [c.save(d, " - unlocked")]


# -------------------------------------------------------------- read & study

def ocr_pdf(path, o, c):
    with c.open(path) as d:
        scans = list(range(len(d))) if o["all"] else core.scanned_pages(d)
        if not scans:
            raise ConvertError("none", "This PDF already has text you can select", "There are no scanned pages to read.")
        empty = []
        for k, i in enumerate(scans):
            c.progress(k, len(scans))
            if not ocr.add_text_layer(d[i], o["lang"]):
                empty.append(i)
        if len(empty) == len(scans):
            raise ConvertError("none", "No readable text was found", "Check the language, or try a clearer scan.")
        if empty:
            c.warnings.append(f"No readable text on {_list_pages(empty)}.")
        c.notes.append(f"Read {len(scans) - len(empty)} pages. You can now search and copy the text")
        return [c.save(d, " - searchable")]


def compare(paths, o, c):
    import pymupdf
    if len(paths) != 2:
        raise ConvertError("count", "Add exactly two PDFs", "Put the older one first.")
    with c.open(paths[0]) as a, c.open(paths[1]) as b, pymupdf.open() as out:
        for d in (a, b):
            for p in d:
                _upright(p)
        wa, wb = ([(i, pymupdf.Rect(w[:4]), w[4]) for i, p in enumerate(d) for w in p.get_text("words", sort=True)] for d in (a, b))
        if not wa or not wb:
            raise ConvertError("scan", "One of these files is a scan", "Use “Read scanned PDF” on it first.")
        gone = added = 0
        match = difflib.SequenceMatcher(None, [w[2] for w in wa], [w[2] for w in wb], autojunk=False)
        for tag, i1, i2, j1, j2 in match.get_opcodes():
            if tag == "equal":
                continue
            for i, r, _ in wa[i1:i2]:
                a[i].draw_rect(r, color=None, fill=(.9, .25, .2), fill_opacity=.35, stroke_opacity=0)
            for i, r, _ in wb[j1:j2]:
                b[i].draw_rect(r, color=None, fill=(.1, .65, .35), fill_opacity=.35, stroke_opacity=0)
            gone, added = gone + i2 - i1, added + j2 - j1
        for i in range(max(len(a), len(b))):
            ra = a[i].rect if i < len(a) else b[i].rect
            rb = b[i].rect if i < len(b) else a[i].rect
            page = out.new_page(width=ra.width + rb.width + 30, height=max(ra.height, rb.height) + 34)
            left, right = (10, 30, 10 + ra.width, 30 + ra.height), (20 + ra.width, 30, 20 + ra.width + rb.width, 30 + rb.height)
            page.insert_text((12, 20), "Older file: words removed or changed are red", fontsize=11)
            page.insert_text((right[0] + 2, 20), "Newer file: words added or changed are green", fontsize=11)
            for d, box in ((a, left), (b, right)):
                if i < len(d):
                    page.show_pdf_page(pymupdf.Rect(box), d, i)
                page.draw_rect(pymupdf.Rect(box), color=(.7, .7, .7), width=.5)
        c.notes.append("The words are the same in both files" if not gone + added
                       else f"{gone} words removed or changed, {added} words added or changed")
        c.stem = Path(paths[1]).stem
        return [c.save(out, " - compared")]


STOP = set("""a an the and or but if of to in on at by for with from as is are was were be been being it its this that these those
he she they we you i his her their our your not no do does did has have had can could will would should may might than then so
such which who whom what when where how why also into over under about between through during each other more most some any all
है हैं था थे थी का की के को में से पर और या यह वह ये वे एक भी ने कि तो ही हो कर करने किया गया
છે છું હતો હતી હતા અને કે માં થી પર આ તે એક પણ ને ના ની નો નું""".split())


BULLET = re.compile(r"\s*([•▪◦●*–-]|\(?(\d{1,3}|[a-zA-Z])[.)])\s+")
LANGUAGES = [("hi", "Hindi"), ("gu", "Gujarati"), ("en", "English")]


def _paragraphs(page):
    """The page's text in pieces that belong together: (box, text, first letter's look, line boxes)."""
    out = []
    for block in _text_blocks(page):
        for box, lines in _columns(block):
            part = []
            for ln in lines:
                if abs(ln["dir"][1]) > .01 or ln["dir"][0] < 0:              # slanted or upright text stays as it is
                    continue
                spans = [s for s in ln["spans"] if s["text"].strip()]
                item = (ln["bbox"], "".join(s["text"] for s in ln["spans"]).strip(), max(spans, key=lambda s: len(s["text"])))
                last = part[-1] if part else None
                if last and (BULLET.match(item[1]) or abs(item[2]["size"] - last[2]["size"]) > .15 * last[2]["size"]
                             or last[0][2] < box[2] - .25 * (box[2] - box[0]) and re.search(r"[.!?।:]$", last[1])):
                    out.append(part)
                    part = []
                part.append(item)
            if part:
                out.append(part)
    return out


def _paper(shot, r):
    """The most common colour in a part of a page picture."""
    box = r.irect & shot.irect
    if box.is_empty:
        return 1, 1, 1
    seen = Counter(shot.pixel(x, y) for x in range(box.x0, box.x1, 2) for y in range(box.y0, box.y1))
    return tuple(v / 255 for v in seen.most_common(1)[0][0])


def translate_pdf(path, o, c):
    """Puts the translation where the old text was, in the same size and colour."""
    import pymupdf
    from . import translate
    want = o["to"]
    with c.open(path) as d:
        chosen, jobs, empty = some_pages(o["pages"], len(d)), [], []
        scans = set(core.scanned_pages(d)) & set(chosen)
        for i in chosen:
            page = d[i]
            _upright(page)
            if i in scans and o["read"]:
                ocr.add_text_layer(page, o["lang"])
            found = _paragraphs(page)
            if not found:
                empty.append(i)
            for part in found:
                text = re.sub(r"([a-z])- (?=[a-z])", r"\1", " ".join(p[1] for p in part))
                mark = BULLET.match(text)
                body = text[mark.end():] if mark else text
                have = translate.language(re.sub(r"\S+@\S+|https?://\S+|www\.\S+", "", body))
                if i in scans and not re.search("[A-Za-z]{3}|[\u0900-\u0aff]{2}", body):
                    continue                              # lines of a table, misread as letters
                if have and have != want:
                    jobs.append((i, part, mark.group().strip() if mark else "", body, have))
        if not jobs:
            if empty and len(empty) == len(chosen):
                raise ConvertError("none", "No readable text was found", "If this is a scan, switch on “Read text in scanned pages”.")
            raise ConvertError("none", f"This PDF is already in {translate.NAMES[want]}", "Choose another language to translate into.")
        new, done = {}, 0
        for have in sorted({j[4] for j in jobs}):
            mine = [k for k, j in enumerate(jobs) if j[4] == have]
            got = translate.translate([jobs[k][3] for k in mine], have, want, lambda a, b: c.progress(done + len(mine) * a // max(b, 1), len(jobs)))
            new.update(zip(mine, got))
            done += len(mine)
        small = set()
        for i in sorted({j[0] for j in jobs}):
            page, here = d[i], [(k, j) for k, j in enumerate(jobs) if j[0] == i]
            shot = page.get_pixmap(dpi=72, alpha=False) if i in scans else None
            boxes = [pymupdf.Rect(ln[0]) for part in _paragraphs(page) for ln in part]
            edges = [pymupdf.Rect(r) for t in page.find_tables() for r in t.cells if r] if page.get_drawings() else []
            for _, j in here:
                for box, *_ in j[1]:
                    r = pymupdf.Rect(box)
                    if shot:                                     # cover the picture of the words with the paper's own colour
                        r += (-2, -r.height * .12, 2, r.height * .28)
                        page.add_redact_annot(r, fill=_paper(shot, r))
                    else:
                        page.add_redact_annot(r + (0, r.height * .22, 0, -r.height * .22), fill=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS if i in scans else pymupdf.PDF_REDACT_IMAGE_NONE,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            for k, (_, part, mark, _, _) in here:
                r, look = pymupdf.Rect(part[0][0]), part[0][2]
                for box, *_ in part:
                    r |= pymupdf.Rect(box)
                middle = len(part) < 4 and abs((r.x0 + r.x1) - page.rect.width) < 12 and r.x0 > page.rect.width * .15
                size = look["size"] if i not in scans else sum(p[0][3] - p[0][1] for p in part) / len(part) * .95
                cell = next((e for e in edges if e.contains((r.x0 + 1, (r.y0 + r.y1) / 2)) and e.width < page.rect.width * .95), None)
                beside = [b.x0 for b in boxes if b.x0 >= r.x1 - 1 and b.y0 < r.y1 and b.y1 > r.y0]
                below = [b.y0 for b in boxes if b.y0 >= r.y1 - 2 and b.x0 < r.x1 and b.x1 > r.x0]
                right = min(beside + [cell.x1 if cell else max(r.x1, page.rect.width - max(30, min(r.x0, 72)))]) - 2
                bottom = min(below + [cell.y1 if cell else page.rect.height - 18])
                room = pymupdf.Rect(page.rect.width - right if middle else r.x0, r.y0, right, max(bottom, r.y1 + 1))
                if len(part) > 1 and not middle:
                    room.x1 = max(r.x1 + 2, min(right, r.x1 + r.width * .05))
                bold = look["flags"] & 16 or "bold" in look["font"].lower()
                css = (f"p {{font-family:sans-serif;font-size:{size:.1f}px;line-height:1.2;color:#{look['color']:06x};margin:0;"
                       f"font-weight:{'bold' if bold else 'normal'};text-align:{'center' if middle else 'left'}}}")
                _, scale = page.insert_htmlbox(room, f"<p>{_esc((mark + ' ' + new[k]).strip())}</p>", css=css, scale_low=0)
                if scale < .7:
                    small.add(i)
        if small:
            c.warnings.append(f"The translation is longer than the space on {_list_pages(sorted(small))}, so the letters there are small.")
        if scans and not o["read"]:
            c.warnings.append(f"Scanned {_list_pages(sorted(scans))} stayed as they are.")
        c.notes.append("Translated on this computer. Check names, numbers and important sentences")
        try:
            d.subset_fonts()
        except Exception:
            pass                                          # only makes the file larger
        return [c.save(d, f" - {translate.NAMES[want]}")]


def _ask_ai(text, count, c):
    """A summary written by the AI model in Ollama, a free program that runs on this same computer."""
    import json
    import urllib.error
    import urllib.request
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # never leaves this computer

    def ask(where, body=None, wait=5):
        q = urllib.request.Request(OLLAMA + where, json.dumps(body).encode() if body else None, {"Content-Type": "application/json"})
        with direct.open(q, timeout=wait) as r:
            return json.load(r)
    try:
        have = ask("/api/tags").get("models", [])
    except (OSError, ValueError):
        raise ConvertError("ai", "The AI helper isn't running", "It needs Ollama, a free program from ollama.com that works without internet once set up. "
                           "Start Ollama and try again, or choose “Pick the main sentences”.")
    # models marked cloud would send the file over the internet
    names = [m["name"] for m in have if not m.get("remote_host") and "cloud" not in m["name"] and not re.search("embed|bge|minilm", m["name"])]
    if not names:
        raise ConvertError("ai", "Ollama has no model on this computer yet", "Open Command Prompt while online and type: ollama pull gemma3:4b")

    def write(what):
        try:
            got = ask("/api/generate", {"model": names[0], "prompt": what, "stream": False, "options": {"temperature": .2, "num_ctx": 8192}}, 1200)
        except (OSError, ValueError):
            raise ConvertError("ai", "The AI helper stopped before it was done", "This computer may be short of memory. Try a smaller model in Ollama, "
                               "or choose “Pick the main sentences”.")
        return re.sub(r"(?s)<think>.*?</think>", "", got.get("response", "")).strip()
    parts = [text[k:k + 9000] for k in range(0, len(text), 9000)]
    notes = []
    for k, p in enumerate(parts):
        c.progress(k, len(parts) + 1)
        if len(parts) > 1:
            notes.append(write("List the most important facts of this part of a document, in its own language. Use only what the text says.\n\n" + p))
    c.progress(len(parts), len(parts) + 1)
    said = write(f"Summarise the text below for a student in {count} short bullet points, in the same language as the text. Use only what the text says. "
                 "Start every point with '- ' and write nothing else.\n\n" + ("\n".join(notes)[:20000] if notes else text))
    points = [re.sub(r"^\s*([-*•]|\d+[.)])\s*", "", ln).replace("**", "").strip() for ln in said.splitlines() if ln.strip()]
    if not points:
        raise ConvertError("ai", "The AI helper gave no answer", "Try again, or choose “Pick the main sentences”.")
    return points, names[0]


OLLAMA = "http://127.0.0.1:11434"


def key_points(path, o, c):
    """Picks the sentences that carry the most repeated ideas, or lets a local AI model write the summary."""
    from docx import Document
    if o.get("how") == "ai":
        with c.open(path) as d:
            text = "\n".join(p.get_text(sort=True) for p in d).strip()
        if len(text) < 200:
            raise ConvertError("none", "There isn't enough text to summarise", "If this PDF is a scan, use “Read scanned PDF” first.")
        points, model = _ask_ai(text, o["count"], c)
        doc = Document()
        doc.add_heading(f"Summary: {Path(path).stem}", 1)
        for p in points:
            doc.add_paragraph(p, style="List Bullet")
        c.notes.append(f"Written by {model} on this computer. AI can make mistakes, so check it against the file")
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp) / "out.docx"
            doc.save(t)
            return [_deliver(t, c.folder, c.stem + " - summary", ".docx")]
    with c.open(path) as d:
        sents = []
        for i, p in enumerate(d):
            for b in p.get_text("blocks", sort=True):
                text = " ".join(b[4].replace("-\n", "").split())
                sents += [(i, s.strip()) for s in re.split(r"(?<=[.!?।])\s+(?=\S)", text) if 6 <= len(s.split()) <= 60]
    if len(sents) < 3:
        raise ConvertError("none", "There isn't enough text to pick from",
                           "If this PDF is a scan, use “Read scanned PDF” first.")
    norm = [[w for w in re.findall(r"[^\W\d_][\w\u0900-\u097f\u0a80-\u0aff]+", s.lower()) if w not in STOP] for _, s in sents]
    freq = Counter(w for ws in norm for w in set(ws))
    score = [sum(freq[w] for w in set(ws)) / (len(ws) + 4) if ws else 0 for ws in norm]
    want, picked = min(int(o["count"]), len(sents)), []
    for k in sorted(range(len(sents)), key=lambda k: -score[k]):
        if len(picked) == want:
            break
        mine = set(norm[k])
        if all(len(mine & set(norm[j])) < .6 * max(1, len(mine)) for j in picked):      # skip near repeats
            picked.append(k)
    doc = Document()
    doc.add_heading(f"Key points: {Path(path).stem}", 1)
    for k in sorted(picked):
        doc.add_paragraph(f"{sents[k][1]} (page {sents[k][0] + 1})", style="List Bullet")
    c.notes.append("These are sentences copied from your file, chosen by how often their ideas repeat")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "out.docx"
        doc.save(t)
        return [_deliver(t, c.folder, c.stem + " - key points", ".docx")]


# ------------------------------------------------------------------ workflow

def workflow(path, o, c):
    """Runs several tools one after another and keeps only the last result."""
    if not o["steps"]:
        raise ConvertError("choice", "Add a step first", "Choose what should happen to your files, in order.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        now = Path(path)
        for k, step in enumerate(o["steps"]):
            c.progress(k, len(o["steps"]))
            tool = TOOLS[step["tool"]]
            room = Path(tmp) / str(k)
            room.mkdir()
            sub = Ctx(room, "file", {str(now): c.passwords.get(str(path))}, c.fonts)
            try:
                now = Path(tool.run(now, {**tool.defaults(), **step["opts"]}, sub)[0])
            except ConvertError as e:
                if e.code == "small":
                    continue                        # nothing to shrink is not a failure here
                if e.code != "password":
                    e.title = f"Step {k + 1} ({tool.name}): {e.title}"
                e.path = str(path)
                raise
            c.notes += sub.notes
            c.warnings += sub.warnings
        if now == Path(path):
            raise ConvertError("small", "Nothing needed changing", "No new file was made.")
        return [_deliver(now, c.folder, c.stem + " - done", now.suffix)]


# ------------------------------------------------------------- the tool list

@dataclass
class Opt:
    key: str
    label: str
    kind: str                       # choice, text, password, number, check, file, color
    default: object = ""
    choices: list = None
    when: tuple = None              # (other key, values that show this one)
    hint: str = ""


@dataclass
class Tool:
    id: str
    group: str
    name: str
    blurb: str
    kinds: tuple
    run: object
    opts: list = field(default_factory=list)
    together: bool = False          # one result from all files, instead of one each
    editor: str = None              # which hand editor to open
    button: str = "Start"

    def defaults(self):
        return {o.key: o.default for o in self.opts}


PAGES = Opt("pages", "Pages", "text", hint="Empty means all pages. Example: 1-3, 5")
LANG = Opt("lang", "Language in the pages", "choice", "eng", ocr.LANGS)
ORG, TO, FROM, EDIT, SAFE, READ = ("Organise pages", "Convert to PDF", "Convert from PDF", "Edit", "Security", "Read and study")
GROUPS = [TO, FROM, ORG, EDIT, SAFE, READ]
P = ("pdf",)

_all = [
    Tool("photos", TO, "Photos to PDF", "JPG, PNG and iPhone photos", ("image",), photos_to_pdf, together=True, button="Make PDF"),
    Tool("scan", TO, "Scan to PDF", "Straighten photos of pages", ("image",), scan_photos, [
        Opt("look", "Look", "choice", "colour", [("colour", "Clean, in colour"), ("bw", "Black and white"), ("photo", "Keep as photo")]),
        Opt("read", "Make the text searchable", "check", False),
        Opt("lang", LANG.label, "choice", "eng", ocr.LANGS, ("read", (True,)))], together=True, button="Make scan"),
    Tool("word", TO, "Word to PDF", "DOC and DOCX files", ("word",), office_to_pdf, button="Convert"),
    Tool("slides", TO, "PowerPoint to PDF", "PPT and PPTX files", ("slides",), office_to_pdf, button="Convert"),
    Tool("sheet", TO, "Excel to PDF", "XLS and XLSX files", ("sheet",), office_to_pdf, button="Convert"),
    Tool("html", TO, "Web page to PDF", "Saved pages or a web address", ("html",), html_to_pdf, button="Convert"),

    Tool("to_word", FROM, "PDF to Word", "Edit the text in Word", P, pdf_to_word, [
        Opt("read", "Read text in scanned pages", "check", True),
        Opt("lang", LANG.label, "choice", "eng", ocr.LANGS, ("read", (True,)))], button="Convert"),
    Tool("to_slides", FROM, "PDF to PowerPoint", "One slide for each page", P, pdf_to_slides, button="Convert"),
    Tool("to_excel", FROM, "PDF to Excel", "Tables into a spreadsheet", P, pdf_to_excel, button="Convert"),
    Tool("to_jpg", FROM, "PDF to JPG", "Pages or pictures inside", P, pdf_to_jpg, [
        Opt("what", "Save", "choice", "pages", [("pages", "Each page as a picture"), ("inside", "Only the pictures inside")]),
        Opt("dpi", "Quality", "choice", "150", [("150", "Normal"), ("300", "High, for printing")], ("what", ("pages",))),
        Opt("pages", "Pages", "text", when=("what", ("pages",)), hint=PAGES.hint)], button="Convert"),
    Tool("to_md", FROM, "PDF to Markdown", "Plain text with headings", P, pdf_to_markdown, button="Convert"),
    Tool("to_pdfa", FROM, "PDF to PDF/A", "For long-term storage", P, pdf_to_pdfa, button="Convert"),

    Tool("merge", ORG, "Merge PDF", "Join files into one", P, merge, together=True, button="Merge"),
    Tool("split", ORG, "Split PDF", "One file into several", P, split, [
        Opt("how", "Split", "choice", "each", [("each", "Every page on its own"), ("every", "After a number of pages"), ("ranges", "By page ranges")]),
        Opt("every", "Pages in each file", "number", 2, (1, 999), ("how", ("every",))),
        Opt("pages", "Ranges", "text", when=("how", ("ranges",)), hint="One file for each range. Example: 1-3, 4-6")], button="Split"),
    Tool("remove", ORG, "Remove pages", "Delete pages you don't need", P, remove_pages, [Opt("pages", "Pages to remove", "text", hint="Example: 2, 5-7")], button="Remove pages"),
    Tool("extract", ORG, "Extract pages", "Keep only some pages", P, extract, [Opt("pages", "Pages to keep", "text", hint="Example: 1-3, 8")], button="Extract"),
    Tool("organise", ORG, "Organise PDF", "Drag pages into order", P, organise, editor="organise", together=True, button="Save PDF"),
    Tool("rotate", ORG, "Rotate PDF", "Turn pages the right way", P, rotate, [
        Opt("turn", "Turn", "choice", "90", [("90", "Right"), ("270", "Left"), ("180", "Upside down")]), PAGES], button="Rotate"),
    Tool("crop", ORG, "Crop PDF", "Trim the edges", P, crop, [Opt("all", "Crop every page the same way", "check", True)], editor="crop", button="Crop"),
    Tool("compress", ORG, "Compress PDF", "Make the file smaller", P, compress, [
        Opt("level", "Size", "choice", "normal", [("light", "Best quality"), ("normal", "Good for sharing"), ("strong", "Smallest file")])], button="Compress"),
    Tool("repair", ORG, "Repair PDF", "Recover a damaged file", P, repair, button="Repair"),

    Tool("edit", EDIT, "Edit PDF", "Add text, pictures and shapes", P, apply_edits, editor="edit", button="Save PDF"),
    Tool("sign", EDIT, "Sign PDF", "Draw or add your signature", P, apply_edits, editor="sign", button="Save PDF"),
    Tool("forms", EDIT, "PDF forms", "Fill in a form or make one", P, apply_edits, editor="forms", button="Save PDF"),
    Tool("watermark", EDIT, "Watermark", "Text or a logo on each page", P, watermark, [
        Opt("kind", "Use", "choice", "text", [("text", "Text"), ("image", "A picture")]),
        Opt("text", "Text", "text", "", when=("kind", ("text",)), hint="Example: Draft"),
        Opt("color", "Colour", "color", "#8A1F1F", when=("kind", ("text",))),
        Opt("image", "Picture", "file", "", when=("kind", ("image",))),
        Opt("place", "Position", "choice", "middle", [("middle", "Middle"), ("tile", "Repeated"), ("top", "Top right"), ("bottom", "Bottom right")]),
        Opt("angle", "Angle", "choice", "45", [("45", "Diagonal"), ("0", "Straight")]),
        Opt("strength", "Strength (%)", "number", 25, (5, 100)), PAGES], button="Add watermark"),
    Tool("numbers", EDIT, "Page numbers", "Number every page", P, page_numbers, [
        Opt("style", "Style", "choice", "1", [("1", "1"), ("p", "Page 1"), ("of", "Page 1 of 9"), ("-", "- 1 -")]),
        Opt("place", "Position", "choice", "bottom middle", [("bottom middle", "Bottom middle"), ("bottom right", "Bottom right"), ("bottom left", "Bottom left"),
                                                          ("top middle", "Top middle"), ("top right", "Top right"), ("top left", "Top left")]),
        Opt("start", "Start at", "number", 1, (0, 9999)), Opt("size", "Text size", "number", 11, (6, 40)), PAGES], button="Add numbers"),

    Tool("protect", SAFE, "Protect PDF", "Lock with a password", P, protect, [
        Opt("new", "New password", "password"), Opt("again", "Type it again", "password")], button="Protect"),
    Tool("unlock", SAFE, "Unlock PDF", "Remove a password you know", P, unlock, button="Unlock"),
    Tool("redact", SAFE, "Redact PDF", "Black out private details", P, apply_edits, [
        Opt("find", "Also remove these words", "text", hint="Separate with commas")], editor="redact", button="Save PDF"),

    Tool("ocr", READ, "Read scanned PDF", "Make scans searchable (OCR)", P, ocr_pdf, [LANG, Opt("all", "Read every page again", "check", False)], button="Read text"),
    Tool("compare", READ, "Compare PDF", "See what changed", P, compare, together=True, button="Compare"),
    Tool("translate", READ, "Translate PDF", "English, Hindi and Gujarati", P, translate_pdf, [
        Opt("to", "Translate into", "choice", "hi", LANGUAGES),
        Opt("read", "Read text in scanned pages", "check", True),
        Opt("lang", LANG.label, "choice", "eng", ocr.LANGS, ("read", (True,))), PAGES], button="Translate"),
    Tool("points", READ, "Summary", "Main points of a file", P, key_points, [
        Opt("how", "How", "choice", "pick", [("pick", "Pick the main sentences"), ("ai", "Let AI write it")],
            hint="AI needs Ollama, a free program that runs on this laptop."),
        Opt("count", "How many", "choice", "10", [("5", "5"), ("10", "10"), ("20", "20")])], button="Make summary"),
    Tool("workflow", READ, "Workflow", "Run several tools in one go", P, workflow, button="Run steps"),
]
TOOLS = {t.id: t for t in _all}
STEPS = ["ocr", "translate", "rotate", "remove", "extract", "numbers", "watermark", "compress", "to_pdfa", "protect", "to_word", "to_slides", "to_excel", "to_jpg", "to_md"]

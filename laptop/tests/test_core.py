import io, os, zipfile
from pathlib import Path
import pymupdf, pytest
from PIL import Image
from docx import Document
from pptx import Presentation
from offlinepdf import core, engines
from offlinepdf.core import ConvertError


def photo(p, size=(400, 600), exif=None, **kw):
    im = Image.effect_noise(size, 60).convert("RGB")
    if exif:
        e = Image.Exif(); e[0x0112] = exif; kw["exif"] = e
    im.save(p, **kw); return str(p)

def text_pdf(p, pages=2, scan=(), **save):
    d = pymupdf.open()
    for i in range(pages):
        pg = d.new_page()
        if i in scan:
            b = io.BytesIO(); Image.new("RGB", (300, 400), "gray").save(b, "PNG")
            pg.insert_image(pg.rect, stream=b.getvalue())
        else:
            pg.insert_text((72, 100), f"Assignment page {i+1} about photosynthesis")
    d.save(p, **save); return str(p)

def docx(p, font=None):
    d = Document(); r = d.add_paragraph().add_run("Hello assignment")
    if font: r.font.name = font
    d.save(p); return str(p)

def code(fn, *a, **k):
    with pytest.raises(ConvertError) as e: fn(*a, **k)
    return e.value.code

def words(p): return "\n".join(x.text for x in Document(p).element.body.iter() if x.tag.endswith("}t") and x.text)


def test_detect_by_content(tmp_path):
    assert core.detect(text_pdf(tmp_path/"wrong.docx")) == "pdf"
    assert core.detect(photo(tmp_path/"a.jpg")) == "image"
    assert core.detect(docx(tmp_path/"a.docx")) == "word"
    Presentation().save(tmp_path/"a.pptx"); assert core.detect(tmp_path/"a.pptx") == "slides"

def test_detect_problems(tmp_path):
    (tmp_path/"e.pdf").write_bytes(b""); assert code(core.detect, tmp_path/"e.pdf") == "empty"
    (tmp_path/"b.docx").write_bytes(b"PK\3\4junk"); assert code(core.detect, tmp_path/"b.docx") == "damaged"
    (tmp_path/"b.pdf").write_bytes(b"junk"*50); assert code(core.detect, tmp_path/"b.pdf") == "damaged"
    (tmp_path/"b.mp3").write_bytes(b"junk"); assert code(core.detect, tmp_path/"b.mp3") == "type"
    assert code(core.detect, tmp_path/"none.pdf") == "missing"
    with zipfile.ZipFile(tmp_path/"x.zip","w") as z: z.writestr("a","b")
    assert code(core.detect, tmp_path/"x.zip") == "type"

def test_photos(tmp_path):
    import pillow_heif; pillow_heif.register_heif_opener()
    ps = [photo(tmp_path/"a.jpg"), photo(tmp_path/"side.jpg", exif=6), photo(tmp_path/"w.png", (600,400)), photo(tmp_path/"i.heic")]
    Image.new("RGBA", (50,80), (0,0,0,0)).save(tmp_path/"t.png"); ps.append(str(tmp_path/"t.png"))
    out, warn = core.photos_to_pdf(ps, tmp_path, "Photos")
    d = pymupdf.open(out); assert len(d) == 5 and not warn
    assert [p.rect.width > p.rect.height for p in d] == [False, True, True, False, False]
    assert d.extract_image(d[0].get_images()[0][0])["image"] == Path(ps[0]).read_bytes()   # original quality
    assert d[4].get_pixmap().pixel(300, 400) == (255,255,255)

def test_cut_photo(tmp_path):
    p = photo(tmp_path/"a.jpg"); b = Path(p).read_bytes(); Path(p).write_bytes(b[:len(b)//2])
    assert core.photos_to_pdf([p], tmp_path, "x")[1]

def test_never_replaces(tmp_path):
    p = photo(tmp_path/"a.jpg"); (tmp_path/"a.pdf").write_text("mine")
    assert core.photos_to_pdf([p], tmp_path, "a")[0].endswith("a (1).pdf")
    assert (tmp_path/"a.pdf").read_text() == "mine"

def test_word_to_pdf(tmp_path):
    p = docx(tmp_path/"राम & notes.docx", "Kruti Dev 010")
    out, warn = core.office_to_pdf(p, tmp_path, "o", "word", installed_fonts=["Arial"])
    assert "Hello assignment" in pymupdf.open(out)[0].get_text()
    assert "Kruti Dev 010" in warn[0]

def test_slides_to_pdf(tmp_path):
    pr = Presentation(); s = pr.slides.add_slide(pr.slide_layouts[0]); s.shapes.title.text = "My slides"; pr.save(tmp_path/"s.pptx")
    assert "My slides" in pymupdf.open(core.office_to_pdf(tmp_path/"s.pptx", tmp_path, "s", "slides")[0])[0].get_text()

def test_office_password(tmp_path):
    import msoffcrypto
    p = docx(tmp_path/"a.docx")
    with open(p,"rb") as f, open(tmp_path/"l.docx","wb") as o: msoffcrypto.OfficeFile(f).encrypt("Pass1", o)
    l = tmp_path/"l.docx"
    assert core.detect(l) == "word"
    assert code(core.office_to_pdf, l, tmp_path, "l", "word") == "password"
    assert code(core.office_to_pdf, l, tmp_path, "l", "word", "bad") == "password"
    assert os.path.exists(core.office_to_pdf(l, tmp_path, "l", "word", "Pass1")[0])

def test_no_engine(tmp_path, monkeypatch):
    monkeypatch.setattr(engines, "find_libreoffice", lambda: None)
    assert code(core.office_to_pdf, docx(tmp_path/"a.docx"), tmp_path, "a", "word") == "engine"

def test_pdf_to_word(tmp_path):
    out, warn = core.pdf_to_word(text_pdf(tmp_path/"a.pdf", 3), tmp_path, "a")
    t = words(out); assert all(f"page {i}" in t for i in (1,2,3)) and not warn

def test_pdf_password(tmp_path):
    p = text_pdf(tmp_path/"a.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x1", owner_pw="o")
    assert code(core.pdf_to_word, p, tmp_path, "a") == "password"
    assert code(core.pdf_to_word, p, tmp_path, "a", "no") == "password"
    assert "page 2" in words(core.pdf_to_word(p, tmp_path, "a", "x1")[0])

def test_scans(tmp_path):
    assert code(core.pdf_to_word, text_pdf(tmp_path/"s.pdf", 2, scan=(0,1)), tmp_path, "s") == "scan"
    out, warn = core.pdf_to_word(text_pdf(tmp_path/"m.pdf", 3, scan=(0,)), tmp_path, "m")
    assert "page 1" in warn[0] and "page 2" in words(out) and len(Document(out).inline_shapes) == 1

def test_failed_page_becomes_picture(tmp_path, monkeypatch):
    from pdf2docx.page.Page import Page
    real = Page.make_docx
    def boom(self, d):
        real(self, d)
        if self.id == 1: raise RuntimeError
    monkeypatch.setattr(Page, "make_docx", boom)
    out, warn = core.pdf_to_word(text_pdf(tmp_path/"a.pdf", 3), tmp_path, "a")
    t = words(out)
    assert "page 1" in t and "page 3" in t and "page 2" not in t and "page 2" in warn[0]
    pdf = pymupdf.open(core.office_to_pdf(out, tmp_path, "back", "word")[0])
    assert len(pdf) == 3

def test_damaged_pdf(tmp_path):
    p = text_pdf(tmp_path/"a.pdf"); b = Path(p).read_bytes()
    Path(p).write_bytes(b[:b.rfind(b"xref")])
    assert "repaired" in core.pdf_to_word(p, tmp_path, "a")[1][0]
    Path(p).write_bytes(b[:60]); assert code(core.pdf_to_word, p, tmp_path, "b") == "damaged"

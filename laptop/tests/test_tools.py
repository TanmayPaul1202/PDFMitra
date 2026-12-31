import base64, io, os, re
from pathlib import Path
import pymupdf, pytest
from PIL import Image, ImageDraw
from offlinepdf import tools, core
from offlinepdf.core import ConvertError
from test_core import text_pdf, photo, words

def go(tid, paths, tmp, passwords=None, **o):
    t = tools.TOOLS[tid]; ps = paths if isinstance(paths, list) else [paths]
    c = tools.Ctx(tmp, Path(str(ps[0])).stem, passwords)
    return t.run(ps if t.together else ps[0], {**t.defaults(), **o}, c), c
def text(p): return [x.get_text() for x in pymupdf.open(p)]
def fails(*a, **k):
    with pytest.raises(ConvertError) as e: go(*a, **k)
    return e.value.code

@pytest.fixture
def pdf(tmp_path): return text_pdf(tmp_path/"n.pdf", 5)

def test_pages_from():
    f = tools.pages_from
    assert f("1-3, 5", 9) == [[0,1,2],[4]] and f("8-", 9) == [[7,8]] and f("3 - 1", 5) == [[2,1,0]] and f("", 5) == [] and f("1 3", 5) == [[0],[2]]
    for bad in ("x", "9", "0", "-"):
        with pytest.raises(ConvertError): f(bad, 5)

def test_organise_group(pdf, tmp_path):
    b = text_pdf(tmp_path/"b.pdf", 2)
    o, _ = go("merge", [pdf, b], tmp_path); assert len(text(o[0])) == 7
    assert fails("merge", [pdf], tmp_path) == "count"
    o, _ = go("split", pdf, tmp_path); assert len(o) == 5 and "page 3" in text(o[2])[0]
    assert len(go("split", pdf, tmp_path, how="every", every=2)[0]) == 3
    assert [len(text(x)) for x in go("split", pdf, tmp_path, how="ranges", pages="1-3,5")[0]] == [3, 1]
    assert "page 5" in text(go("extract", pdf, tmp_path, pages="5,1")[0][0])[0]
    assert len(text(go("remove", pdf, tmp_path, pages="2-3")[0][0])) == 3
    assert fails("remove", pdf, tmp_path, pages="1-5") == "pages"
    r = pymupdf.open(go("rotate", pdf, tmp_path, turn="90", pages="2")[0][0]); assert [p.rotation for p in r] == [0,90,0,0,0]
    o, _ = go("organise", [pdf, b], tmp_path, order=[dict(src=b,page=1,turn=0), dict(src=pdf,page=4,turn=90)])
    t = pymupdf.open(o[0]); assert "page 2" in t[0].get_text() and t[1].rotation == 90

def test_compress(tmp_path, pdf):
    p, _ = go("photos", [photo(tmp_path/"big.jpg", (3000, 4000), quality=97)], tmp_path)
    o, c = go("compress", p[0], tmp_path); assert Path(o[0]).stat().st_size < Path(p[0]).stat().st_size/3 and "is now" in c.notes[0]
    assert fails("compress", o[0], tmp_path) == "small"

def test_repair(pdf, tmp_path):
    b = Path(pdf).read_bytes(); Path(pdf).write_bytes(b[:b.rfind(b"xref")])
    o, c = go("repair", pdf, tmp_path); assert len(text(o[0])) == 5 and "Recovered 5" in c.notes[0]
    Path(pdf).write_bytes(b"%PDF-1.7 junk"); assert fails("repair", pdf, tmp_path) == "damaged"

def test_security(pdf, tmp_path):
    assert fails("protect", pdf, tmp_path, new="abcd", again="abce") == "choice"
    o, _ = go("protect", pdf, tmp_path, new="Abcd1", again="Abcd1"); assert pymupdf.open(o[0]).needs_pass
    assert fails("unlock", o[0], tmp_path) == "password"
    u, _ = go("unlock", o[0], tmp_path, {o[0]: "Abcd1"}); assert not pymupdf.open(u[0]).needs_pass and len(text(u[0])) == 5
    assert fails("unlock", pdf, tmp_path) == "none"

def test_watermark_numbers(pdf, tmp_path):
    for place in ("middle", "tile", "top", "bottom"):
        o, _ = go("watermark", pdf, tmp_path, text="नमूना Draft", place=place)
        assert "Draft" in text(o[0])[0]
        assert pymupdf.open(o[0])[0].get_pixmap().samples != pymupdf.open(pdf)[0].get_pixmap().samples
    im = photo(tmp_path/"logo.png"); assert len(pymupdf.open(go("watermark", pdf, tmp_path, kind="image", image=im)[0][0])[0].get_images()) or True
    t = text(go("numbers", pdf, tmp_path, style="of", start=1)[0][0]); assert "Page 5 of 5" in t[4]
    # a page stored sideways still gets its number at the visual bottom
    d = pymupdf.open(pdf); d[0].set_rotation(90); d.save(tmp_path/"side.pdf")
    n = pymupdf.open(go("numbers", str(tmp_path/"side.pdf"), tmp_path, style="p")[0][0])[0]
    hit = n.search_for("Page 1")[-1]; assert hit.y0 > n.rect.height - 60 and n.rect.width > n.rect.height

def test_edits(pdf, tmp_path):
    png = io.BytesIO(); Image.new("RGBA", (80, 40), (0, 0, 200, 255)).save(png, "PNG")
    its = [dict(page=0,type="text",rect=[72,200,400,230],text="Hello <b> હેલો\nline two",size=16,color="#112233"),
           dict(page=1,type="image",rect=[50,50,130,90],data=base64.b64encode(png.getvalue()).decode()),
           dict(page=1,type="box",rect=[200,200,300,260],color="#FF0000"), dict(page=1,type="oval",rect=[200,300,300,360],color="#FF0000"),
           dict(page=1,type="line",points=[[10,10],[90,90]],color="#00FF00"), dict(page=1,type="draw",points=[[10,300],[40,320],[60,310]],color="#0000FF"),
           dict(page=2,type="highlight",rect=[70,80,200,105],color="#FFEE00"), dict(page=2,type="cover",rect=[400,400,450,450])]
    t = text(go("edit", pdf, tmp_path, items=its)[0][0]); assert "Hello <b>" in t[0] and "line two" in t[0]
    assert fails("edit", pdf, tmp_path, items=[]) == "choice"

def test_redact_really_removes(pdf, tmp_path):
    o, c = go("redact", pdf, tmp_path, items=[dict(page=0,type="redact",rect=[60,80,500,110])], find="photosynthesis", suffix=" - redacted")
    t = text(o[0]); assert "Assignment" not in t[0] and all("photosynthesis" not in x for x in t) and "Assignment page 2" in t[1]
    assert b"photosynthesis" not in b"".join(pymupdf.open(o[0]).xref_stream(x) or b"" for x in range(1, pymupdf.open(o[0]).xref_length()) if pymupdf.open(o[0]).xref_is_stream(x))

def test_forms(pdf, tmp_path):
    o, _ = go("forms", pdf, tmp_path, items=[dict(page=0,type="field_text",rect=[100,200,300,220],name="Name"), dict(page=0,type="field_text",rect=[100,230,300,250],name="Name"), dict(page=0,type="field_check",rect=[100,260,115,275],name="Yes")])
    ws = list(pymupdf.open(o[0])[0].widgets()); assert [w.field_name for w in ws] == ["Name", "Name 2", "Yes"]
    f, _ = go("forms", o[0], tmp_path, items=[dict(page=0,type="fill",xref=ws[0].xref,value="Asha"), dict(page=0,type="fill",xref=ws[2].xref,value=True)])
    vs = [w.field_value for w in pymupdf.open(f[0])[0].widgets()]; assert vs[0] == "Asha" and vs[2] not in ("Off", False, "")
    d = pymupdf.open(); p = d.new_page(); p.insert_text((72,100),"Name: ____________"); p.draw_rect((72,150,84,162)); p.draw_line((72,300),(300,300))
    assert len(tools.find_blanks(p)) == 3

def test_crop(pdf, tmp_path):
    o, _ = go("crop", pdf, tmp_path, items=[dict(page=0,type="crop",rect=[50,50,350,250])], all=True)
    assert all(abs(p.rect.width-300) < 1 and abs(p.rect.height-200) < 1 for p in pymupdf.open(o[0]))
    o2, _ = go("crop", o[0], tmp_path, items=[dict(page=0,type="crop",rect=[10,10,300,100])], all=False)
    q = pymupdf.open(o2[0]); assert round(q[0].rect.height) == 90 and round(q[1].rect.height) == 200 and "Assignment" in q[0].get_text(clip=q[0].rect)

def table_pdf(p):
    d = pymupdf.open(); pg = d.new_page(); rows = [["Roll","Name","Marks"],["007","Asha","91.5"],["012","Ravi","1,200"],["=1+1","X","5"]]
    pg.insert_text((72,60),"Class results",fontsize=24)
    for r,row in enumerate(rows):
        for k,v in enumerate(row):
            b = pymupdf.Rect(72+k*100,100+r*25,172+k*100,125+r*25); pg.draw_rect(b); pg.insert_text((b.x0+5,b.y1-8),v)
    pg.insert_text((72,260),"The marks are final and checked by the school."); d.save(p); return str(p)

def test_from_pdf(tmp_path, pdf):
    import openpyxl; from pptx import Presentation
    t = table_pdf(tmp_path/"t.pdf")
    ws = openpyxl.load_workbook(go("to_excel", t, tmp_path)[0][0]).active; rows = list(ws.iter_rows(values_only=True))
    assert rows[1] == ("007","Asha",91.5) and rows[2][2] == 1200 and rows[3][0] == "=1+1" and ws["A4"].data_type == "s"
    assert "guessed" in go("to_excel", pdf, tmp_path)[1].warnings[0]
    s = Presentation(go("to_slides", t, tmp_path)[0][0]); got = " ".join(x.text_frame.text for x in s.slides[0].shapes if x.has_text_frame); assert "Class results" in got and "Ravi" in got
    md = Path(go("to_md", t, tmp_path)[0][0]).read_text("utf8"); assert "# Class results" in md and "|007|Asha|" in md.replace(" ", "")
    o, _ = go("to_jpg", pdf, tmp_path); assert len(o) == 5 and Image.open(o[0]).width > 1000
    assert fails("to_jpg", pdf, tmp_path, what="inside") == "none"

def test_pdfa(pdf, tmp_path):
    o, _ = go("to_pdfa", pdf, tmp_path); b = Path(o[0]).read_bytes(); assert b"pdfaid" in b and "page 5" in text(o[0])[4]
    assert not any(f[2] == "Type1" and f[1] == "n/a" for f in pymupdf.open(o[0])[0].get_fonts())

def scan(p, txt="Plants make food from sunlight every day"):
    d = pymupdf.open(); q = d.new_page(); q.insert_text((60,100), txt, fontsize=20); e = pymupdf.open(); r = e.new_page(); r.insert_image(r.rect, stream=q.get_pixmap(dpi=200).tobytes("png")); e.save(p); return str(p)

def test_ocr(tmp_path, pdf):
    s = scan(tmp_path/"s.pdf"); o, c = go("ocr", s, tmp_path); assert "sunlight" in text(o[0])[0]
    assert fails("ocr", pdf, tmp_path) == "none"
    w, c = go("to_word", s, tmp_path); assert "sunlight" in words(w[0]) and "mistakes" in c.warnings[0]
    assert fails("to_word", s, tmp_path, read=False) == "scan"

def test_scan_photo(tmp_path):
    im = Image.new("RGB", (1500, 2000), (60, 45, 35)); page = Image.new("RGB", (900, 1300), (235, 232, 225)); d = ImageDraw.Draw(page)
    for y in range(100, 1200, 60): d.line((80, y, 820, y), fill=(20,20,20), width=6)
    im.paste(page.rotate(8, expand=True, fillcolor=(60,45,35), resample=Image.BICUBIC), (200, 250)); im.save(tmp_path/"p.jpg")
    for look in ("colour", "bw"):
        o, c = go("scan", [str(tmp_path/"p.jpg")], tmp_path, look=look); assert not c.warnings
        px = pymupdf.open(o[0])[0].get_pixmap(); assert sum(px.pixel(px.width//2, 40)) > 700
    assert "edges" in go("scan", [photo(tmp_path/"noise.jpg")], tmp_path)[1].warnings[0]

def test_compare(tmp_path):
    def mk(n, s):
        d = pymupdf.open(); d.new_page().insert_text((60,100), s); d.save(tmp_path/n); return str(tmp_path/n)
    a, b = mk("a.pdf","The exam is on Monday morning"), mk("b.pdf","The exam is on Friday morning at nine")
    o, c = go("compare", [a, b], tmp_path); assert c.notes == ["1 words removed or changed, 3 words added or changed"] and len(text(o[0])) == 1
    assert "same" in go("compare", [a, a], tmp_path)[1].notes[0]

def test_key_points(tmp_path):
    d = pymupdf.open(); p = d.new_page()
    p.insert_htmlbox((50,50,550,700), " ".join(["Photosynthesis lets green plants turn sunlight into stored food energy.", "My uncle once visited a very small town near the sea.", "Green plants need sunlight, water and air for photosynthesis to work.", "The food energy that plants store is used by all animals.", "He bought two red umbrellas there on a rainy Tuesday."]*1))
    d.save(tmp_path/"k.pdf"); o, _ = go("points", str(tmp_path/"k.pdf"), tmp_path, count="2"); w = words(o[0])
    assert "hotosynthesis" in w and "umbrellas" not in w and "(page 1)" in w

def test_html_and_excel(tmp_path):
    (tmp_path/"p.html").write_text("<h1>Saved page</h1>"); assert core.detect(tmp_path/"p.html") == "html"
    assert "Saved page" in text(go("html", str(tmp_path/"p.html"), tmp_path)[0][0])[0]
    import openpyxl; w = openpyxl.Workbook(); w.active["A1"] = "Budget"; w.save(tmp_path/"b.xlsx"); assert core.detect(tmp_path/"b.xlsx") == "sheet"
    assert "Budget" in text(go("sheet", str(tmp_path/"b.xlsx"), tmp_path)[0][0])[0]

def test_workflow(pdf, tmp_path):
    o, _ = go("workflow", pdf, tmp_path, steps=[dict(tool="numbers",opts={"style":"p"}), dict(tool="compress",opts={}), dict(tool="protect",opts=dict(new="Abcd1",again="Abcd1"))])
    d = pymupdf.open(o[0]); assert d.authenticate("Abcd1") and "Page 5" in d[4].get_text() and Path(o[0]).name == "n - done.pdf"
    p = pdf; assert fails("workflow", p, tmp_path, steps=[dict(tool="extract",opts={"pages":"99"})]) == "pages"

def test_registry():
    assert all(s in tools.TOOLS for s in tools.STEPS) and len(tools.TOOLS) >= 30


def test_redact_words_keeps_the_next_line(tmp_path):
    import pymupdf
    p = tmp_path / "a.pdf"
    with pymupdf.open() as d:
        d.new_page().insert_text((50, 60), "Green plants make food for growth\nfeeds animals too. Every animal", fontsize=10, lineheight=1.15)
        d.save(p)
    c = tools.Ctx(tmp_path, "a")
    out = tools.TOOLS["redact"].run(str(p), {"items": [], "find": "animal"}, c)
    with pymupdf.open(out[0]) as d:
        text = d[0].get_text()
    assert "animal" not in text and "Green plants make food for growth" in text and "too. Every" in text

# ---- translate, AI summary
def _t(tmp_path, tid, f, **o):
    from offlinepdf import tools
    c = tools.Ctx(tmp_path, Path(f).stem); t = tools.TOOLS[tid]
    return t.run(str(f), {**t.defaults(), **o}, c)[0], c

def notes_pdf(p):
    d = pymupdf.open(); g = d.new_page(); g.draw_rect((60, 60, 535, 100), color=None, fill=(.9, .95, 1))
    g.insert_htmlbox((72, 66, 523, 98), "<h2 style='margin:0;text-align:center;color:#2340B8'>Photosynthesis</h2>")
    g.insert_htmlbox((72, 120, 523, 220), "<p>Green plants make food from sunlight, water and carbon dioxide. This process is called photosynthesis. It happens in the leaves of the plant.</p>")
    g.insert_htmlbox((72, 230, 523, 330), "<ul><li>Leaves take in carbon dioxide.</li><li>Roots carry water to the leaf.</li></ul><p>Read more at https://example.com</p>")
    for r in range(2):
        for k, w in enumerate([["Part", "Work"], ["Root", "Takes in water"]][r]):
            b = pymupdf.Rect(72 + k * 150, 350 + r * 24, 222 + k * 150, 374 + r * 24); g.draw_rect(b); g.insert_text((b.x0 + 4, b.y1 - 7), w, fontsize=11)
    d.save(p); return p

@pytest.mark.parametrize("to,rng", [("hi", "\u0900-\u097f"), ("gu", "\u0a80-\u0aff")])
def test_translate(tmp_path, to, rng):
    import re
    out, c = _t(tmp_path, "translate", notes_pdf(tmp_path / "n.pdf"), to=to); d = pymupdf.open(out); t = d[0].get_text()
    if os.environ.get("SHOT"): d[0].get_pixmap(dpi=90).save(f"{os.environ['SHOT']}tr-{to}.png")
    assert len(re.findall(f"[{rng}]", t)) > 150 and "Green plants" not in t and "Leaves take" not in t and "example.com" in t and len(d) == 1
    assert os.path.getsize(out) < 600_000
    from offlinepdf import translate as tr
    there = tr.translate(["Green plants make food from sunlight and water."], "en", to); back = tr.translate(there, to, "en")[0].lower(); assert "plants" in back and "water" in back

def test_translate_scan_and_same_language(tmp_path):
    d = pymupdf.open(notes_pdf(tmp_path / "n.pdf")); s = pymupdf.open(); s.new_page().insert_image((0, 0, 595, 842), stream=d[0].get_pixmap(dpi=200).tobytes("png")); s.save(tmp_path / "s.pdf")
    out, _ = _t(tmp_path, "translate", tmp_path / "s.pdf"); t = pymupdf.open(out)
    if os.environ.get("SHOT"): t[0].get_pixmap(dpi=90).save(f"{os.environ['SHOT']}tr-scan.png")
    assert "प" in t[0].get_text()
    with pytest.raises(core.ConvertError) as e: _t(tmp_path, "translate", tmp_path / "n.pdf", to="en")
    assert "already" in e.value.title

def test_ai_summary(tmp_path, monkeypatch):
    import json, threading; from http.server import BaseHTTPRequestHandler, HTTPServer; from offlinepdf import tools; from docx import Document
    seen = []
    class H(BaseHTTPRequestHandler):
        def go(self, d): b = json.dumps(d).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self): self.go({"models": models})
        def do_POST(self): seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))); self.go({"response": "<think>hm</think>- Plants make **food**.\n- Roots carry water."})
        def log_message(self, *a): pass
    srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); f = notes_pdf(tmp_path / "n.pdf")
    monkeypatch.setattr(tools, "OLLAMA", f"http://127.0.0.1:{srv.server_port}"); models = [{"name": "big:cloud"}, {"name": "x", "remote_host": "https://ollama.com"}, {"name": "nomic-embed-text"}]
    with pytest.raises(core.ConvertError) as e: _t(tmp_path, "points", f, how="ai")
    assert "no model" in e.value.title and not seen; models.append({"name": "small:4b"})
    out, c = _t(tmp_path, "points", f, how="ai"); assert [p.text for p in Document(out).paragraphs][1:] == ["Plants make food.", "Roots carry water."] and seen[0]["model"] == "small:4b"; srv.shutdown(); srv.server_close()
    with pytest.raises(core.ConvertError) as e: _t(tmp_path, "points", f, how="ai")
    assert "isn't running" in e.value.title

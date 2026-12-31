"""Tries every tool on sample files and writes a report. Start with:  "PDFMitra.exe" --check C:\\some\\folder"""
import traceback
from pathlib import Path


def run(folder):
    import pymupdf
    from . import core, tools
    home = Path(folder)
    home.mkdir(parents=True, exist_ok=True)
    d = pymupdf.open()
    for i in range(3):
        p = d.new_page()
        p.insert_text((72, 80), f"Plants page {i + 1}", fontsize=22)
        p.insert_htmlbox((72, 110, 520, 300), "<p>Green plants use sunlight to make food for growth. Food made by green plants feeds animals too. "
                         "Every animal depends on plants for food in some way.</p>")
        for r in range(3):
            for k in range(3):
                b = pymupdf.Rect(72 + k * 90, 320 + r * 22, 162 + k * 90, 342 + r * 22)
                p.draw_rect(b)
                p.insert_text((b.x0 + 4, b.y1 - 6), str(r * 3 + k))
    a, b = str(home / "sample.pdf"), str(home / "sample2.pdf")
    d.save(a)
    d[0].insert_text((72, 500), "New line")
    d.save(b)
    s = pymupdf.open()
    s.new_page().insert_image((0, 0, 595, 842), stream=d[0].get_pixmap(dpi=200).tobytes("png"))
    s.save(home / "scan.pdf")
    (home / "photo.jpg").write_bytes(d[0].get_pixmap(dpi=150).tobytes("jpeg"))
    (home / "page.html").write_text("<h1>Saved page</h1>")
    from docx import Document
    from openpyxl import Workbook
    from pptx import Presentation
    w = Document()
    w.add_paragraph("Hello")
    w.save(home / "w.docx")
    x = Workbook()
    x.active["A1"] = "Hello"
    x.save(home / "x.xlsx")
    q = Presentation()
    q.slides.add_slide(q.slide_layouts[0]).shapes.title.text = "Hello"
    q.save(home / "p.pptx")
    f = {k: str(home / v) for k, v in {"photos": "photo.jpg", "scan": "photo.jpg", "word": "w.docx", "slides": "p.pptx", "sheet": "x.xlsx",
                                      "html": "page.html", "ocr": "scan.pdf"}.items()}
    box = [{"page": 0, "type": "redact", "rect": [60, 60, 300, 90]}, {"page": 1, "type": "text", "rect": [72, 600, 300, 620], "text": "नमस्ते hello",
           "size": 14, "color": "#000000"}, {"page": 2, "type": "field_text", "rect": [72, 600, 300, 620]}]
    o = {"extract": {"pages": "1"}, "remove": {"pages": "1"}, "protect": {"new": "Abcd1", "again": "Abcd1"}, "watermark": {"text": "Draft"},
         "organise": {"order": [{"src": a, "page": 1, "turn": 90}]}, "crop": {"items": [{"page": 0, "type": "crop", "rect": [50, 50, 400, 400]}]},
         "workflow": {"steps": [{"tool": "numbers", "opts": {}}]}, **{k: {"items": box} for k in ("edit", "sign", "forms", "redact")}}
    lines = []
    for t in tools.TOOLS.values():
        path = f.get(t.id, a)
        if t.id == "unlock":
            path = next(iter(home.glob("sample - protected*.pdf")), a)
        c = tools.Ctx(home, Path(path).stem, {str(path): "Abcd1"})
        try:
            out = t.run(([a, b] if t.id in ("merge", "compare") else [path]) if t.together else str(path), {**t.defaults(), **o.get(t.id, {})}, c)
            lines.append(f"OK    {t.id}: {', '.join(Path(p).name for p in out)} {c.warnings or ''}")
        except core.ConvertError as e:
            lines.append(f"SAID  {t.id}: {e.title}")
        except Exception:
            lines.append(f"FAIL  {t.id}: {traceback.format_exc()}")
        (home / "report.txt").write_text("\n".join(lines), encoding="utf-8")

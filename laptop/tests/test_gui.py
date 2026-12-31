import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import time
from pathlib import Path
import pymupdf, pytest
from PySide6.QtCore import QPoint, QPointF, QRectF, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from offlinepdf import editor, gui, tools, widgets
from test_core import docx, photo, text_pdf

SHOT = os.environ.get("SHOT")
def pump(n=5):
    for _ in range(n): QApplication.processEvents(); time.sleep(.01)
def shot(w, name):
    pump()
    if SHOT: w.grab().save(f"{SHOT}{name}.png")

@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([]); app.setStyle("Fusion"); widgets.load_fonts(); app.setStyleSheet(widgets.STYLE)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes); monkeypatch.setattr(QMessageBox, 'information', lambda *a: None)
    w = gui.Window(QSettings(str(tmp_path/"s.ini"), QSettings.IniFormat)); w.show(); pump(); yield w; w.close()

def use(win, tid, files): win.use(tools.TOOLS[tid], [str(f) for f in files]); pump(); return win.page
def wait(p, secs=60):
    end = time.time()+secs
    while p.runner.now and time.time() < end: QApplication.processEvents(); time.sleep(.02)
    assert not p.runner.now; pump()

def test_home(win, tmp_path):
    shot(win, "home"); shown = lambda: [c.tool.id for _, _, cs in win.start.sections for c in cs if not c.isHidden()]
    assert len(shown()) == len(tools.TOOLS)
    win.start.search.setText("join"); assert shown() == ["merge"]; win.start.search.clear()
    win.start.add([photo(tmp_path/"a.jpg")]); assert shown() == ["photos", "scan"]; shot(win, "home-photo")
    win.start.add([]); assert len(shown()) == len(tools.TOOLS); win.start.choose_group("Security"); assert len(shown()) == 3; win.start.choose_group(None)

def test_every_tool_opens(win):
    for t in tools.TOOLS.values(): use(win, t.id, []); win.home()

def test_photos_order_and_wrong_kind(win, tmp_path):
    p = use(win, "photos", [photo(tmp_path/"p1.jpg"), photo(tmp_path/"p2.jpg", (600,400)), text_pdf(tmp_path/"x.pdf")])
    assert p.rows[2].code == "wrong"; p.shift(p.rows[1], -1); p.start(); wait(p)
    assert p.rows[0].state == "done" and p.rows[0].out == p.rows[1].out and pymupdf.open(p.rows[0].out[0])[0].rect.width > 800

def test_list_password_and_errors(win, tmp_path):
    lock = text_pdf(tmp_path/"locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x1", owner_pw="o")
    (tmp_path/"bad.pdf").write_bytes(b"junk")
    p = use(win, "to_word", [text_pdf(tmp_path/"n.pdf"), lock, tmp_path/"bad.pdf"]); p.start(); wait(p); shot(win, "list")
    assert [r.state for r in p.rows] == ["done", "error", "error"]; r = p.rows[1]; assert r.pass_box.isVisible()
    r.password.setText("no"); p.unlock(r); wait(p); assert "didn't work" in r.status.text()
    r.password.setText("x1"); p.unlock(r); wait(p); assert r.state == "done"

def test_merge_with_locked_file(win, tmp_path):
    lock = text_pdf(tmp_path/"locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x1", owner_pw="o")
    p = use(win, "merge", [text_pdf(tmp_path/"n.pdf"), lock]); p.start(); wait(p)
    assert [r.code for r in p.rows] == ["group", "password"]
    p.rows[1].password.setText("x1"); p.unlock(p.rows[1]); wait(p); assert len(pymupdf.open(p.rows[0].out[0])) == 4

def test_settings_error_then_retry(win, tmp_path):
    p = use(win, "protect", [text_pdf(tmp_path/"n.pdf")]); p.start(); wait(p); r = p.rows[0]
    assert r.code == "choice" and r.again.isVisible(); shot(win, "protect")
    p.form.set_values({"new": "Abcd1", "again": "Abcd1"}); r.again.click(); wait(p); assert r.state == "done"

def test_crash_and_stop(win, tmp_path):
    p = use(win, "to_word", [text_pdf(tmp_path/"a.pdf", 60), text_pdf(tmp_path/"b.pdf")]); p.start(); p.runner.proc.kill(); wait(p)
    assert [r.state for r in p.rows] == ["error", "done"]; assert p.rows[0].code == "crash"
    p.again(p.rows[0]); p.cancel(); assert p.rows[0].state == "ready" and not (tmp_path/"a.docx").exists()

def drag(v, a, b):
    f = lambda x, y: v.mapFromScene(QPointF(x, y)); vp = v.viewport()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, f(*a)); QTest.mouseMove(vp, f((a[0]+b[0])/2, (a[1]+b[1])/2)); QTest.mouseMove(vp, f(*b)); QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, f(*b)); pump()

def test_edit(win, tmp_path):
    p = use(win, "edit", [text_pdf(tmp_path/"n.pdf")]); e = p.editor; v = e.view; pump(10)
    e.pick("text"); QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, v.mapFromScene(QPointF(80, 150))); QTest.keyClicks(v.viewport(), "My note"); pump()
    e.pick("box"); drag(v, (60, 80), (330, 115)); e.pick("draw"); drag(v, (100, 200), (200, 240)); e.pick("highlight"); drag(v, (70, 88), (200, 104))
    shot(win, "edit"); kinds = [i["type"] for i in e.options()["items"]]; assert sorted(kinds) == ["box", "draw", "highlight", "text"]
    e.go(1); e.pick("oval"); drag(v, (100, 100), (200, 200)); p.start(); wait(p)
    assert not p.editor and p.rows[0].state == "done"; d = pymupdf.open(p.rows[0].out[0]); hit = d[0].search_for("My note")[0]; assert abs(hit.x0-80) < 4 and abs(hit.y0-141) < 12; assert d[1].get_drawings()

def test_sign(win, tmp_path):
    p = use(win, "sign", [text_pdf(tmp_path/"n.pdf")]); d = editor.SignatureDialog(p); d.show(); pump()
    pad = d.pad; QTest.mousePress(pad, Qt.LeftButton, Qt.NoModifier, QPoint(60, 100))
    for x in range(60, 300, 10): QTest.mouseMove(pad, QPoint(x, 100 + (x % 40)))
    QTest.mouseRelease(pad, Qt.LeftButton, Qt.NoModifier, QPoint(300, 90)); shot(d, "pad"); png = d.png(); assert png; d.close()
    d2 = editor.SignatureDialog(p); assert d2.png() is None; d2.typed.setText("Asha P"); assert d2.png()
    p.editor.add_image(png, 170); shot(win, "sign"); p.start(); wait(p); assert pymupdf.open(p.rows[0].out[0])[0].get_images()

def test_forms(win, tmp_path):
    d = pymupdf.open(); g = d.new_page(); g.insert_text((72,100), "Name: ________________"); d.save(tmp_path/"f.pdf")
    p = use(win, "forms", [tmp_path/"f.pdf"]); p.editor.blanks(); p.editor.pick("field_check"); v = p.editor.view; pump(8)
    QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, v.mapFromScene(QPointF(100, 200))); p.start(); wait(p); out = p.rows[0].out[0]
    win.home(); p = use(win, "forms", [out]); assert len(p.editor.inputs) == 2; shot(win, "forms")
    le = [i.widget() for i in p.editor.view.scene().items() if hasattr(i, "widget") and i.widget()]
    for w in le: w.setText("Asha") if hasattr(w, "returnPressed") else w.setChecked(True)
    p.start(); wait(p); vals = [w.field_value for w in pymupdf.open(p.rows[0].out[0])[0].widgets()]; assert "Asha" in vals and "Off" not in vals

def test_redact_and_crop(win, tmp_path):
    f = text_pdf(tmp_path/"n.pdf"); p = use(win, "redact", [f]); pump(8); p.form.set_values({}); p.editor.form.set_values({"find": "photosynthesis"}); drag(p.editor.view, (60, 85), (130, 106)); p.start(); wait(p)
    t = pymupdf.open(p.rows[0].out[0])[0].get_text(); assert "Assignment" not in t and "photosynthesis" not in t and "about" in t
    win.home(); p = use(win, "crop", [f]); pump(8); p.start(); wait(p); assert p.editor and not p.rows; drag(p.editor.view, (50, 50), (350, 250)); shot(win, 'crop'); p.start(); wait(p); assert abs(pymupdf.open(p.rows[0].out[0])[1].rect.width - 300) < 3

def test_organise(win, tmp_path):
    p = use(win, "organise", [text_pdf(tmp_path/"n.pdf", 4)]); pump(20); o = p.editor; shot(win, "organise")
    o.list.item(3).setSelected(True); o.shift(-1); o.turn(90); o.list.clearSelection(); o.list.item(0).setSelected(True); o.remove(); p.start(); wait(p)
    d = pymupdf.open(p.rows[0].out[0]); assert [x.get_text().split()[2] for x in d] == ["2", "4", "3"] and d[1].rotation == 90

def test_workflow(win, tmp_path):
    p = use(win, "workflow", [text_pdf(tmp_path/"n.pdf")]); f = p.form; f.add_step("numbers", {"style": "p"}); f.add_step("protect", {"new": "Abcd1", "again": "Abcd1"}); f.store("Hand in"); shot(win, "workflow")
    assert "Abcd1" not in win.settings.value("workflows"); p.start(); wait(p); assert p.rows[0].state == "done"
    f.saved.setCurrentText("Hand in"); f.load(f.saved.currentIndex()); assert [s["tool"] for s in f.values()["steps"]] == ["numbers", "protect"]

def test_no_stray_windows(tmp_path):
    from PySide6.QtCore import QEvent, QObject
    app = QApplication.instance() or QApplication([]); seen = []
    class Spy(QObject):
        def eventFilter(self, o, e):
            if e.type() == QEvent.Show and o.isWidgetType() and o.isWindow(): seen.append(type(o).__name__)
            return False
    spy = Spy(); app.installEventFilter(spy)
    w = gui.Window(QSettings(str(tmp_path/"s.ini"), QSettings.IniFormat)); w.show(); pump()
    for t in tools.TOOLS.values(): use(w, t.id, [text_pdf(tmp_path/"n.pdf")] if "pdf" in t.kinds else []); w.home()
    w.page = None; app.removeEventFilter(spy); w.close(); assert set(seen) == {"Window"}

def test_do_more(win, tmp_path):
    p = use(win, "merge", []); shot(win, "empty"); p.add([text_pdf(tmp_path/"a.pdf"), text_pdf(tmp_path/"b.pdf")]); pump(); shot(win, "ready"); p.start(); wait(p); assert p.more.isVisible(); shot(win, "merged")
    out = p.rows[0].out[0]; p.more_row.itemAt(0).widget().click(); pump(); assert win.page.tool.id == "compress" and win.page.rows[0].path == out

def test_shows_what_happens(win, tmp_path):
    from offlinepdf import motion
    assert not set(tools.TOOLS) - set(motion.book()["scenes"]) and not set(tools.TOOLS) - set(motion.book()["doing"])
    p = use(win, "to_word", []); pump(30); assert p.drop.film.isVisible(); shot(win, "film")
    p.drop.glow(True); assert "Let go" in p.drop.title.text(); p.drop.glow(False); assert "Drop" in p.drop.title.text()
    p.add([str(text_pdf(tmp_path/"a.pdf", 40)), str(text_pdf(tmp_path/"b.pdf"))]); pump(4); shot(win, "grow"); pump(40); assert p.rows[0].maximumHeight() > 9999
    p.start(); st = p.stage; assert st.isVisible() and st.line.text().startswith("File 1 of 2: a.pdf") and not p.drop.isVisible(); pump(60); shot(win, "work")
    wait(p); end = time.time() + 3
    while st.title.text() != "Your files are ready" and time.time() < end: pump()
    pump(60); shot(win, "ready"); assert st.scene.name == "done" and p.drop.isVisible() and p.rows[0].open.isVisible()
    (tmp_path/"bad.pdf").write_bytes(b"junk"); p.clear_all(); assert st.isHidden(); p.add([str(tmp_path/"bad.pdf")]); p.start(); assert st.isHidden()
    p.clear_all(); p.add([str(tmp_path/"a.pdf")]); p.start(); st.stop.click(); assert st.isHidden() and p.rows[0].state == "ready"
    win.home(); c = win.start.sections[0][2][0]; win.start.show_film(c.tool); pump(20); shot(win, "homefilm")

def test_phone_camera(win, tmp_path, monkeypatch):
    import threading, urllib.error, urllib.request; from offlinepdf import phonecam
    monkeypatch.setattr(phonecam.Path, "home", lambda: tmp_path); monkeypatch.setattr(phonecam, "addresses", lambda: ["127.0.0.1"])
    p = use(win, "scan", []); shot(win, "scan-empty"); d = phonecam.PhoneDialog(p); d.arrived.connect(lambda f: p.add([f])); d.show(); shot(d, "phone"); url, codes = d.url, []
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def ask(u, data=None):
        try: codes.append(op.open(urllib.request.Request(u, data), timeout=5).status)
        except urllib.error.HTTPError as e: codes.append(e.code)
    def send():
        ask(url); ask(url, Path(photo(tmp_path / "a.jpg")).read_bytes()); ask(url, b"not a photo"); ask(url[:-3] + "abc", b"x"); ask(url[:-3] + "abc")
    t = threading.Thread(target=send); t.start()
    while t.is_alive(): pump()
    pump(20); assert codes == [200, 200, 415, 404, 404] and len(p.rows) == 1 and p.rows[0].kind == "image" and "1 photo received" in d.state.text(); d.accept(); d.accept()

"""Shared look and small pieces used on several screens."""
import re
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from . import tools

STYLE = """
* { font-family: 'Mukta', 'Segoe UI', 'Nirmala UI', 'DejaVu Sans'; font-size: 16px; color: #1D2547; }
QMainWindow, QDialog, #body, #rows, QScrollArea { background: #EEF2FC; border: none; }
#title { font-family: 'Baloo 2'; font-size: 26px; font-weight: 700; }
#group { font-family: 'Baloo 2'; font-size: 20px; font-weight: 700; }
#muted { color: #525C80; font-size: 15px; }
#hero { background: #2340B8; border: none; }
#heroTitle { font-family: 'Baloo 2'; font-size: 34px; font-weight: 700; color: #FFFFFF; }
#heroText { color: #DCE4FF; font-size: 17px; }
#brand { font-family: 'Baloo 2'; font-size: 24px; font-weight: 700; color: #FFFFFF; }
#hero QLineEdit { border: none; border-radius: 10px; padding: 8px 14px; }
#top { background: #FFFFFF; border: none; border-bottom: 1px solid #D5DDF3; }
#side { background: #FFFFFF; border: none; border-left: 1px solid #D5DDF3; }
#sideIn { background: #FFFFFF; }
#drop { background: #FFFFFF; border: 2px dashed #A9B8E8; border-radius: 14px; }
#drop[over="true"] { background: #FFF6DC; border-color: #C98C00; }
#stage { background: #FFFFFF; border: 2px solid #A9B8E8; border-radius: 14px; }
#stage[mood="done"] { background: #EFFAF4; border-color: #8CCFAF; }
#dropTitle { font-family: 'Baloo 2'; font-size: 22px; font-weight: 700; }
#row, #step { background: #FFFFFF; border: 1px solid #D5DDF3; border-radius: 10px; }
#row[state="done"] { background: #EFFAF4; border-color: #8CCFAF; }
#row[state="error"] { background: #FFF1EE; border-color: #EFA797; }
#row[state="warn"] { background: #FFF8E3; border-color: #E9C25B; }
#name { font-weight: 600; }
#cardName { font-weight: 700; font-size: 17px; }
QPushButton { background: #FFFFFF; border: 1px solid #A9B8E8; border-radius: 8px; padding: 5px 12px; font-weight: 600; }
QPushButton:hover { background: #E3EAFD; }
QPushButton:checked { background: #1D2547; color: #FFFFFF; border-color: #1D2547; }
QPushButton:focus, QLineEdit:focus { border: 2px solid #2340B8; }
QPushButton:disabled { color: #8089A8; background: #EEF1F9; border-color: #D5DDF3; }
#pill { border-radius: 18px; padding: 6px 16px; min-height: 22px; }
#card { text-align: left; padding: 0; border: 1px solid #D5DDF3; border-radius: 12px; }
#card:hover, #card:focus { border: 2px solid #2340B8; background: #FFFFFF; }
#go { background: #FFC02E; border: 3px solid #FFC02E; border-radius: 10px; font-family: 'Baloo 2'; font-size: 20px; font-weight: 700; padding: 7px 24px; }
#go:hover { background: #FFD061; border-color: #FFD061; }
#go:focus { border: 3px solid #1D2547; }
#go:disabled { background: #E3E7F2; border-color: #E3E7F2; color: #8089A8; }
QLineEdit { background: #FFFFFF; border: 1px solid #A9B8E8; border-radius: 8px; padding: 4px 8px; min-height: 22px; }
QListWidget, QGraphicsView { background: #DCE3F5; border: 1px solid #C3CEEB; border-radius: 10px; }
QListWidget::item { padding: 4px; border-radius: 6px; }
QListWidget::item:selected { background: #FFC02E; }
QToolTip { background: #1D2547; color: #FFFFFF; border: none; padding: 4px; }
"""


def art(name, size, ratio=2.0):
    """One of PDFMitra's own drawings, sharp at any size."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer
    from .engines import resource
    r = QSvgRenderer(str(resource("art", name + ".svg")))
    box = r.viewBoxF()
    w = size * box.width() / box.height()
    pic = QPixmap(int(w * ratio), int(size * ratio))
    pic.fill(Qt.transparent)
    p = QPainter(pic)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, w * ratio, size * ratio))
    p.end()
    pic.setDevicePixelRatio(ratio)
    return pic


def picture(name, size):
    w = QLabel()
    w.setPixmap(art(name, size))
    w.setAttribute(Qt.WA_TransparentForMouseEvents)
    return w


def load_fonts():
    from PySide6.QtGui import QFontDatabase
    from .engines import resource
    for f in resource("fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))


def thumbnail(path, kind, w=54, h=68):
    """A small picture of a photo or of a PDF's first page, or None."""
    from PySide6.QtGui import QImage, QPixmap
    try:
        if kind == "pdf":
            import pymupdf
            with pymupdf.open(path, filetype="pdf") as d:
                if d.needs_pass:
                    return None
                r = d[0].rect
                k = min(w / r.width, h / r.height) * 2
                pix = d[0].get_pixmap(matrix=pymupdf.Matrix(k, k), alpha=False)
                pic = QPixmap.fromImage(QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy())
        elif kind == "image":
            from PIL import Image, ImageOps
            from . import core
            core._register_heif()
            with Image.open(path) as im:
                im.draft("RGB", (w * 4, h * 4))
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((w * 2, h * 2))
                pic = QPixmap.fromImage(QImage(im.tobytes(), im.width, im.height, im.width * 3, QImage.Format_RGB888).copy())
        else:
            return None
        from PySide6.QtGui import QPainter
        p = QPainter(pic)
        p.setPen(QColor("#A9B8E8"))
        p.drawRect(0, 0, pic.width() - 1, pic.height() - 1)
        p.end()
        pic.setDevicePixelRatio(2)
        return pic
    except Exception:
        return None


def label(text, name="", wrap=False):
    w = QLabel(text, objectName=name)
    w.setWordWrap(wrap)
    return w


def restyle(w):
    w.style().unpolish(w)
    w.style().polish(w)


def open_file(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def show_in_folder(path):
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{Path(path)}"')
    else:
        open_file(Path(path).parent)


def ask_password(parent, path):
    text, ok = QInputDialog.getText(parent, "This file has a password", f"Password for {Path(path).name}:", QLineEdit.Password)
    return text if ok else None


class ColorButton(QPushButton):
    changed = Signal(str)

    def __init__(self, value="#1D2547"):
        super().__init__()
        self.setMinimumWidth(90)
        self.clicked.connect(self.pick)
        self.set(value)

    def set(self, value):
        self.value = value
        c = QColor(value)
        ink = "#FFFFFF" if c.lightness() < 140 else "#1D2547"
        self.setText("Change")
        self.setAccessibleName(f"Colour {value}")
        self.setStyleSheet(f"background: {value}; color: {ink};")

    def pick(self):
        c = QColorDialog.getColor(QColor(self.value), self, "Choose a colour")
        if c.isValid():
            self.set(c.name())
            self.changed.emit(self.value)


class FileButton(QPushButton):
    def __init__(self):
        super().__init__("Choose picture")
        self.value = ""
        self.clicked.connect(self.pick)

    def pick(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose a picture", "", "Pictures (*.png *.jpg *.jpeg *.webp *.bmp)")
        if f:
            self.value = f
            self.setText(self.fontMetrics().elidedText(Path(f).name, Qt.ElideMiddle, 180))


class OptForm(QWidget):
    """The choices of one tool, built from its list of options."""

    def __init__(self, opts):
        super().__init__()
        self.opts, self.fields = opts, {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        for o in opts:
            box = QWidget()
            b = QVBoxLayout(box)
            b.setContentsMargins(0, 0, 0, 0)
            b.setSpacing(4)
            if o.kind == "check":
                w = QCheckBox(o.label)
                w.setChecked(o.default)
                w.toggled.connect(self.sync)
            else:
                name = label(o.label, "name")
                b.addWidget(name)
                if o.kind == "choice":
                    w = QComboBox()
                    for value, text in o.choices:
                        w.addItem(text, value)
                    w.setCurrentIndex([v for v, _ in o.choices].index(o.default))
                    w.currentIndexChanged.connect(self.sync)
                elif o.kind == "number":
                    w = QSpinBox()
                    w.setRange(*o.choices)
                    w.setValue(o.default)
                elif o.kind == "color":
                    w = ColorButton(o.default)
                elif o.kind == "file":
                    w = FileButton()
                else:
                    w = QLineEdit(str(o.default))
                    if o.kind == "password":
                        w.setEchoMode(QLineEdit.Password)
                w.setMinimumHeight(32)
                name.setBuddy(w)
                w.setAccessibleName(o.label)
            b.addWidget(w)
            if o.hint:
                b.addWidget(label(o.hint, "muted", True))
            lay.addWidget(box)
            self.fields[o.key] = (o, box, w)
        self.sync()

    def sync(self, *_):
        now = self.values()
        for o, box, _ in self.fields.values():
            if o.when:
                box.setVisible(now[o.when[0]] in o.when[1])

    def values(self):
        out = {}
        for k, (o, _, w) in self.fields.items():
            out[k] = (w.currentData() if o.kind == "choice" else w.isChecked() if o.kind == "check" else w.value() if o.kind == "number"
                      else w.value if o.kind in ("color", "file") else w.text())
        return out

    def set_values(self, values):
        for k, v in values.items():
            if k in self.fields:
                o, _, w = self.fields[k]
                if o.kind == "choice":
                    w.setCurrentIndex(max(0, w.findData(v)))
                elif o.kind == "check":
                    w.setChecked(bool(v))
                elif o.kind == "number":
                    w.setValue(int(v))
                elif o.kind == "color":
                    w.set(v)
                elif o.kind == "file":
                    w.value = v
                    w.setText(Path(v).name or "Choose picture")
                else:
                    w.setText(v)


class Steps(QWidget):
    """The list of tools in a workflow. Can be saved under a name and used again."""

    def __init__(self, settings):
        super().__init__()
        import json
        self.settings, self.json, self.steps = settings, json, []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.saved = QComboBox()
        self.saved.setAccessibleName("Saved workflows")
        self.saved.activated.connect(self.load)
        lay.addWidget(self.saved)
        self.list = QVBoxLayout()
        lay.addLayout(self.list)
        self.add = QComboBox()
        self.add.setAccessibleName("Add a step")
        self.add.addItem("Add a step…")
        for t in tools.STEPS:
            self.add.addItem(tools.TOOLS[t].name, t)
        self.add.activated.connect(lambda i: (i and self.add_step(self.add.currentData()), self.add.setCurrentIndex(0)))
        lay.addWidget(self.add)
        lay.addWidget(label("Steps run from top to bottom. A step that changes the PDF to another type must come last.", "muted", True))
        self.keep = QPushButton("Save these steps")
        self.keep.clicked.connect(self.save)
        lay.addWidget(self.keep)
        self.fill_saved()

    def all_saved(self):
        try:
            return self.json.loads(self.settings.value("workflows", "{}", str))
        except ValueError:
            return {}

    def fill_saved(self):
        self.saved.clear()
        self.saved.addItem("Saved workflows")
        self.saved.addItems(sorted(self.all_saved()))
        self.saved.setVisible(self.saved.count() > 1)

    def add_step(self, tid, values=None):
        box = QFrame(objectName="step")
        b = QVBoxLayout(box)
        top = QHBoxLayout()
        top.addWidget(label(tools.TOOLS[tid].name, "name"), 1)
        gone = QPushButton("Remove")
        gone.setAccessibleName(f"Remove step {tools.TOOLS[tid].name}")
        top.addWidget(gone)
        b.addLayout(top)
        form = OptForm(tools.TOOLS[tid].opts)
        if values:
            form.set_values(values)
        if tools.TOOLS[tid].opts:
            b.addWidget(form)
        step = (tid, form, box)
        gone.clicked.connect(lambda: self.remove(step))
        self.steps.append(step)
        self.list.addWidget(box)

    def remove(self, step):
        self.steps.remove(step)
        step[2].deleteLater()

    def values(self):
        return {"steps": [{"tool": t, "opts": f.values()} for t, f, _ in self.steps]}

    def save(self):
        if not self.steps:
            return
        name, ok = QInputDialog.getText(self, "Save these steps", "Name (passwords are not saved):")
        if ok and name.strip():
            self.store(name.strip())

    def store(self, name):
        secret = {(t, o.key) for t in tools.STEPS for o in tools.TOOLS[t].opts if o.kind == "password"}
        steps = [{"tool": s["tool"], "opts": {k: v for k, v in s["opts"].items() if (s["tool"], k) not in secret}}
                 for s in self.values()["steps"]]
        self.settings.setValue("workflows", self.json.dumps({**self.all_saved(), name: steps}))
        self.fill_saved()

    def load(self, i):
        if i:
            steps = self.all_saved().get(self.saved.currentText(), [])
            for s in list(self.steps):
                self.remove(s)
            for s in steps:
                self.add_step(s["tool"], s["opts"])


def result_text(m):
    """One plain sentence or two from a finished job's message."""
    if m[0] == "error":
        return f"{m[2]}. {m[3]}"
    out, warnings, notes = m[1:4]
    p = Path(out[0])
    first = f"Saved as {p.name}" if len(out) == 1 else f"Saved {len(out)} files in “{p.parent.name}”"
    return "\n".join([first] + [re.sub(r"\.?$", ".", n) for n in notes] + warnings)

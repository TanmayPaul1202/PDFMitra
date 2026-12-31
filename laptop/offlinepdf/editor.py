"""Screens where the person works on the page itself."""
import base64

from PySide6.QtCore import QBuffer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QGraphicsItem, QGraphicsPathItem,
                               QGraphicsRectItem, QGraphicsScene, QGraphicsTextItem, QGraphicsView, QHBoxLayout, QLineEdit, QListView,
                               QListWidget, QListWidgetItem, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from . import core, tools
from .widgets import ColorButton, OptForm, ask_password, label


def pixmap(page, scale):
    import pymupdf
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    return QPixmap.fromImage(QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy())


def open_with_password(parent, path):
    """Returns (document, password) or (None, None) if the person gave up."""
    pw = None
    while True:
        try:
            return core._open_pdf(path, pw), pw
        except core.ConvertError as e:
            if e.code != "password":
                raise
            pw = ask_password(parent, path)
            if not pw:
                return None, None


# ------------------------------------------------------- things on the page

class Box(QGraphicsRectItem):
    """A rectangle that can be moved, and resized from its lower right corner."""
    GRIP = 9

    def __init__(self, kind, rect, color="#1D2547", width=2, data=None, image=None, name=""):
        super().__init__(QRectF(0, 0, rect.width(), rect.height()))
        self.setPos(rect.topLeft())
        self.kind, self.color, self.width, self.data_, self.image, self.name = kind, color, width, data, image, name
        self.sizing = False
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)

    def grip(self):
        r, g = self.rect(), self.GRIP
        return QRectF(r.right() - g, r.bottom() - g, g, g)

    def paint(self, p, option, widget=None):
        r, c = self.rect(), QColor(self.color)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.kind == "image":
            p.drawPixmap(r, self.image, QRectF(self.image.rect()))
        elif self.kind in ("box", "oval"):
            p.setPen(QPen(c, self.width))
            (p.drawRect if self.kind == "box" else p.drawEllipse)(r)
        elif self.kind == "highlight":
            c.setAlphaF(.4)
            p.fillRect(r, c)
        elif self.kind == "cover":
            p.fillRect(r, Qt.white)
            p.setPen(QPen(QColor("#A9B8E8"), 0, Qt.DashLine))
            p.drawRect(r)
        elif self.kind == "redact":
            p.fillRect(r, QColor(0, 0, 0, 215))
        elif self.kind == "crop":
            page = self.scene().sceneRect().translated(-self.pos())
            shade = QPainterPath()
            shade.addRect(page)
            shade.addRect(r)
            p.fillPath(shade, QColor(29, 37, 71, 120))
            p.setPen(QPen(QColor("#FFC02E"), 2))
            p.drawRect(r)
        else:                               # form fields
            p.fillRect(r, QColor(245, 179, 36, 70))
            p.setPen(QPen(QColor("#B87D00"), 1))
            p.drawRect(r)
        if self.isSelected() or self.kind == "crop":
            p.setPen(QPen(QColor("#1D2547"), 0, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
            p.fillRect(self.grip(), QColor("#1D2547"))

    def boundingRect(self):
        if self.kind == "crop" and self.scene():
            return self.scene().sceneRect().translated(-self.pos())
        m = self.width / 2 + 1
        return self.rect().adjusted(-m, -m, m, m)

    def shape(self):
        path = QPainterPath()
        path.addRect(self.rect())
        return path

    def mousePressEvent(self, e):
        self.sizing = self.grip().contains(e.pos())
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if not self.sizing:
            return super().mouseMoveEvent(e)
        self.prepareGeometryChange()
        w, h = max(8, e.pos().x()), max(8, e.pos().y())
        if self.kind == "image":
            h = w * self.image.height() / self.image.width()
        self.setRect(0, 0, w, h)

    def out(self):
        r = self.rect().translated(self.pos())
        d = {"type": self.kind, "rect": [r.left(), r.top(), r.right(), r.bottom()], "color": self.color, "width": self.width}
        if self.kind == "image":
            d["data"] = self.data_
        if self.name:
            d["name"] = self.name
        return d


class Text(QGraphicsTextItem):
    def __init__(self, pos, color, size, bold):
        super().__init__()
        self.color, self.size, self.bold = color, size, bold
        self.document().setDocumentMargin(0)
        self.setPos(pos)
        self.style_()
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemIsFocusable)
        self.setTextInteractionFlags(Qt.TextEditorInteraction)

    def style_(self):
        f = QFont("Arial")
        f.setPixelSize(self.size)
        f.setBold(self.bold)
        self.setFont(f)
        self.setDefaultTextColor(QColor(self.color))

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.setTextInteractionFlags(Qt.NoTextInteraction)
        if not self.toPlainText().strip() and self.scene():
            scene = self.scene()
            QTimer.singleShot(0, lambda: self.scene() is scene and scene.removeItem(self))

    def mouseDoubleClickEvent(self, e):
        self.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.setFocus()

    def out(self):
        r = self.boundingRect().translated(self.pos())
        return {"type": "text", "rect": [r.left(), r.top(), r.right(), r.bottom()], "text": self.toPlainText(),
                "size": self.size, "color": self.color, "bold": self.bold}


class Stroke(QGraphicsPathItem):
    def __init__(self, kind, start, color, width):
        super().__init__()
        self.kind, self.color, self.width, self.points = kind, color, width, [start]
        self.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)

    def add(self, pt):
        self.points = [self.points[0], pt] if self.kind == "line" else self.points + [pt]
        path = QPainterPath(self.points[0])
        for p in self.points[1:]:
            path.lineTo(p)
        self.setPath(path)

    def out(self):
        return {"type": self.kind, "points": [[p.x() + self.x(), p.y() + self.y()] for p in self.points],
                "color": self.color, "width": self.width}


# ------------------------------------------------------------ the page view

class PageView(QGraphicsView):
    placed = Signal()

    def __init__(self, ed):
        super().__init__()
        self.ed, self.draft, self.start = ed, None, None
        self.setRenderHint(QPainter.Antialiasing)
        self.setAlignment(Qt.AlignCenter)

    def mousePressEvent(self, e):
        tool = self.ed.tool
        pt = self.mapToScene(e.position().toPoint())
        if e.button() != Qt.LeftButton or tool == "select" or not self.sceneRect().contains(pt):
            return super().mousePressEvent(e)
        if tool == "crop":
            under = next((i for i in self.items(e.position().toPoint()) if isinstance(i, Box)), None)
            if under:
                return super().mousePressEvent(e)
        self.scene().clearSelection()
        if tool == "text":
            item = Text(pt - QPointF(0, self.ed.size.value() * .6), self.ed.color.value, self.ed.size.value(), self.ed.bold.isChecked())
            self.scene().addItem(item)
            item.setFocus()
            self.placed.emit()
            return
        self.start = pt
        if tool in ("line", "draw"):
            self.draft = Stroke(tool, pt, self.ed.color.value, self.ed.width.value())
        else:
            if tool == "crop":
                for i in list(self.scene().items()):
                    if isinstance(i, Box):
                        self.scene().removeItem(i)
            color = "#FFD400" if tool == "highlight" else self.ed.color.value
            self.draft = Box(tool, QRectF(pt, QSize(1, 1)), color, self.ed.width.value())
        self.scene().addItem(self.draft)

    def mouseMoveEvent(self, e):
        if self.draft is None:
            return super().mouseMoveEvent(e)
        pt, s = self.mapToScene(e.position().toPoint()), self.sceneRect()
        pt = QPointF(min(max(pt.x(), 0), s.right()), min(max(pt.y(), 0), s.bottom()))
        if isinstance(self.draft, Stroke):
            self.draft.add(pt)
        else:
            r = QRectF(self.start, pt).normalized()
            self.draft.prepareGeometryChange()
            self.draft.setPos(r.topLeft())
            self.draft.setRect(0, 0, r.width(), r.height())

    def mouseReleaseEvent(self, e):
        if self.draft is None:
            return super().mouseReleaseEvent(e)
        d, self.draft = self.draft, None
        small = len(d.points) < 2 if isinstance(d, Stroke) else d.rect().width() < 6 or d.rect().height() < 6
        if small and self.ed.tool in ("field_text", "field_check"):      # a click is enough for a form field
            w, h = (180, 20) if self.ed.tool == "field_text" else (14, 14)
            d.setRect(0, 0, w, h)
        elif small:
            self.scene().removeItem(d)
            return
        self.placed.emit()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.ed.zoom(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)
        else:
            super().wheelEvent(e)


BUTTONS = {
    "edit": [("select", "Move"), ("text", "Text"), ("image", "Picture"), ("draw", "Draw"), ("highlight", "Highlight"), ("box", "Box"),
             ("oval", "Circle"), ("line", "Line"), ("cover", "White out")],
    "sign": [("select", "Move"), ("signature", "Add signature"), ("text", "Text or date")],
    "forms": [("select", "Fill and move"), ("field_text", "Add text box"), ("field_check", "Add tick box"), ("blanks", "Find blanks")],
    "redact": [("select", "Move"), ("redact", "Black out")],
    "crop": [("crop", "Choose the part to keep")],
}
HELP = {
    "edit": "Choose a tool, then click or drag on the page. Double-click text to change it. Press Delete to remove the selected item.",
    "sign": "Add your signature, then drag it into place. Pull the corner to change its size.",
    "forms": "Type into the boxes on the page. To make a form, add boxes yourself or use “Find blanks”.",
    "redact": "Drag over anything private. When you save, what is under the black boxes is deleted for good from the new file.",
    "crop": "Drag a box around the part to keep. Move it, or pull its corner to change the size.",
}


class PageEditor(QWidget):
    """Edit, sign, forms, redact and crop."""

    def __init__(self, tool, path, doc, password):
        super().__init__()
        self.def_, self.path, self.doc, self.password = tool, path, doc, password
        self.mode, self.scenes, self.at, self.tool = tool.editor, {}, 0, "select"
        self.inputs = []
        for p in doc:
            if p.rotation:
                p.remove_rotation()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.group = QButtonGroup(self)
        self.tools = {}
        for key, text in BUTTONS[self.mode]:
            b = QPushButton(text)
            if key in ("image", "signature", "blanks"):
                b.clicked.connect({"image": self.add_picture, "signature": self.add_signature, "blanks": self.blanks}[key])
            else:
                b.setCheckable(True)
                self.group.addButton(b)
                b.clicked.connect(lambda _=0, k=key: self.pick(k))
            self.tools[key] = b
            bar.addWidget(b)
        bar.addStretch()
        lay.addLayout(bar)

        props = QHBoxLayout()
        self.color, self.size, self.width, self.bold = ColorButton(), QSpinBox(), QSpinBox(), QCheckBox("Bold")
        self.size.setRange(6, 144)
        self.size.setValue(14)
        self.width.setRange(1, 20)
        self.width.setValue(2)
        self.delete = QPushButton("Delete selected")
        self.delete.clicked.connect(self.remove)
        for text, w in (("Colour", self.color), ("Text size", self.size), ("Line width", self.width)):
            if self.mode in ("edit", "sign") and not (self.mode == "sign" and text == "Line width"):
                props.addWidget(label(text, "muted"))
                props.addWidget(w)
                w.setAccessibleName(text)
        if self.mode in ("edit", "sign"):
            props.addWidget(self.bold)
        if self.mode != "crop":
            props.addWidget(self.delete)
        self.form = OptForm(tool.opts)
        if tool.opts:
            props.addWidget(self.form, 1)
        props.addStretch()
        lay.addLayout(props)
        self.color.changed.connect(self.restyle)
        self.size.valueChanged.connect(self.restyle)
        self.width.valueChanged.connect(self.restyle)
        self.bold.toggled.connect(self.restyle)
        lay.addWidget(label(HELP[self.mode], "muted", True))

        self.view = PageView(self)
        self.view.placed.connect(self.after_place)
        lay.addWidget(self.view, 1)
        nav = QHBoxLayout()
        self.prev, self.nextb = QPushButton("Previous page"), QPushButton("Next page")
        self.where = label("")
        self.prev.clicked.connect(lambda: self.go(self.at - 1))
        self.nextb.clicked.connect(lambda: self.go(self.at + 1))
        out, in_ = QPushButton("−"), QPushButton("+")
        out.setAccessibleName("Zoom out")
        in_.setAccessibleName("Zoom in")
        out.clicked.connect(lambda: self.zoom(1 / 1.25))
        in_.clicked.connect(lambda: self.zoom(1.25))
        for w in (self.prev, self.where, self.nextb):
            nav.addWidget(w)
        nav.addStretch()
        nav.addWidget(out)
        nav.addWidget(in_)
        lay.addLayout(nav)
        QShortcut(QKeySequence.Delete, self.view, self.remove, context=Qt.WidgetShortcut)
        self.fitted = False
        self.go(0)
        self.pick(BUTTONS[self.mode][0][0] if self.mode != "redact" else "redact")

    # ---- pages
    def scene(self, i):
        if i not in self.scenes:
            page = self.doc[i]
            s = QGraphicsScene(0, 0, page.rect.width, page.rect.height)
            pic = s.addPixmap(pixmap(page, 2))
            pic.setTransformationMode(Qt.SmoothTransformation)
            pic.setScale(.5)
            pic.setZValue(-1)
            self.scenes[i] = s
            if self.mode == "forms":
                self.fields(s, page, i)
        return self.scenes[i]

    def fields(self, scene, page, i):
        import pymupdf
        for w in page.widgets():
            r = w.rect
            if w.field_type in (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON):
                ed = QCheckBox()
                ed.setChecked(w.field_value not in ("Off", False, None, ""))
                get = ed.isChecked
            elif w.field_type in (pymupdf.PDF_WIDGET_TYPE_COMBOBOX, pymupdf.PDF_WIDGET_TYPE_LISTBOX):
                ed = QComboBox()
                ed.addItems([c if isinstance(c, str) else c[1] for c in (w.choice_values or [])])
                ed.setCurrentText(w.field_value or "")
                get = ed.currentText
            elif w.field_type == pymupdf.PDF_WIDGET_TYPE_TEXT:
                ed = QLineEdit(w.field_value or "")
                get = ed.text
            else:
                continue
            ed.setAccessibleName(w.field_label or w.field_name or "Field")
            size = max(7, min(14, int(r.height * .65)))
            ed.setStyleSheet(f"min-height: 0; padding: 0 2px; border-radius: 0; font-size: {size}px; background: #FFF6DC;")
            proxy = scene.addWidget(ed)
            proxy.setPos(r.x0, r.y0)
            ed.setFixedSize(max(8, int(r.width)), max(8, int(r.height)))
            self.inputs.append((i, w.xref, get, get()))

    def go(self, i):
        self.at = max(0, min(i, len(self.doc) - 1))
        self.view.setScene(self.scene(self.at))
        self.view.setSceneRect(self.scene(self.at).sceneRect())
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().minimum())
        self.where.setText(f"Page {self.at + 1} of {len(self.doc)}")
        self.prev.setEnabled(self.at > 0)
        self.nextb.setEnabled(self.at < len(self.doc) - 1)

    def showEvent(self, e):
        super().showEvent(e)
        if not self.fitted:
            self.fitted = True
            QTimer.singleShot(0, self.fit)

    def fit(self):
        self.view.resetTransform()
        area, page = self.view.viewport(), self.view.sceneRect()
        k = max(.3, min(1.6, (area.width() - 30) / page.width()))
        if self.mode == "crop":                     # the whole page must be in sight
            k = min(k, (area.height() - 12) / page.height())
        self.view.scale(k, k)
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().minimum())

    def zoom(self, k):
        now = self.view.transform().m11()
        if .2 < now * k < 6:
            self.view.scale(k, k)

    # ---- tools
    def pick(self, key):
        self.tool = key
        if key in self.tools and self.tools[key].isCheckable():
            self.tools[key].setChecked(True)
        self.view.setCursor(Qt.ArrowCursor if key == "select" else Qt.IBeamCursor if key == "text" else Qt.CrossCursor)

    def after_place(self):
        if self.tool in ("text", "box", "oval", "line"):
            self.pick("select")

    def add_image(self, png, width=None):
        pic = QPixmap()
        pic.loadFromData(png)
        if pic.isNull():
            return
        s = self.view.sceneRect()
        w = min(width or s.width() * .4, s.width() * .8)
        r = QRectF(0, 0, w, w * pic.height() / pic.width())
        r.moveCenter(self.view.mapToScene(self.view.viewport().rect().center()))
        self.view.scene().clearSelection()
        item = Box("image", r, data=base64.b64encode(png).decode(), image=pic)
        self.view.scene().addItem(item)
        item.setSelected(True)
        self.pick("select")

    def add_picture(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose a picture", "", "Pictures (*.png *.jpg *.jpeg *.heic *.webp *.bmp)")
        if f:
            try:
                self.add_image(core._image_bytes(f)[0])
            except core.ConvertError as e:
                self.where.setText(e.title)

    def add_signature(self):
        d = SignatureDialog(self)
        if d.exec() and d.png():
            self.add_image(d.png(), 170)

    def blanks(self):
        have = [QRectF(*w.rect[:2], w.rect.width, w.rect.height) for w in self.doc[self.at].widgets()]
        n = 0
        for x0, y0, x1, y1, *check in tools.find_blanks(self.doc[self.at]):
            r = QRectF(x0, y0, x1 - x0, y1 - y0)
            if not any(r.intersects(h) for h in have):
                self.view.scene().addItem(Box("field_check" if check else "field_text", r))
                have.append(r)
                n += 1
        self.where.setText(f"Page {self.at + 1} of {len(self.doc)}. Found {n} blanks")
        self.pick("select")

    def restyle(self, *_):
        for i in self.view.scene().selectedItems():
            if isinstance(i, Text):
                i.color, i.size, i.bold = self.color.value, self.size.value(), self.bold.isChecked()
                i.style_()
            elif isinstance(i, Stroke) or (isinstance(i, Box) and i.kind in ("box", "oval")):
                i.color, i.width = self.color.value, self.width.value()
                if isinstance(i, Stroke):
                    i.setPen(QPen(QColor(i.color), i.width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                i.update()

    def remove(self):
        f = self.view.scene().focusItem()
        if isinstance(f, Text) and f.textInteractionFlags() != Qt.NoTextInteraction and self.sender() is not self.delete:
            return
        for i in self.view.scene().selectedItems():
            self.view.scene().removeItem(i)

    # ---- result
    def options(self):
        items = []
        for n, s in sorted(self.scenes.items()):
            for i in s.items(Qt.AscendingOrder):
                if isinstance(i, (Box, Text, Stroke)):
                    d = i.out()
                    if d["type"] != "text" or d["text"].strip():
                        items.append({**d, "page": n})
        items += [{"type": "fill", "page": n, "xref": x, "value": get()} for n, x, get, old in self.inputs if get() != old]
        suffix = {"edit": " - edited", "sign": " - signed", "forms": " - form", "redact": " - redacted", "crop": ""}[self.mode]
        return {"items": items, "suffix": suffix, **self.form.values()}

    def paths(self):
        return [self.path]

    def passwords(self):
        return {self.path: self.password}

    def close_docs(self):
        self.doc.close()


# --------------------------------------------------------------- signatures

class Pad(QWidget):
    """A white area to write on with the mouse, a pen or a finger."""

    def __init__(self):
        super().__init__()
        self.lines, self.now = [], None
        self.setFixedSize(460, 180)
        self.setCursor(Qt.CrossCursor)

    def mousePressEvent(self, e):
        self.now = [e.position()]
        self.lines.append(self.now)

    def mouseMoveEvent(self, e):
        if self.now is not None:
            self.now.append(e.position())
            self.update()

    def mouseReleaseEvent(self, e):
        self.now = None

    def clear(self):
        self.lines = []
        self.update()

    def draw(self, p, color):
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(color, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for ln in self.lines:
            path = QPainterPath(ln[0])
            for a, b in zip(ln[1:], ln[2:]):
                path.quadTo(a, (a + b) / 2)
            p.drawPath(path)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.white)
        p.setPen(QColor("#A9B8E8"))
        p.drawLine(30, 140, 430, 140)
        self.draw(p, QColor(self.window().color.value))


def png_bytes(image):
    buf = QBuffer()
    buf.open(QBuffer.WriteOnly)
    image.save(buf, "PNG")
    return bytes(buf.data())


def trimmed(image):
    """Cut away the empty edges of a see-through picture."""
    import io

    from PIL import Image
    im = Image.open(io.BytesIO(png_bytes(image))).convert("RGBA")
    box = im.getchannel("A").getbbox()
    if not box:
        return None
    out = io.BytesIO()
    im.crop(box).save(out, "PNG")
    return out.getvalue()


def without_paper(data):
    """Make the white paper around a photographed signature see-through."""
    import io

    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.thumbnail((1200, 1200))
    gray = ImageOps.autocontrast(ImageOps.grayscale(im), cutoff=2)
    im.putalpha(gray.point(lambda v: max(0, min(255, int((170 - v) * 2.5)))))
    box = im.getchannel("A").getbbox()
    out = io.BytesIO()
    (im.crop(box) if box else im).save(out, "PNG")
    return out.getvalue()


class SignatureDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Your signature")
        self.photo = None
        self.color = ColorButton("#14327A")
        lay = QVBoxLayout(self)
        lay.addWidget(label("Write your signature here", "name"))
        self.pad = Pad()
        self.color.changed.connect(self.pad.update)
        lay.addWidget(self.pad)
        row = QHBoxLayout()
        clear = QPushButton("Clear")
        clear.clicked.connect(self.pad.clear)
        row.addWidget(label("Ink", "muted"))
        row.addWidget(self.color)
        row.addWidget(clear)
        row.addStretch()
        lay.addLayout(row)
        lay.addWidget(label("Or type your name", "name"))
        self.typed = QLineEdit()
        self.typed.setAccessibleName("Type your name")
        lay.addWidget(self.typed)
        self.pick = QPushButton("Or use a photo of your signature")
        self.pick.clicked.connect(self.from_photo)
        lay.addWidget(self.pick)
        end = QHBoxLayout()
        end.addStretch()
        no, yes = QPushButton("Cancel"), QPushButton("Add to page", objectName="go")
        no.clicked.connect(self.reject)
        yes.clicked.connect(self.accept)
        end.addWidget(no)
        end.addWidget(yes)
        lay.addLayout(end)

    def from_photo(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose a photo of your signature", "", "Pictures (*.png *.jpg *.jpeg *.heic *.webp)")
        if f:
            try:
                self.photo = without_paper(core._image_bytes(f)[0])
                self.accept()
            except core.ConvertError as e:
                self.pick.setText(e.title)

    def png(self):
        if self.photo:
            return self.photo
        typed = not self.pad.lines and self.typed.text().strip()
        im = QImage(1600 if typed else 1380, 540, QImage.Format_ARGB32)
        im.fill(Qt.transparent)
        p = QPainter(im)
        if typed:
            f = QFont()
            f.setFamilies(["Segoe Script", "Ink Free", "Comic Sans MS", "DejaVu Serif"])
            f.setItalic(True)
            f.setPixelSize(130)
            p.setFont(f)
            p.setPen(QColor(self.color.value))
            p.drawText(im.rect(), Qt.AlignCenter, typed)
        else:
            p.scale(3, 3)
            self.pad.draw(p, QColor(self.color.value))
        p.end()
        return trimmed(im)


# ------------------------------------------------------------ organise pages

class Organiser(QWidget):
    """All pages as small pictures that can be dragged, turned and deleted."""

    def __init__(self, tool, path, doc, password):
        super().__init__()
        self.def_, self.docs, self.pw = tool, {}, {}
        self.first = path
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        for text, fn in (("Turn left", lambda: self.turn(270)), ("Turn right", lambda: self.turn(90)), ("Delete", self.remove),
                         ("Move earlier", lambda: self.shift(-1)), ("Move later", lambda: self.shift(1)), ("Add another PDF", self.add_pdf)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch()
        lay.addLayout(bar)
        self.note = label("Drag pages into the order you want. Hold Ctrl to select several.", "muted", True)
        lay.addWidget(self.note)
        self.list = QListWidget()
        self.list.setFlow(QListView.LeftToRight)
        self.list.setWrapping(True)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setIconSize(QSize(130, 180))
        self.list.setSpacing(6)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        QShortcut(QKeySequence.Delete, self.list, self.remove)
        lay.addWidget(self.list, 1)
        self.todo = []
        self.timer = QTimer(self, interval=0)
        self.timer.timeout.connect(self.paint_some)
        self.add(path, doc, password)

    def add(self, path, doc, password):
        self.docs[path], self.pw[path] = doc, password
        blank = QPixmap(130, 180)
        blank.fill(Qt.white)
        for i in range(len(doc)):
            it = QListWidgetItem(QIcon(blank), "")
            it.setData(Qt.UserRole, {"src": path, "page": i, "turn": 0})
            it.setData(Qt.AccessibleTextRole, f"Page {i + 1}")
            self.list.addItem(it)
            self.todo.append((path, i))
        self.timer.start()

    def paint_some(self):
        if not self.todo:
            return self.timer.stop()
        key = self.todo.pop(0)
        for k in range(self.list.count()):
            d = self.list.item(k).data(Qt.UserRole)
            if (d["src"], d["page"]) == key:
                self.picture(self.list.item(k))

    def picture(self, it):
        from PySide6.QtGui import QTransform
        d = it.data(Qt.UserRole)
        page = self.docs[d["src"]][d["page"]]
        pic = pixmap(page, 150 / max(page.rect.width, page.rect.height))
        if d["turn"]:
            pic = pic.transformed(QTransform().rotate(d["turn"]))
        out = QPixmap(130, 180)
        out.fill(Qt.transparent)
        p = QPainter(out)
        fit = pic.scaled(122, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p.drawPixmap((130 - fit.width()) // 2, (152 - fit.height()) // 2, fit)
        p.setPen(QColor("#1D2547"))
        p.drawText(QRectF(0, 156, 130, 22), Qt.AlignCenter, f"Page {d['page'] + 1}")
        p.end()
        icon = QIcon()
        icon.addPixmap(out, QIcon.Normal)
        icon.addPixmap(out, QIcon.Selected)
        it.setIcon(icon)

    def turn(self, angle):
        for it in self.list.selectedItems():
            d = it.data(Qt.UserRole)
            it.setData(Qt.UserRole, {**d, "turn": (d["turn"] + angle) % 360})
            self.picture(it)

    def remove(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))

    def shift(self, by):
        rows = sorted((self.list.row(i) for i in self.list.selectedItems()), reverse=by > 0)
        if not rows or (rows[0] == 0 and by < 0) or (rows[0] == self.list.count() - 1 and by > 0):
            return
        moved = []
        for r in rows:
            it = self.list.takeItem(r)
            self.list.insertItem(r + by, it)
            moved.append(it)
        for it in moved:
            it.setSelected(True)

    def add_pdf(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add PDFs", "", "PDF (*.pdf)")
        for f in files:
            if f in self.docs:
                continue
            try:
                doc, pw = open_with_password(self, f)
                if doc:
                    self.add(f, doc, pw)
            except core.ConvertError as e:
                self.note.setText(f"{e.title}. {e.help}")

    def options(self):
        return {"order": [self.list.item(k).data(Qt.UserRole) for k in range(self.list.count())]}

    def paths(self):
        used = {x["src"] for x in self.options()["order"]}
        return [self.first] + [p for p in self.docs if p in used and p != self.first]

    def passwords(self):
        return self.pw

    def close_docs(self):
        self.timer.stop()
        for d in self.docs.values():
            d.close()

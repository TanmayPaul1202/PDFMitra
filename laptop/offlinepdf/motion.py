"""Movement that shows what is happening: a picture of each tool at work, progress, and files coming and going."""
import gzip
import json
import sys
from functools import lru_cache

from PySide6.QtCore import QByteArray, QEasingCurve, QElapsedTimer, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .widgets import label

FAR = 16777215                  # Qt's "no limit" for heights


@lru_cache(1)
def book():
    """The drawings, made from the same source as the phone app's (scenes.js)."""
    from .engines import resource
    return json.loads(gzip.decompress(resource("art", "scenes.json.gz").read_bytes()))


@lru_cache(1)
def allowed():
    """False when Windows is set to show no animations."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        on = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)      # SPI_GETCLIENTAREAANIMATION
        return bool(on.value)
    except Exception:
        return True


def run(parent, ms, step, end=None, curve=QEasingCurve.OutCubic):
    """Call step(0..1) for a moment. The movement goes away with its parent."""
    if not allowed():
        step(1.0)
        if end:
            end()
        return None
    a = QVariantAnimation(parent, startValue=0.0, endValue=1.0, duration=ms, easingCurve=curve)
    a.valueChanged.connect(step)
    if end:
        a.finished.connect(end)
    a.start(QVariantAnimation.DeleteWhenStopped)
    return a


class Scene(QWidget):
    """Plays the little film of one tool, over and over or once."""

    def __init__(self, name, height=150, card=False):
        super().__init__()
        self.card, self.clock, self.loop = card, QElapsedTimer(), True
        self.timer = QTimer(self, interval=40)
        self.timer.timeout.connect(self.update)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.size_to(height)
        self.play(name)

    def size_to(self, height):
        self.setFixedSize(round(height * 1.6), height)

    def play(self, name, loop=True):
        self.name, self.loop = name, loop
        self.frames, self.drawn = book()["scenes"][name], (None, None)
        self.clock.start()
        if self.isVisible() and allowed():
            self.timer.start()
        self.update()

    def showEvent(self, e):
        self.clock.start()
        if allowed():
            self.timer.start()

    def hideEvent(self, e):
        self.timer.stop()

    def frame(self):
        n = len(self.frames)
        if not allowed():
            return n - 1 if not self.loop else int(n * .8)
        i = int(self.clock.elapsed() / (book()["seconds"] * 1000) * n)
        if self.loop:
            return i % n
        if i >= n - 1:
            self.timer.stop()
        return min(i, n - 1)

    def paintEvent(self, e):
        i = self.frame()
        if self.drawn[0] != i:
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">{self.frames[i]}</svg>'
            self.drawn = (i, QSvgRenderer(QByteArray(svg.encode())))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.card:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        self.drawn[1].render(p, QRectF(self.rect()))
        p.end()


class Bar(QWidget):
    """Progress. A band runs along it while the amount isn't known; after that it fills smoothly."""

    def __init__(self, height=8):
        super().__init__()
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.part, self.seen, self.clock = None, 0.0, QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self, interval=30)
        self.timer.timeout.connect(self.tick)

    def set(self, part):
        """How much is done, 0 to 1, or None when that isn't known."""
        if part is None or self.part is None or part < self.part:
            self.seen = 0.0
        self.part = part
        if self.isVisible():
            self.timer.start()
        self.update()

    def showEvent(self, e):
        self.timer.start()

    def hideEvent(self, e):
        self.timer.stop()

    def tick(self):
        if self.part is not None:
            self.seen += (self.part - self.seen) * .18
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        w, h = self.width(), self.height()
        p.setBrush(QColor("#DCE3F5"))
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        p.setBrush(QColor("#2340B8"))
        if self.part is None:
            size = w * .3
            at = (self.clock.elapsed() % 1500 / 1500) * (w + size) - size if allowed() else (w - size) / 2
            box = QRectF(max(0, at), 0, min(w, at + size) - max(0, at), h)
        else:
            box = QRectF(0, 0, max(h, w * (self.seen if allowed() else self.part)), h)
        p.drawRoundedRect(box, h / 2, h / 2)
        if self.part is not None and allowed():          # a light moving over the filled part: still at work
            p.setClipRect(box)
            x = (self.clock.elapsed() % 1400 / 1400) * (w + 60) - 60
            p.setBrush(QColor(255, 255, 255, 90))
            p.drawRoundedRect(QRectF(x, 0, 60, h), h / 2, h / 2)
        p.end()


class Stage(QFrame):
    """What the app is doing right now, in a picture, in words and as progress."""
    SHORTEST = 1300              # a job of a blink would show nothing at all

    def __init__(self, tool, stop):
        super().__init__(objectName="stage")
        self.tool, self.clock, self.end = tool, QElapsedTimer(), None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 12, 24, 12)
        lay.setSpacing(20)
        self.scene = Scene(tool.id, 150)
        lay.addWidget(self.scene)
        words = QVBoxLayout()
        words.setSpacing(4)
        self.title, self.line = label("", "dropTitle", True), label("", "muted", True)
        self.line.setTextFormat(Qt.PlainText)
        self.bar = Bar(12)
        self.stop = QPushButton("Stop")
        self.stop.clicked.connect(stop)
        words.addStretch()
        words.addWidget(self.title)
        words.addWidget(self.line)
        words.addSpacing(6)
        words.addWidget(self.bar)
        words.addSpacing(6)
        words.addWidget(self.stop, 0, Qt.AlignLeft)
        words.addStretch()
        lay.addLayout(words, 1)
        self.later = QTimer(self, singleShot=True)
        self.later.timeout.connect(self.finish)
        self.hide()

    def mood(self, name):
        from .widgets import restyle
        self.setProperty("mood", name)
        restyle(self)

    def work(self, line, part=None):
        """Show the tool at work. Called again for every file and every step."""
        if self.end is not None or self.isHidden():
            self.later.stop()
            self.end = None
            self.clock.start()
            self.scene.play(self.tool.id)
            self.scene.show()
            self.title.setText(book()["doing"].get(self.tool.id, "Working on it"))
            self.mood("work")
            for w in (self.bar, self.stop):
                w.show()
            self.stop.setEnabled(True)
            self.show()
        self.line.setText(line)
        self.bar.set(part)

    def over(self, good, bad):
        """All files are through: say how it went."""
        if self.isHidden():
            return
        self.end = (good, bad)
        self.stop.setEnabled(False)
        self.bar.set(1.0)
        self.later.start(max(0, self.SHORTEST - self.clock.elapsed()) if allowed() else 0)

    def finish(self):
        good, bad = self.end or (0, 0)
        if not good:
            return self.close_now()
        self.bar.hide()
        self.stop.hide()
        self.scene.play("done", loop=False)
        self.mood("done")
        self.title.setText("Your file is ready" if good == 1 else "Your files are ready")
        if bad:
            self.line.setText(f"{bad} {'file needs' if bad == 1 else 'files need'} your help. See the list below.")
        else:
            self.line.setText(f"Open {'it' if good == 1 else 'them'} from the list below.")

    def close_now(self):
        self.later.stop()
        self.end = None
        self.hide()


class Cover(QWidget):
    """A still picture of a widget, laid over it while it opens, so its words don't get squeezed."""

    def __init__(self, w):
        self.pic = w.grab()
        super().__init__(w)
        self.show()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#EEF2FC"))
        p.drawPixmap(0, self.height() - round(self.pic.height() / self.pic.devicePixelRatio()), self.pic)
        p.end()


def grow(w):
    """A new thing in a list slides out from under what is above it, so it is clear that it was added."""
    if not w.isVisible() or not allowed():
        return
    full = w.sizeHint().height()
    cover = Cover(w)

    def step(v):
        h = max(1, round(full * v))
        w.setMaximumHeight(h)
        cover.resize(w.width(), h)

    def end():
        w.setMaximumHeight(FAR)
        cover.deleteLater()
    step(0)
    run(w, 280, step, end)


def shake(w):
    """No: a short shake for something that didn't work."""
    lay = w.layout()
    m = lay.contentsMargins()
    from math import pi, sin

    def step(v):
        by = round(9 * sin(v * pi * 6) * (1 - v))
        lay.setContentsMargins(m.left() + by, m.top(), m.right() - by, m.bottom())
    if allowed():
        run(w, 450, step, lambda: lay.setContentsMargins(m), QEasingCurve.Linear)

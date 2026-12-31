"""The app window: a home screen with every tool, and one screen for the tool in use."""
import re
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon
from PySide6.QtWidgets import (QApplication, QBoxLayout, QButtonGroup, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from . import core, editor, motion, tools
from .runner import Runner
from .widgets import (STYLE, OptForm, Steps, art, label, load_fonts, open_file, picture, restyle, result_text, show_in_folder,
                      thumbnail)

LIBREOFFICE = "https://www.libreoffice.org/download/"
KIND_NAMES = {"image": "photos", "word": "Word files", "slides": "PowerPoint files", "sheet": "Excel files", "html": "web pages", "pdf": "PDFs"}
KIND_EXT = {"image": core.IMAGE_EXT, "word": {".doc", ".docx"}, "slides": {".ppt", ".pptx"}, "sheet": {".xls", ".xlsx"},
            "html": core.HTML_EXT, "pdf": {".pdf"}}
# offered after a tool has finished
NEXT = ["compress", "merge", "sign", "protect", "numbers"]
# errors that make no sense to retry with the same file
FINAL = {"damaged", "empty", "type", "wrong", "password"}


def scroller(inner):
    s = QScrollArea(widgetResizable=True)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    s.setWidget(inner)
    return s


class Drops(QFrame):
    """The place to add files: large while the list is empty, a slim bar after that."""
    files = Signal(list)

    def __init__(self, title, sub, pattern, icon, film=False):
        super().__init__(objectName="drop")
        self.pattern, self.last, self.icon = pattern, "", icon
        self.lay = QBoxLayout(QBoxLayout.LeftToRight, self)
        self.pic = picture(icon, 40)
        self.film = motion.Scene(icon, 190) if film else None          # shows what the tool does, while the list is empty
        self.title, self.sub = label(title, "dropTitle", True), label(sub, "muted", True)
        self.words = QVBoxLayout()
        self.words.setSpacing(0)
        self.words.addWidget(self.title)
        self.words.addWidget(self.sub)
        self.button = QPushButton("Choose files")
        self.button.clicked.connect(self.choose)
        self.lay.addStretch(0)
        self.lay.addWidget(self.pic)
        if self.film:
            self.lay.addWidget(self.film, 0, Qt.AlignHCenter)
        self.lay.addLayout(self.words, 1)
        self.lay.addWidget(self.button)
        self.lay.addStretch(0)
        self.big(False)

    def big(self, on):
        self.pic.setPixmap(art(self.icon, 96 if on else 40))
        self.lay.setDirection(QBoxLayout.TopToBottom if on else QBoxLayout.LeftToRight)
        self.lay.setContentsMargins(24, 30 if on else 10, 24, 30 if on else 10)
        self.lay.setSpacing(16 if on else 8)
        last = self.lay.count() - 1
        for at, much in ((0, on), (last - 2, not on), (last, on)):
            self.lay.setStretch(at, int(much))
        if self.film:
            self.film.setVisible(on)
            self.pic.setVisible(not on)
        middle = Qt.AlignHCenter if on else Qt.AlignLeft | Qt.AlignVCenter
        for w in (self.title, self.sub):
            w.setAlignment(middle)
        self.lay.setAlignment(self.pic, middle)
        self.lay.setAlignment(self.button, middle)
        self.button.setObjectName("go" if on else "")
        restyle(self.button)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding if on else QSizePolicy.Maximum)

    def choose(self):
        f, _ = QFileDialog.getOpenFileNames(self, "Choose files", self.last, self.pattern)
        if f:
            self.last = str(Path(f[0]).parent)
            self.files.emit(f)

    def glow(self, on):
        if bool(self.property("over")) == on:
            return
        self.setProperty("over", on)
        restyle(self)
        if on:
            self.before = self.title.text()
            self.title.setText("Let go to add them")
        elif self.title.text() == "Let go to add them":
            self.title.setText(self.before)


def pattern_for(kinds):
    ext = sorted(e for k in kinds for e in KIND_EXT[k])
    return "Files (" + " ".join("*" + e for e in ext) + ");;All files (*)"


class Row(QFrame):
    """One file in a tool's list."""

    def __init__(self, page, path, kind):
        super().__init__(objectName="row")
        self.page, self.path, self.kind, self.state, self.out, self.code = page, path, kind, "ready", None, None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 10, 10)
        top = QHBoxLayout()
        lay.addLayout(top)
        self.pic = picture(page.tool.id, 48)
        self.pic.setMinimumWidth(56)
        self.pic.setAlignment(Qt.AlignCenter)
        top.addWidget(self.pic)
        top.addSpacing(6)
        QTimer.singleShot(0, self, self.preview)
        words = QVBoxLayout()
        words.setSpacing(0)
        name = label(path if re.match("https?://", path) else Path(path).name, "name", True)
        self.status = label("Ready", "muted", True)
        for w in (name, self.status):
            w.setTextFormat(Qt.PlainText)
            w.setMinimumWidth(120)
            words.addWidget(w)
        top.addLayout(words, 1)

        def button(text, slot, tip=None):
            b = QPushButton(text)
            b.clicked.connect(slot)
            if tip:
                b.setToolTip(tip)
                b.setAccessibleName(tip)
            top.addWidget(b)
            return b
        self.open = button("Open", lambda: open_file(self.out[0] if len(self.out) == 1 else Path(self.out[0]).parent))
        self.show_in = button("Show in folder", lambda: show_in_folder(self.out[0]))
        self.get_libre = button("Get LibreOffice", lambda: QDesktopServices.openUrl(QUrl(LIBREOFFICE)))
        self.again = button("Try again", lambda: page.again(self))
        self.up = button("↑", lambda: page.shift(self, -1), "Move this file up")
        self.down = button("↓", lambda: page.shift(self, 1), "Move this file down")
        self.remove = button("Remove", lambda: page.remove(self))
        self.pass_box = QWidget()
        p = QHBoxLayout(self.pass_box)
        p.setContentsMargins(0, 4, 0, 0)
        self.password = QLineEdit(placeholderText="Password for this file")
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setMaximumWidth(240)
        self.password.returnPressed.connect(lambda: page.unlock(self))
        self.unlock = QPushButton("Unlock and continue")
        self.unlock.clicked.connect(lambda: page.unlock(self))
        p.addWidget(self.password)
        p.addWidget(self.unlock)
        p.addStretch()
        lay.addWidget(self.pass_box)
        self.bar = motion.Bar()
        lay.addWidget(self.bar)
        self.known = None                 # the password, kept only while the file is in the list
        self.set("ready", "Ready")

    def set(self, state, text, code=None):
        failed = state == "error" and self.state != "error" and self.isVisible()
        self.state, self.code = state, code
        self.status.setText(text)
        self.setProperty("state", state)
        restyle(self)
        self.refresh()
        if failed:
            motion.shake(self)

    def preview(self):
        pic = thumbnail(self.path, self.kind)
        if pic:
            self.pic.setPixmap(pic)

    def refresh(self):
        busy, group = bool(self.page.runner.now), self.page.tool.together
        self.open.setVisible(bool(self.out))
        self.show_in.setVisible(bool(self.out))
        self.get_libre.setVisible(self.code == "engine")
        self.again.setVisible(self.state == "error" and self.code not in FINAL and not group)
        self.pass_box.setVisible(self.code == "password")
        self.bar.setVisible(self.state == "working")
        order = group and self.state == "ready" and sum(r.state == "ready" for r in self.page.rows) > 1
        for b in (self.up, self.down):
            b.setVisible(order)
        for b in (self.up, self.down, self.again, self.unlock, self.remove):
            b.setEnabled(not busy)


class ToolPage(QWidget):
    def __init__(self, win, tool):
        super().__init__()
        self.win, self.tool, self.rows, self.editor, self.batch = win, tool, [], None, []
        self.settings = win.settings
        self.runner = Runner(self)
        self.runner.started.connect(self.on_started)
        self.runner.progress.connect(self.on_progress)
        self.runner.finished.connect(self.on_finished)
        self.runner.idle.connect(self.on_idle)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        bar = QFrame(objectName="top")
        head = QHBoxLayout(bar)
        head.setContentsMargins(20, 10, 20, 10)
        self.back = QPushButton("All tools")
        self.back.clicked.connect(win.home)
        head.addWidget(self.back)
        head.addSpacing(10)
        head.addWidget(picture(tool.id, 44))
        head.addSpacing(6)
        head.addWidget(label(tool.name, "title"))
        head.addSpacing(6)
        head.addWidget(label(tool.blurb, "muted"), 1)
        root.addWidget(bar)
        body = QHBoxLayout()
        body.setSpacing(0)
        root.addLayout(body, 1)
        lay = QVBoxLayout()
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        body.addLayout(lay, 1)

        names = " or ".join(KIND_NAMES[k] for k in tool.kinds)
        sub = {"compare": "Add two files, the older one first.", "merge": "They are joined in the order of the list.",
               "photos": "All photos go into one PDF, in the order of the list.",
               "html": "Pages saved from a browser work without internet."}.get(tool.id,
               "One file at a time." if tool.editor else "You can add several files.")
        self.drop = Drops(f"Drop {names} here", sub, pattern_for(tool.kinds), tool.id, film=True)
        self.drop.button.setText(f"Choose {names}" if len(tool.kinds) == 1 else "Choose files")
        self.drop.files.connect(self.add)
        self.stage = motion.Stage(tool, self.cancel)
        lay.addWidget(self.stage)
        lay.addWidget(self.drop)
        self.web = QLineEdit(placeholderText="Or type a web address, such as https://example.com (needs internet)")
        self.web.setAccessibleName("Web address")
        self.web.returnPressed.connect(self.add_web)
        lay.addWidget(self.web)
        self.web.setVisible(tool.id == "html")
        self.phone = QPushButton("Use your phone's camera")
        self.phone.clicked.connect(self.from_phone)
        lay.addWidget(self.phone, 0, Qt.AlignHCenter)
        self.phone.setVisible(tool.id in ("scan", "photos"))
        self.middle = QHBoxLayout()
        holder = QWidget(objectName="rows")
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.addStretch()
        self.files = scroller(holder)
        self.middle.addWidget(self.files, 1)
        lay.addLayout(self.middle, 1)

        self.more = QFrame(objectName="row")
        more = QVBoxLayout(self.more)
        more.addWidget(label("Do more with the new file", "name"))
        self.more_row = QHBoxLayout()
        more.addLayout(self.more_row)
        lay.addWidget(self.more)
        self.more.hide()

        side = QFrame(objectName="side")
        side.setFixedWidth(330)
        body.addWidget(side)
        s = QVBoxLayout(side)
        s.setContentsMargins(18, 16, 18, 18)
        s.setSpacing(10)
        self.form = Steps(self.settings) if tool.id == "workflow" else OptForm(tool.opts)
        if (tool.opts and not tool.editor) or tool.id == "workflow":
            s.addWidget(label("Steps" if tool.id == "workflow" else "Settings", "group"))
            inner = QWidget(objectName="sideIn")
            p = QVBoxLayout(inner)
            p.setContentsMargins(0, 0, 6, 0)
            p.addWidget(self.form)
            p.addStretch()
            s.addWidget(scroller(inner), 1)
        else:
            s.addWidget(label("How it works", "group"))
            for n, text in enumerate((f"Add your {names}.", "Make your changes on the page." if tool.editor else "Check the list.",
                                      f"Press “{tool.button}”. The new file is saved for you."), 1):
                s.addWidget(label(f"{n}. {text}", "muted", True))
            s.addStretch(1)
            self.form.setParent(self)
            self.form.hide()
        s.addWidget(label("Save in", "name"))
        self.folder_label = label("", "muted")
        self.folder_label.setTextFormat(Qt.PlainText)
        s.addWidget(self.folder_label)
        self.change, self.same = QPushButton("Change folder"), QPushButton("Use same folder")
        self.clear = QPushButton("Clear list")
        self.go = QPushButton(tool.button, objectName="go")
        self.go.setMinimumHeight(56)
        self.change.clicked.connect(self.pick_folder)
        self.same.clicked.connect(lambda: self.set_folder(""))
        self.clear.clicked.connect(self.clear_all)
        self.go.clicked.connect(self.start)
        two = QHBoxLayout()
        two.addWidget(self.change)
        two.addWidget(self.same)
        s.addLayout(two)
        s.addSpacing(6)
        s.addWidget(self.clear)
        s.addWidget(self.go)
        self.large = None
        self.set_folder(self.settings.value("folder", "", str))

    def offer_more(self):
        """After a job: other tools that can use the new file."""
        while self.more_row.count():
            w = self.more_row.takeAt(0).widget()
            if w:
                w.deleteLater()
        done = [r for r in self.rows if r.out]
        out = done[-1].out if done else []
        ready = bool(out) and len(out) == 1 and not self.runner.now and not self.editor and Path(out[0]).suffix.lower() == ".pdf"
        if ready:
            for t in [t for t in NEXT if t != self.tool.id][:4]:
                b = QPushButton(QIcon(art(t, 26)), tools.TOOLS[t].name)
                b.setIconSize(QSize(26, 26))
                b.clicked.connect(lambda _=0, t=t: self.win.use(tools.TOOLS[t], out))
                self.more_row.addWidget(b)
            self.more_row.addStretch()
        new = ready and self.more.isHidden()
        self.more.setVisible(ready)
        if new:
            motion.grow(self.more)

    # ---- adding files
    def add(self, paths):
        if self.runner.now:
            return
        self.stage.close_now()
        files = []
        for p in map(Path, paths):
            files += sorted(f for f in p.iterdir() if f.suffix.lower() in core.ALL_EXT) if p.is_dir() else [p]
        have = {r.path for r in self.rows if r.state == "ready"}
        for f in map(str, files):
            if f in have and self.tool.id != "merge":
                continue
            try:
                kind = core.detect(f)
                if kind not in self.tool.kinds:
                    raise core.ConvertError("wrong", f"{self.tool.name} works with {' or '.join(KIND_NAMES[k] for k in self.tool.kinds)}",
                                            "Choose another tool for this file, or add a different one.")
                row = Row(self, f, kind)
                if self.tool.editor and not self.editor:
                    if self.open_editor(f):
                        return
                    continue
            except core.ConvertError as e:
                row = Row(self, f, None)
                row.set("error", f"{e.title}. {e.help}", e.code)
            self.put(row)
        self.changed()

    def put(self, row):
        self.rows.append(row)
        self.list.insertWidget(self.list.count() - 1, row)
        if not self.editor:
            QTimer.singleShot(0, row, lambda: motion.grow(row))

    def from_phone(self):
        from .phonecam import PhoneDialog
        d = PhoneDialog(self)
        d.arrived.connect(lambda f: self.add([f]))
        d.exec()
        d.deleteLater()

    def add_web(self):
        a = self.web.text().strip()
        if a:
            self.put(Row(self, a if re.match("https?://", a) else "https://" + a, "html"))
            self.web.clear()
            self.changed()

    def open_editor(self, path):
        doc, pw = editor.open_with_password(self, path)
        if not doc:
            return False
        kind = editor.Organiser if self.tool.editor == "organise" else editor.PageEditor
        self.editor = kind(self.tool, path, doc, pw)
        self.middle.addWidget(self.editor, 1)
        self.files.hide()
        self.drop.hide()
        self.changed()
        return True

    def close_editor(self):
        if self.editor:
            self.editor.close_docs()
            self.editor.deleteLater()
            self.editor = None
            self.files.show()
            self.drop.show()

    # ---- list and folder
    def changed(self):
        busy, ready = bool(self.runner.now), len(self.waiting_rows())
        self.go.setEnabled(not busy and (ready > 0 or bool(self.editor)))
        many = ready > 1 and not self.tool.together
        self.go.setText("Working…" if busy else f"{self.tool.button} ({ready} files)" if many else self.tool.button)
        if self.editor:
            self.editor.setVisible(not busy)
        elif not self.large:
            self.drop.setVisible(not busy)
        self.clear.setText("Close this file" if self.editor else "Clear list")
        self.clear.setVisible((bool(self.rows) or bool(self.editor)) and not busy)
        for w in (self.change, self.same, self.drop, self.web, self.back, self.phone):
            w.setEnabled(not busy)
        self.form.setEnabled(not busy)
        for r in self.rows:
            r.refresh()
        empty = not self.rows and not self.editor
        if empty != self.large:
            self.large = empty
            self.drop.big(empty)
            self.files.setVisible(not empty and not self.editor)
        self.offer_more()

    def set_folder(self, folder):
        self.folder = folder if folder and Path(folder).is_dir() else ""
        self.settings.setValue("folder", self.folder)
        name = str(Path(self.folder)) if self.folder else "Same folder as the file"
        self.folder_label.setText(name if len(name) < 38 else "…" + name[-36:])
        self.folder_label.setToolTip(name)
        self.same.setVisible(bool(self.folder))
        self.changed()

    def pick_folder(self):
        f = QFileDialog.getExistingDirectory(self, "Save new files in", self.folder)
        if f:
            self.set_folder(f)

    def shift(self, row, by):
        ready = [r for r in self.rows if r.state == "ready"]
        at = ready.index(row) + by
        if 0 <= at < len(ready):
            a, b = self.rows.index(row), self.rows.index(ready[at])
            self.rows[a], self.rows[b] = self.rows[b], self.rows[a]
            for i, r in enumerate(self.rows):
                self.list.insertWidget(i, r)

    def remove(self, row):
        self.stage.close_now()
        self.rows.remove(row)
        self.list.removeWidget(row)
        row.deleteLater()
        self.changed()

    def clear_all(self):
        if self.editor:
            if not self.may_leave():
                return
            self.close_editor()
        else:
            for r in list(self.rows):
                self.remove(r)
        self.changed()

    # ---- running
    def waiting_rows(self):
        """Files to run next: new ones, or else the ones that stopped on something that can be fixed."""
        return [r for r in self.rows if r.state == "ready"] or \
            [r for r in self.rows if r.state == "error" and r.code not in FINAL and not self.tool.together]

    def job(self, rows, paths=None, opts=None, passwords=None):
        paths = paths or [r.path for r in rows]
        first = paths[0]
        web = re.match(r"https?://(?:www\.)?([^/?#]+)", first)
        docs = Path.home() / "Documents"
        folder = self.folder or (str(docs if docs.is_dir() else Path.home()) if web else str(Path(first).parent))
        return {"tool": self.tool.id, "rows": rows, "paths": paths, "folder": folder, "stem": web[1] if web else Path(first).stem,
                "opts": self.form.values() if opts is None else opts, "fonts": QFontDatabase.families(),
                "passwords": passwords or {r.path: r.known for r in rows if r.known}}

    def start(self):
        if self.editor:
            row = Row(self, self.editor.paths()[0], "pdf")
            self.put(row)
            self.batch = [row]
            return self.runner.start([self.job([row], self.editor.paths(), self.editor.options(), self.editor.passwords())])
        ready = self.waiting_rows()
        if not ready:
            return
        self.batch = ready
        for r in ready:
            r.out = None
            r.set("waiting", "Waiting")
        self.runner.start([self.job(ready)] if self.tool.together else [self.job([r]) for r in ready])

    def again(self, row):
        if not self.runner.now:
            row.set("ready", "Ready")
            self.batch = [row]
            self.runner.start([self.job([row])])

    def unlock(self, row):
        if self.runner.now or not row.password.text():
            return
        row.known = row.password.text()
        row.password.clear()
        if self.tool.together:
            for r in self.rows:
                if r.state == "error" and r.code in ("password", "group"):
                    r.set("ready", "Ready")
            self.start()
        else:
            self.again(row)

    def on_started(self, job):
        for r in job["rows"]:
            r.bar.set(None)
            r.set("working", "Working")
        self.at, self.steps = job, 0
        self.tell()
        self.changed()

    def tell(self, part=None):
        """Put the current file and step on the stage."""
        rows, batch = self.at["rows"], self.batch
        name = Path(rows[0].path).name if len(rows) == 1 else f"{len(rows)} files"
        n = 1 + sum(r.state in ("done", "warn", "error") for r in batch)
        line = name if self.tool.together or len(batch) < 2 else f"File {min(n, len(batch))} of {len(batch)}: {name}"
        self.stage.work(line + (f"\nStep {min(self.steps + 1, part[1])} of {part[1]}" if part else ""), part and part[0] / part[1])

    def on_idle(self):
        self.stage.over(sum(bool(r.out) and r.state in ("done", "warn") for r in self.batch), sum(r.state == "error" for r in self.batch))
        self.changed()

    def on_progress(self, job, done, total):
        for r in job["rows"]:
            if total > 1:
                r.bar.set(done / total)
                r.status.setText(f"Working: {min(done + 1, total)} of {total}")
        if total > 1:
            self.steps = done
            self.tell((done, total))

    def on_finished(self, job, m):
        if self.editor:
            self.editor_done(job, m)
            return
        for r in job["rows"]:
            if m[0] == "done":
                r.out = m[1]
                r.set("warn" if m[2] else "done", result_text(m))
            elif m[4] and m[4] != r.path and len(job["rows"]) > 1:
                r.set("error", f"Waiting for “{Path(m[4]).name}”", "group")
            elif len(job["rows"]) > 1 and not m[4]:       # nothing wrong with the files: keep them ready
                r.set("ready", result_text(m))
            else:
                r.set("error", result_text(m), m[1])

    def editor_done(self, job, m):
        row = job["rows"][0]
        if m[0] == "error":
            self.remove(row)
            QMessageBox.information(self, m[2], result_text(m))
            return
        self.close_editor()
        row.out = m[1]
        row.set("warn" if m[2] else "done", result_text(m))

    def cancel(self):
        self.stage.close_now()
        left, stopped = self.runner.cancel()
        for j in left:
            for r in j["rows"]:
                if self.editor:
                    self.remove(r)
                else:
                    r.set("ready", "Ready")
        if not stopped and self.runner.now:
            self.runner.now["rows"][0].status.setText("Finishing this file, then stopping")
            self.stage.work("Finishing this file, then stopping")
            self.stage.stop.setEnabled(False)
        self.changed()

    def may_leave(self):
        """Ask before throwing away work done by hand."""
        ed = self.editor
        touched = isinstance(ed, editor.PageEditor) and ed.options()["items"] or \
            isinstance(ed, editor.Organiser) and [(x["src"], x["page"], x["turn"]) for x in ed.options()["order"]] != \
            [(ed.first, i, 0) for i in range(len(ed.docs[ed.first]))]
        return not touched or QMessageBox.question(self, "Leave without saving?", "Your changes to this file will be lost.") == QMessageBox.Yes


class Home(QWidget):
    def __init__(self, win):
        super().__init__(objectName="body")
        self.win, self.waiting, self.kinds, self.cols = win, [], set(), 3
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        hero = QFrame(objectName="hero")
        h = QHBoxLayout(hero)
        h.setContentsMargins(28, 16, 36, 18)
        left = QVBoxLayout()
        left.setSpacing(4)
        left.addWidget(label("PDFMitra", "brand"))
        left.addWidget(label("Your friend for every PDF job", "heroTitle", True))
        left.addWidget(label(f"{len(tools.TOOLS)} tools that work without internet. Your files stay on this laptop.", "heroText", True))
        left.addSpacing(8)
        self.search = QLineEdit(placeholderText="Find a tool, such as merge or sign", clearButtonEnabled=True)
        self.search.setAccessibleName("Find a tool")
        self.search.setMinimumWidth(420)
        self.search.setMinimumHeight(44)
        self.search.textChanged.connect(self.show_cards)
        self.search.returnPressed.connect(self.first)
        left.addWidget(self.search)
        h.addLayout(left, 3)
        h.addStretch(2)
        self.mitra, self.film = picture("mitra", 170), motion.Scene("merge", 170, card=True)
        h.addWidget(self.mitra, 0, Qt.AlignBottom)
        h.addWidget(self.film, 0, Qt.AlignVCenter)
        self.film.hide()
        self.calm = QTimer(self, singleShot=True, interval=250)
        self.calm.timeout.connect(lambda: self.show_film(None))
        lay.addWidget(hero)
        body = QVBoxLayout()
        body.setContentsMargins(28, 14, 20, 0)
        body.setSpacing(12)
        lay.addLayout(body, 1)
        self.drop = Drops("", "", pattern_for(KIND_EXT), "photos")
        self.drop.pic.hide()
        self.drop.files.connect(self.add)
        self.clear = QPushButton("Clear")
        self.clear.clicked.connect(lambda: self.add([]))
        self.drop.layout().addWidget(self.clear)
        body.addWidget(self.drop)
        pills = QHBoxLayout()
        pills.setSpacing(8)
        self.pills, self.group = QButtonGroup(self), None
        for name in [None] + tools.GROUPS:
            b = QPushButton(name or "All tools", objectName="pill", checkable=True, checked=name is None)
            b.clicked.connect(lambda _=0, n=name: self.choose_group(n))
            self.pills.addButton(b)
            pills.addWidget(b)
        pills.addStretch()
        body.addLayout(pills)
        lay = body
        inner = QWidget(objectName="rows")
        g = QVBoxLayout(inner)
        g.setContentsMargins(0, 4, 8, 20)
        g.setSpacing(8)
        self.sections = []
        for group in tools.GROUPS:
            title = label(group, "group")
            grid = QGridLayout()
            grid.setSpacing(12)
            for col in range(4):
                grid.setColumnStretch(col, 1)
            cards = [self.card(t, inner) for t in tools.TOOLS.values() if t.group == group]
            g.addWidget(title)
            g.addLayout(grid)
            self.sections.append((title, grid, cards))
        self.none = label("No tool matches that. Try another word, such as “join” or “size”.", "muted")
        g.addWidget(self.none)
        g.addStretch()
        lay.addWidget(scroller(inner), 1)
        self.add([])

    WORDS = {"merge": "join combine", "split": "cut separate", "compress": "small size reduce", "photos": "jpg image picture", "ocr": "scan text",
             "protect": "lock password", "unlock": "password open", "points": "key points summarise ai", "translate": "language hindi gujarati english bhasha", "numbers": "numbering", "redact": "hide black",
             "sheet": "xls spreadsheet", "slides": "ppt", "word": "doc", "to_word": "doc", "to_slides": "ppt", "to_excel": "xls table",
             "sign": "signature", "organise": "organize reorder sort", "html": "website link url", "scan": "camera", "forms": "fill", "workflow": "automatic batch"}

    def card(self, t, parent):
        b = QPushButton(parent, objectName="card")      # without a parent, Windows would flash it as its own window
        b.setAccessibleName(f"{t.name}. {t.blurb}")
        b.setCursor(Qt.PointingHandCursor)
        row = QHBoxLayout(b)
        row.setContentsMargins(12, 12, 10, 12)
        row.setSpacing(12)
        row.addWidget(picture(t.id, 50), 0, Qt.AlignTop)
        v = QVBoxLayout()
        v.setSpacing(0)
        row.addLayout(v, 1)
        for text, name in ((t.name, "cardName"), (t.blurb, "muted")):
            w = label(text, name, True)
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
            v.addWidget(w)
        v.addStretch()
        b.setMinimumHeight(96)
        b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        b.clicked.connect(lambda: self.win.use(t, self.waiting))
        b.tool = t
        b.installEventFilter(self)
        return b

    def show_film(self, tool):
        self.film.setVisible(bool(tool))
        self.mitra.setVisible(not tool)
        if tool:
            self.film.play(tool.id)

    def eventFilter(self, w, e):
        if e.type() in (QEvent.Enter, QEvent.FocusIn):
            self.calm.stop()
            if self.film.isHidden() or self.film.name != w.tool.id:
                self.show_film(w.tool)
        elif e.type() in (QEvent.Leave, QEvent.FocusOut):
            self.calm.start()
        return False

    def add(self, files):
        self.waiting, self.kinds = files, set()
        for f in files:
            try:
                self.kinds.add(core.detect(f))
            except core.ConvertError:
                self.kinds |= {k for k, ext in KIND_EXT.items() if Path(f).suffix.lower() in ext}
        if files:
            what = f"“{Path(files[0]).name}”" if len(files) == 1 else f"these {len(files)} files"
            self.drop.title.setText(f"What do you want to do with {what}?")
            self.drop.sub.setText("Choose one of the tools below." if self.kinds else "No tool here can use this type of file.")
        else:
            self.drop.title.setText("Drop files here to see what you can do with them")
            self.drop.sub.setText("Or choose a tool first.")
        self.clear.setVisible(bool(files))
        self.show_cards()

    def show_cards(self, *_):
        q, any_ = self.search.text().lower().split(), False
        for title, grid, cards in self.sections:
            fit = []
            for c in cards:
                t = c.tool
                text = f"{t.name} {t.blurb} {self.WORDS.get(t.id, '')}".lower()
                ok = all(w in text for w in q) and (q or self.group in (None, t.group)) and (not self.waiting or self.kinds & set(t.kinds))
                c.setVisible(bool(ok))
                grid.removeWidget(c)
                if ok:
                    fit.append(c)
            for i, c in enumerate(fit):
                grid.addWidget(c, i // self.cols, i % self.cols)
            title.setVisible(bool(fit))
            any_ = any_ or bool(fit)
        self.none.setVisible(not any_)

    def choose_group(self, name):
        self.group = name
        self.search.clear()
        self.show_cards()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cols = 4 if self.width() > 1130 else 3
        if cols != self.cols:
            self.cols = cols
            for _, grid, _cards in self.sections:
                grid.setColumnStretch(3, 1 if cols == 4 else 0)
            self.show_cards()

    def first(self):
        fit = [c for _, _, cards in self.sections for c in cards if not c.isHidden()]
        if fit and self.search.text():
            fit[0].click()


def my_settings():
    """Saved choices. Carries them over from when the app was called Offline PDF."""
    new, old = QSettings("PDFMitra", "PDFMitra"), QSettings("OfflinePDF", "OfflinePDF")
    if not new.allKeys():
        for k in ("folder", "workflows"):
            if old.contains(k):
                new.setValue(k, old.value(k))
    return new


class Window(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or my_settings()
        self.setWindowTitle("PDFMitra")
        self.resize(1180, 800)
        self.setMinimumSize(900, 600)
        self.setAcceptDrops(True)
        self.stack = QStackedWidget(objectName="body")
        self.setCentralWidget(self.stack)
        self.start, self.page = Home(self), None
        self.stack.addWidget(self.start)

    def use(self, tool, files=()):
        if self.page:
            old, self.page = self.page, None
            old.close_editor()
            self.stack.removeWidget(old)
            old.deleteLater()
        self.page = ToolPage(self, tool)
        self.stack.addWidget(self.page)
        self.stack.setCurrentWidget(self.page)
        self.start.search.clear()
        self.page.drop.button.setFocus()
        if files:
            self.page.add(list(files))
        self.start.add([])

    def home(self):
        p = self.page
        if p:
            if p.runner.now or not p.may_leave():
                return
            p.close_editor()
            self.page = None
            self.stack.removeWidget(p)
            p.deleteLater()
        self.stack.setCurrentWidget(self.start)

    def target(self):
        return self.page if self.page else self.start

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and not (self.page and (self.page.runner.now or self.page.editor)):
            e.acceptProposedAction()
            self.target().drop.glow(True)

    def dragLeaveEvent(self, e):
        self.target().drop.glow(False)

    def dropEvent(self, e):
        self.target().drop.glow(False)
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if files:
            self.target().add(files)

    def closeEvent(self, e):
        if self.page:
            if not self.page.may_leave():
                return e.ignore()
            self.page.cancel()
            self.page.close_editor()
        e.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)      # the app's colours are made for light mode
    load_fonts()
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.png"))))
    win = Window()
    win.show()
    files = [a for a in sys.argv[1:] if Path(a).exists()]
    if files:
        win.start.add(files)
    return app.exec()

"""Take photos with a phone and have them arrive here. Works over the same Wi-Fi or the phone's hotspot, without internet."""
import io
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QVBoxLayout

from . import core
from .widgets import label

LIMIT = 40 * 1024 * 1024
PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PDFMitra</title>
<style>body{margin:0;background:#EEF2FC;color:#1D2547;font:18px/1.4 system-ui,sans-serif;text-align:center}header{background:#2340B8;color:#fff;padding:22px;font-weight:700;font-size:24px}
main{padding:24px;max-width:420px;margin:auto}label{display:block;background:#FFC02E;border-radius:14px;padding:18px;font-weight:700;font-size:21px;margin:14px 0}label.b{background:#fff;border:1px solid #A9B8E8;font-size:18px;padding:14px}
input{position:absolute;opacity:0;width:1px;height:1px}input:focus+*{outline:3px solid #2340B8}p.n{font-size:20px;font-weight:600;min-height:28px}</style>
<header>PDFMitra</header><main><p>Take a photo of each page. It goes straight to your laptop.</p>
<label>Take a photo<input type="file" accept="image/*" capture="environment"></label><label class="b">Choose from gallery<input type="file" accept="image/*" multiple></label><p class="n" role="status" id="n"></p></main>
<script>let sent=0;const n=document.getElementById("n");for(const i of document.querySelectorAll("input"))i.onchange=async()=>{const fs=[...i.files];i.value="";
for(const f of fs){n.textContent="Sending…";try{const r=await fetch(location.href,{method:"POST",body:f});if(!r.ok)throw 0;sent++;n.textContent=sent+(sent>1?" photos are":" photo is")+" on your laptop ✓"}
catch(e){n.textContent="That photo didn't arrive. Check that the window on your laptop is still open, then try again.";return}}}</script></html>"""


def addresses():
    """This computer's address in the local network, the most likely one first."""
    out = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))            # sends nothing, only picks the network card
        out.append(s.getsockname()[0])
    except OSError:
        pass
    finally:
        s.close()
    try:
        out += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    return [a for a in dict.fromkeys(out) if not a.startswith(("127.", "169.254.", "0."))]


class Receiver(QObject):
    """A small web page for the phone. The long random address is the key, and it ends when the window closes."""
    arrived = Signal(str)

    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.key, me = "/" + secrets.token_urlsafe(12), self

        class Handler(BaseHTTPRequestHandler):
            timeout = 60

            def reply(self, code, body=b"", kind="text/plain"):
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path != me.key:
                    return self.reply(404)
                self.reply(200, PAGE.encode(), "text/html; charset=utf-8")

            def do_POST(self):
                size = self.headers.get("Content-Length", "")
                if self.path != me.key or not size.isdigit() or not 0 < int(size) <= LIMIT:
                    self.close_connection = True
                    return self.reply(404 if self.path != me.key else 413)
                data = self.rfile.read(int(size))
                try:
                    if len(data) != int(size):
                        raise ValueError
                    self.reply(200) if me.keep(data) else self.reply(415)
                except (OSError, ValueError):
                    self.reply(500)

            def log_message(self, *a):
                pass
        self.folder, self.count, self.lock = Path(folder), 0, threading.Lock()
        self.server = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .2}, daemon=True).start()

    def url(self, address):
        return f"http://{address}:{self.server.server_port}{self.key}"

    def keep(self, data):
        """Save it only if it really is a photo."""
        from PIL import Image
        core._register_heif()
        try:
            with Image.open(io.BytesIO(data)) as im:
                ext = {"JPEG": ".jpg", "PNG": ".png", "HEIF": ".heic", "WEBP": ".webp"}[im.format]
                im.verify()
        except Exception:
            return False
        with self.lock:
            self.count += 1
            self.folder.mkdir(parents=True, exist_ok=True)
            f = core.free_name(self.folder, f"Phone photo {time.strftime('%Y-%m-%d %H.%M.%S')} {self.count}", ext)
            f.write_bytes(data)
        self.arrived.emit(str(f))
        return True

    def stop(self):
        threading.Thread(target=lambda: (self.server.shutdown(), self.server.server_close()), daemon=True).start()


class PhoneDialog(QDialog):
    arrived = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        import segno
        self.setWindowTitle("Use your phone's camera")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        lay.addWidget(label("Scan this with your phone's camera", "dropTitle"))
        self.receiver, found, self.n = None, addresses(), 0
        if found:
            self.receiver = Receiver(Path.home() / "Pictures" / "PDFMitra", self)
            self.receiver.arrived.connect(self.got)
            self.url = self.receiver.url(found[0])
            buf = io.BytesIO()
            segno.make(self.url, error="m").save(buf, kind="png", scale=7, border=3, dark="#1D2547")
            pic = QPixmap()
            pic.loadFromData(buf.getvalue())
            code = label("")
            code.setPixmap(pic)
            code.setAlignment(Qt.AlignCenter)
            lay.addWidget(code)
            link = label(self.url, "muted", True)
            link.setTextInteractionFlags(Qt.TextSelectableByMouse)
            link.setAlignment(Qt.AlignCenter)
            lay.addWidget(link)
            lay.addWidget(label("Phone and laptop must be on the same Wi-Fi, or connect the laptop to your phone's hotspot. Internet isn't needed. "
                                "If Windows asks about the network, choose “Allow”.", "muted", True))
            self.state = label("Waiting for the first photo…", "name")
        else:
            self.state = label("This laptop isn't on a network. Connect it to your Wi-Fi or to your phone's hotspot, then open this again.", "name", True)
        lay.addWidget(self.state)
        row = QHBoxLayout()
        row.addStretch()
        done = QPushButton("Done", objectName="go")
        done.clicked.connect(self.accept)
        row.addWidget(done)
        lay.addLayout(row)
        self.setFixedWidth(480)

    def got(self, path):
        self.n += 1
        self.state.setText(f"{self.n} photo{'s' if self.n > 1 else ''} received")
        self.arrived.emit(path)

    def done(self, code):
        if self.receiver:
            self.receiver.stop()
            self.receiver = None
        super().done(code)

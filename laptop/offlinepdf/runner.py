"""Runs jobs one after another, each in its own process."""
import multiprocessing as mp

from PySide6.QtCore import QObject, QTimer, Signal

from . import worker

# Office programs are left to finish a file; ending them by force could leave them open in the background
UNSTOPPABLE = {"word", "slides", "sheet"}


class Runner(QObject):
    started, progress, finished, idle = Signal(object), Signal(object, int, int), Signal(object, object), Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.queue, self.now = [], None
        self.timer = QTimer(self, interval=80)
        self.timer.timeout.connect(self.poll)

    def start(self, jobs):
        self.queue += jobs
        if not self.now:
            self.next()

    def next(self):
        self.now = None
        if not self.queue:
            self.timer.stop()
            self.idle.emit()
            return
        job = self.queue.pop(0)
        ctx = mp.get_context("spawn")
        self.conn, there = ctx.Pipe(duplex=False)
        self.proc = ctx.Process(target=worker.run, args=({k: v for k, v in job.items() if k != "rows"}, there))
        self.proc.start()
        there.close()
        self.now = job
        self.started.emit(job)
        self.timer.start()

    def poll(self):
        if not self.now:
            return
        result = None
        try:
            while result is None and self.conn.poll():
                m = self.conn.recv()
                if m[0] == "progress":
                    self.progress.emit(self.now, m[1], m[2])
                else:
                    result = m
        except (EOFError, OSError):
            result = ("error", "crash", "This file stopped the converter",
                      "It may be damaged. Your other files are not affected.", None)
        if result:
            job = self.now
            self.proc.join(5)
            self.conn.close()
            self.finished.emit(job, result)
            self.next()

    def cancel(self):
        """Stop now. Returns the jobs that were not done, or None if the current one must finish first."""
        left, self.queue = self.queue, []
        if self.now and self.now["tool"] in UNSTOPPABLE:
            return left, False
        if self.now:
            left.insert(0, self.now)
            self.proc.terminate()
            self.proc.join(5)
            self.conn.close()
            self.next()
        return left, True

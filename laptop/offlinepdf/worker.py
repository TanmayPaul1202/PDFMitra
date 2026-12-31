"""Runs one job in its own process, so a bad file can't freeze or crash the window."""
from . import core


def run(job, conn):
    from . import tools
    try:
        tool = tools.TOOLS[job["tool"]]
        c = tools.Ctx(job["folder"], job["stem"], job.get("passwords"), job.get("fonts"),
                      lambda done, total: conn.send(("progress", done, total)))
        out = tool.run(job["paths"] if tool.together else job["paths"][0], {**tool.defaults(), **job["opts"]}, c)
        conn.send(("done", out, c.warnings, c.notes))
    except core.ConvertError as e:
        conn.send(("error", e.code, e.title, e.help, e.path))
    except MemoryError:
        conn.send(("error", "memory", "This file is too big for the free memory",
                   "Close other programs, then try again.", None))
    except Exception as e:
        conn.send(("error", "unknown", "Something unexpected went wrong",
                   f"Try again. If it repeats, send this note with the file: {type(e).__name__}: {e}"[:300], None))
    finally:
        conn.close()

"""Finds Microsoft Office or LibreOffice on this computer and uses it to make PDFs."""
import base64
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .core import ConvertError

TIMEOUT = 300
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Paths travel in environment variables, so no file name is ever run as a command.
WORD_PS = r"""
$ErrorActionPreference='Stop'
$app = New-Object -ComObject Word.Application
try {
  $app.Visible = $false; $app.DisplayAlerts = 0; $app.AutomationSecurity = 3
  $doc = $app.Documents.Open($env:OPDF_IN, $false, $true, $false)
  $doc.ExportAsFixedFormat($env:OPDF_OUT, 17)
  $doc.Close(0)
} finally { $app.Quit(0) }
"""
SLIDES_PS = r"""
$ErrorActionPreference='Stop'
$app = New-Object -ComObject PowerPoint.Application
try {
  $app.AutomationSecurity = 3
  $doc = $app.Presentations.Open($env:OPDF_IN, -1, 0, 0)
  $doc.SaveAs($env:OPDF_OUT, 32)
  $doc.Close()
} finally { if ($app.Presentations.Count -eq 0) { $app.Quit() } }
"""

SHEET_PS = r"""
$ErrorActionPreference='Stop'
$app = New-Object -ComObject Excel.Application
try {
  $app.Visible = $false; $app.DisplayAlerts = $false; $app.AutomationSecurity = 3
  $doc = $app.Workbooks.Open($env:OPDF_IN, 0, $true)
  $doc.ExportAsFixedFormat(0, $env:OPDF_OUT)
  $doc.Close($false)
} finally { $app.Quit() }
"""
APPS = {"word": ("Word", WORD_PS), "slides": ("PowerPoint", SLIDES_PS), "sheet": ("Excel", SHEET_PS)}


def resource(*parts):
    """A file shipped with the app."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def has_office(kind):
    if sys.platform != "win32":
        return False
    import winreg
    prog = APPS[kind][0] + ".Application"
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r"\CLSID"))
        return True
    except OSError:
        return False


def find_libreoffice():
    here = Path(sys.executable).parent
    spots = [here / "LibreOffice" / "program" / "soffice.exe"]
    for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        if os.environ.get(var):
            spots.append(Path(os.environ[var]) / "LibreOffice" / "program" / "soffice.exe")
    for s in spots:
        if s.exists():
            return str(s)
    return shutil.which("soffice")


def available(kind):
    return has_office(kind) or bool(find_libreoffice())


def _run(cmd, env=None, cwd=None):
    try:
        subprocess.run(cmd, env=env, cwd=cwd, timeout=TIMEOUT, creationflags=NO_WINDOW,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except (subprocess.TimeoutExpired, OSError):
        return False


def _with_office(src, kind, out):
    script = APPS[kind][1]
    code = base64.b64encode(script.encode("utf-16-le")).decode()
    _run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", code],
         env={**os.environ, "OPDF_IN": str(src), "OPDF_OUT": str(out)})
    return out if out.exists() else None


def _with_libreoffice(exe, src, tmp):
    profile = (tmp / "lo-profile").as_uri()
    _run([exe, f"-env:UserInstallation={profile}", "--headless", "--norestore",
          "--convert-to", "pdf", "--outdir", str(tmp), str(src)])
    out = tmp / (src.stem + ".pdf")
    return out if out.exists() else None


def to_pdf(src, kind, tmp):
    """Return the finished PDF, or None if the file itself could not be opened."""
    office, libre = has_office(kind), find_libreoffice()
    if not office and not libre:
        app = APPS[kind][0]
        raise ConvertError("engine", f"{app} or LibreOffice is needed for this",
                           f"Install Microsoft {app} or the free LibreOffice once. "
                           "After that, this works without internet.")
    if office:
        made = _with_office(src, kind, tmp / "office.pdf")
        if made:
            return made
    return _with_libreoffice(libre, src, tmp) if libre else None


# ------------------------------------------------------- web pages and PDF/A

def find_browser():
    """Microsoft Edge comes with Windows; Chrome works the same way."""
    for var in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432", "LocalAppData"):
        for tail in (r"Microsoft/Edge/Application/msedge.exe", r"Google/Chrome/Application/chrome.exe"):
            if os.environ.get(var) and (Path(os.environ[var]) / tail).exists():
                return str(Path(os.environ[var]) / tail)
    return shutil.which("google-chrome") or shutil.which("chromium")


def html_to_pdf(address, tmp):
    exe = find_browser()
    if not exe:
        raise ConvertError("browser", "Microsoft Edge or Chrome is needed for this",
                           "Install one of them, then try again.")
    out = tmp / "page.pdf"
    cmd = [exe, "--headless", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer", "--disable-background-networking", "--disable-component-update",
           f"--user-data-dir={tmp / 'browser'}", f"--print-to-pdf={out}"]
    if sys.platform != "win32" and os.geteuid() == 0:
        cmd.append("--no-sandbox")
    _run(cmd + [address])
    return out if out.exists() else None


def find_ghostscript():
    ours = resource("ghostscript", "gswin64c.exe")
    return str(ours) if ours.exists() else shutil.which("gs")


def to_pdfa(tmp):
    """Turn tmp/in.pdf into tmp/out.pdf (PDF/A-2b)."""
    exe = find_ghostscript()
    if not exe:
        raise ConvertError("missing_part", "A part of this app is missing", "Install PDFMitra again.")
    from PIL import ImageCms
    (tmp / "srgb.icc").write_bytes(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    (tmp / "def.ps").write_text("""%!
[/_objdef {icc} /type /stream /OBJ pdfmark
[{icc} << /N 3 >> /PUT pdfmark
[{icc} (srgb.icc) (r) file /PUT pdfmark
[/_objdef {oi} /type /dict /OBJ pdfmark
[{oi} << /Type /OutputIntent /S /GTS_PDFA1 /DestOutputProfile {icc} /OutputConditionIdentifier (sRGB) >> /PUT pdfmark
[{Catalog} << /OutputIntents [ {oi} ] >> /PUT pdfmark
""")
    _run([exe, "-dPDFA=2", "-dBATCH", "-dNOPAUSE", "-dPDFACompatibilityPolicy=1", "-sDEVICE=pdfwrite",
          "-sColorConversionStrategy=RGB", "--permit-file-read=srgb.icc", "-sOutputFile=out.pdf",
          "def.ps", "in.pdf"], cwd=str(tmp))
    out = tmp / "out.pdf"
    return out if out.exists() else None

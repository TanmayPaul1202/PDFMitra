import os
from PyInstaller.utils.hooks import collect_data_files
DROP = ("opencv_videoio", "opengl32sw", "Qt6Quick", "Qt6Qml", "Qt6Pdf", "Qt6VirtualKeyboard", "Qt6Network",
        "Qt6OpenGL", "Qt6DBus", "d3dcompiler", "ucrtbase", "api-ms-win", "translations", "pymupdf\\layout", "pymupdf/layout")
a = Analysis(["main.py"], pathex=["."],
             datas=[("offlinepdf/icon.png", "offlinepdf")] + collect_data_files("py_mini_racer", includes=["*.dat", "*.bin", "*.dll"]) + collect_data_files("docx") + collect_data_files("pptx") + [("tessdata", "tessdata"), ("art", "art"), ("fonts", "fonts"), ("translate", "translate")]
             + [("gs/*", "ghostscript")],
             hiddenimports=["olefile", "msoffcrypto", "pillow_heif", "tesserocr", "pikepdf", "openpyxl", "pptx", "py_mini_racer", "segno"],
             excludes=["onnxruntime", "pymupdf.layout", "pymupdf4llm", "networkx", "tkinter", "PySide6.QtNetwork",
                       "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtOpenGL", "IPython", "pytest"])
keep = lambda t: not any(d.lower() in t[0].lower() for d in DROP)
a.binaries = [t for t in a.binaries if keep(t)]
a.datas = [t for t in a.datas if keep(t)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="PDFMitra", icon="icon.ico", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="PDFMitra")

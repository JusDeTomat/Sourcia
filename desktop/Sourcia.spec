# -*- mode: python ; coding: utf-8 -*-
# Build with desktop/build.sh (macOS / Linux) or desktop\build.ps1 (Windows).
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
ASSETS = ROOT / "desktop" / "assets"
VERSION = re.search(r'__version__ = "(.+)"', (ROOT / "backend" / "app" / "__init__.py").read_text()).group(1)

if sys.platform == "darwin":
    icon = str(ASSETS / "Sourcia.icns")
elif sys.platform == "win32":
    icon = str(ASSETS / "icon.png")  # converted to .ico by PyInstaller (needs Pillow)
else:
    icon = None

# The version, readable from the outside: the company console reads it in an uploaded ZIP, to offer the
# computers with an older one to update.
VERSION_FILE = ROOT / "build" / "sourcia-version.txt"
VERSION_FILE.parent.mkdir(exist_ok=True)
VERSION_FILE.write_text(VERSION)

a = Analysis(
    [str(ROOT / "desktop" / "sourcia_desktop.py")],
    pathex=[str(ROOT / "backend")],
    datas=[(str(ROOT / "backend" / "static"), "static"), (str(VERSION_FILE), ".")],
    hiddenimports=collect_submodules("app")
    + collect_submodules("uvicorn")
    + ["pymupdf"]
    + (["Vision", "objc", "Foundation"] if sys.platform == "darwin" else []),  # text recognition (OCR)
    excludes=["tkinter", "pytest", "psycopg", "psycopg_binary", "pymupdf.layout", "pymupdf4llm", "onnxruntime"],
)
# Unused parts of PyMuPDF: page-layout AI models (49 MB) and C headers.
a.datas = [d for d in a.datas if not d[0].startswith(("pymupdf/layout/resources", "pymupdf/mupdf-devel"))]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Sourcia",
    console=False,
    icon=icon,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Sourcia")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Sourcia.app",
        icon=icon,
        bundle_identifier="fr.sourcia.desktop",
        info_plist={
            "CFBundleDisplayName": "Sourcia",
            "CFBundleShortVersionString": VERSION,
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.productivity",
            "LSMinimumSystemVersion": "11.0",
        },
    )

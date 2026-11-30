# -*- mode: python ; coding: utf-8 -*-
# Construction : desktop/build.sh (macOS / Linux) ou desktop\build.ps1 (Windows).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
ASSETS = ROOT / "desktop" / "assets"

if sys.platform == "darwin":
    icon = str(ASSETS / "DocPME.icns")
elif sys.platform == "win32":
    icon = str(ASSETS / "icon.png")  # converti en .ico par PyInstaller (Pillow requis)
else:
    icon = None

a = Analysis(
    [str(ROOT / "desktop" / "docpme_desktop.py")],
    pathex=[str(ROOT / "backend")],
    datas=[(str(ROOT / "backend" / "static"), "static")],
    hiddenimports=collect_submodules("app") + collect_submodules("uvicorn") + ["pymupdf"],
    excludes=["tkinter", "pytest", "psycopg", "psycopg_binary"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DocPME",
    console=False,
    icon=icon,
)
coll = COLLECT(exe, a.binaries, a.datas, name="DocPME")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="DocPME.app",
        icon=icon,
        bundle_identifier="fr.docpme.desktop",
        info_plist={
            "CFBundleDisplayName": "DocPME",
            "CFBundleShortVersionString": "0.2.0",
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.productivity",
            "LSMinimumSystemVersion": "11.0",
        },
    )

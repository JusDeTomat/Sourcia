# -*- mode: python ; coding: utf-8 -*-
# Build with desktop/build.sh (macOS / Linux) or desktop\build.ps1 (Windows).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
ASSETS = ROOT / "desktop" / "assets"

if sys.platform == "darwin":
    icon = str(ASSETS / "Sourcia.icns")
elif sys.platform == "win32":
    icon = str(ASSETS / "icon.png")  # converted to .ico by PyInstaller (needs Pillow)
else:
    icon = None

a = Analysis(
    [str(ROOT / "desktop" / "sourcia_desktop.py")],
    pathex=[str(ROOT / "backend")],
    datas=[(str(ROOT / "backend" / "static"), "static")],
    hiddenimports=collect_submodules("app")
    + collect_submodules("uvicorn")
    + ["pymupdf"]
    + (["Vision", "objc", "Foundation"] if sys.platform == "darwin" else []),  # text recognition (OCR)
    excludes=["tkinter", "pytest", "psycopg", "psycopg_binary"],
)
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
            "CFBundleShortVersionString": "0.2.0",
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.productivity",
            "LSMinimumSystemVersion": "11.0",
        },
    )

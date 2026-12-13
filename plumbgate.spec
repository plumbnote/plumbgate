# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for PlumbGate native desktop application (Windows onedir)."""

import os
from pathlib import Path

block_cipher = None

ROOT = Path(SPECPATH).resolve()
ENTRY = ROOT / "plumbgate" / "gui" / "__main__.py"

datas = []
resources_dir = ROOT / "plumbgate" / "gui" / "resources"
if resources_dir.is_dir():
    datas.append((str(resources_dir), "plumbgate/gui/resources"))

policies_dir = ROOT / "policies"
if policies_dir.is_dir():
    datas.append((str(policies_dir), "policies"))

assets_dir = ROOT / "assets"
if assets_dir.is_dir():
    datas.append((str(assets_dir), "assets"))

# Design system: bundled fonts, Lucide icons and their licence files (plumbnote-common).
from PyInstaller.utils.hooks import collect_data_files

datas += collect_data_files("plumbnote_common")

icon_path = None
for candidate in (
    ROOT / "plumbgate" / "gui" / "resources" / "icon.ico",
    ROOT / "assets" / "icon.ico",
):
    if candidate.is_file():
        icon_path = str(candidate)
        break

a = Analysis(
    [str(ENTRY)],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "plumbgate",
        "plumbgate.gui",
        "plumbgate.gui.app",
        "plumbnote_common.qt",
        "PySide6.QtSvg",  # loaded lazily by plumbnote_common.qt.icon_pixmap
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.QtWebEngine",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.Qt3DCore",
        "PySide6.QtMultimedia",
        "tkinter",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PlumbGate",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PlumbGate",
)

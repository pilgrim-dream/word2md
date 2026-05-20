# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

# Collect PyMuPDF data files
pymupdf_datas = collect_data_files("fitz")

# Collect stylesheet
import os
datas = [(os.path.join(SPECPATH, "gui", "styles.qss"), "gui")]
datas.extend(pymupdf_datas)

# Hidden imports for libraries that use dynamic loading
hiddenimports = [
    "PIL",
    "PIL.Image",
    "docx",
    "docx.opc",
    "fitz",
    "fitz.utils",
]
hiddenimports.extend(collect_submodules("PIL"))
hiddenimports.extend(collect_submodules("docx"))

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# Single-folder bundle (portable, no install needed)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="Word2MD",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # No console window on Windows
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

# macOS .app bundle
if sys.platform == "darwin":
    app_bundle = BUNDLE(
        exe,
        name="Word2MD.app",
        icon=None,
        bundle_identifier="com.word2md.app",
        info_plist={
            "CFBundleName": "Word2MD",
            "CFBundleDisplayName": "Word2MD",
            "CFBundleShortVersionString": "1.0.0",
            "CFBundleVersion": "1.0.0",
            "NSHighResolutionCapable": True,
        },
    )

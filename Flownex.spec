# -*- mode: python ; coding: utf-8 -*-
"""Flownex.spec - PyInstaller recipe shared by the Windows and Linux CI jobs.

Build (from the repo root):
    pyinstaller --noconfirm --clean Flownex.spec

Result:
    dist/Flownex/Flownex(.exe)   <- onedir build (fast start, no unpacking)
We deliberately use onedir instead of onefile: a onefile bundle of ~500 MB
takes 30-60 s to unpack on an old CPU every single launch.
"""

import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

APP_NAME = "Flownex"

# Some libraries look up their own version through importlib.metadata while
# importing (pymatting does this unconditionally). Without their .dist-info
# folders the frozen app dies with "No package metadata was found for ...".
RUNTIME_METADATA = [
    "pymatting",
    "imageio",
    "onnxruntime",
    "numba",
    "llvmlite",
    "scikit-image",
    "scipy",
    "pooch",
]
metadata = [entry for name in RUNTIME_METADATA for entry in copy_metadata(name)]

# Files the app reads at runtime (window icon) + data needed by dependencies.
datas = [
    ("packaging/flownex.png", "."),
    ("assets/flownex_logo_nobg.png", "assets"),
    *collect_data_files("skimage"),
    *metadata,
]

# rembg loads its model classes dynamically, so PyInstaller cannot see them.
hiddenimports = collect_submodules("rembg.sessions") + [
    "rembg",
    "rembg.bg",
    "rembg.session_factory",
]

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Not used by Flownex; dropping them saves size and build time.
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "setuptools"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # GUI app: no terminal window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="packaging/flownex.ico" if sys.platform == "win32" else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)

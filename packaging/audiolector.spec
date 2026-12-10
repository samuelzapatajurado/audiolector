# -*- mode: python ; coding: utf-8 -*-
"""
Audiolector v1.0.0 — PyInstaller Specification (onedir mode, 100 % ONNX, sin PyTorch)
======================================================================================
Autor: Samuel Zapata Jurado
Institución: Corporación Universitaria Minuto de Dios – UNIMINUTO
Licencia: GNU AGPL-3.0

Estrategia:
- Modo `onedir` (arranque instantáneo < 1 s y cumplimiento limpio de LGPL para libsndfile).
- Empaquetado final en un único instalador con Inno Setup 6 (LZMA2/ultra64).
- Sin PyTorch ni spaCy: inferencia 100 % en ONNX Runtime (kokoro-onnx + PP-DocLayoutV3 + RapidOCR).
- Los modelos ONNX (~503 MB) se descargan una sola vez en `%LOCALAPPDATA%\\Audiolector\\modelos`.
"""

import os
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

block_cipher = None

spec_dir = os.path.abspath(SPECPATH)
project_root = (
    os.path.abspath(os.path.join(spec_dir, ".."))
    if os.path.basename(spec_dir) == "packaging"
    else spec_dir
)

# -----------------------------------------------------------------------------
# 1. Data Files (assets 100 % offline, licencias, documentación y metadatos)
# -----------------------------------------------------------------------------
datas = [
    (os.path.join(project_root, "ui_web", "assets"), os.path.join("ui_web", "assets")),
    (os.path.join(project_root, "audiolector.ico"), "."),
    (os.path.join(project_root, "LICENSE"), "."),
    (os.path.join(project_root, "THIRD_PARTY_LICENSES.md"), "."),
]

docs_dnda = os.path.join(project_root, "docs", "dnda")
if os.path.isdir(docs_dnda):
    datas.append((docs_dnda, os.path.join("docs", "dnda")))

for pkg in [
    "webview",
    "clr_loader",
    "pythonnet",
    "espeakng_loader",
    "kokoro_onnx",
    "phonemizer",
    "rapid_layout",
    "rapidocr",
    "language_tags",
    "segments",
    "csvw",
    "docx",
    "num2words",
]:
    try:
        items = collect_data_files(pkg)
        # Nunca incrustar pesos .onnx cacheados por error dentro del ejecutable
        items = [(src, dst) for src, dst in items if not src.lower().endswith(".onnx")]
        datas += items
    except Exception as e:
        print(f"Note: collect_data_files('{pkg}'): {e}")

# -----------------------------------------------------------------------------
# 2. Dynamic Libraries (.dll)
# -----------------------------------------------------------------------------
binaries = []
for pkg in [
    "onnxruntime",
    "soundfile",
    "espeakng_loader",
    "pymupdf",
    "webview",
    "clr_loader",
    "pythonnet",
    "cv2",
]:
    try:
        binaries += collect_dynamic_libs(pkg)
    except Exception as e:
        print(f"Note: collect_dynamic_libs('{pkg}'): {e}")

# -----------------------------------------------------------------------------
# 3. Hidden Imports
# -----------------------------------------------------------------------------
hidden_imports = [
    "audiolector",
    "motor_onnx",
    "servidor",
    "ui_web",
    "ui_web.app",
    "ui_web.bridge",
    "ui_web.nucleo",
    "ui_web.instancia_unica",
    "ui_web.wifi",
    "webview",
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "clr",
    "pythonnet",
    "clr_loader",
    "bottle",
    "kokoro_onnx",
    "onnxruntime",
    "espeakng_loader",
    "phonemizer",
    "phonemizer.backend",
    "phonemizer.backend.espeak",
    "phonemizer.backend.espeak.wrapper",
    "rapid_layout",
    "rapidocr",
    "pymupdf",
    "fitz",
    "cv2",
    "PIL",
    "PIL.Image",
    "PIL.PngImagePlugin",
    "PIL.JpegImagePlugin",
    "PIL.WebPImagePlugin",
    "PIL._webp",
    "PIL.features",
    "numpy",
    "soundfile",
    "_cffi_backend",
    "docx",
    "num2words",
    "shapely",
    "pyclipper",
    "omegaconf",
    "yaml",
    "requests",
    "urllib3",
    "certifi",
    "colorlog",
    "tqdm",
]

for mod in ["ui_web", "kokoro_onnx", "rapid_layout", "rapidocr", "phonemizer", "espeakng_loader"]:
    try:
        hidden_imports += collect_submodules(mod)
    except Exception:
        pass

# -----------------------------------------------------------------------------
# 4. Excluded Modules (0 PyTorch, 0 spaCy, 0 Tkinter/Qt/Jupyter)
# -----------------------------------------------------------------------------
excludes = [
    "torch",
    "torchaudio",
    "torchvision",
    "spacy",
    "thinc",
    "blis",
    "tkinter",
    "_tkinter",
    "customtkinter",
    "tkinterdnd2",
    "matplotlib",
    "scipy",
    "pandas",
    "IPython",
    "jupyter",
    "notebook",
    "pytest",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "wx",
    "gi",
    "pymupdf_layout",
    "pymupdf4llm",
]

main_script = os.path.join(project_root, "audiolector_main.py")
icon_path = os.path.join(project_root, "audiolector.ico")
version_info_path = os.path.join(spec_dir, "file_version_info.txt")

a = Analysis(
    [main_script],
    pathex=[project_root],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Excluir DLL de video de OpenCV (Audiolector nunca decodifica video; ahorra ~30 MB)
a.binaries = [
    b for b in a.binaries if "opencv_videoio_ffmpeg" not in os.path.basename(b[0]).lower()
]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Audiolector",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path if os.path.isfile(icon_path) else None,
    version=version_info_path if os.path.isfile(version_info_path) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="Audiolector",
)

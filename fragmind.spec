# -*- mode: python ; coding: utf-8 -*-
"""Specifica PyInstaller per FRAGMIND 2.1 (Windows, solo CPU).

Uso:
    .venv\\Scripts\\python.exe -m PyInstaller --clean --noconfirm fragmind.spec

Produce dist/FRAGMIND/FRAGMIND.exe con librerie, plugin Qt e risorse.
"""

from pathlib import Path

project_dir = Path(SPECPATH).resolve()

hiddenimports = [
    "scipy.ndimage",
    "scipy.optimize",
    "scipy.spatial",
    "scipy.special",
    "matplotlib.backends.backend_qtagg",
    "matplotlib.backends.backend_agg",
    "matplotlib.backends.backend_pdf",
    "pandas.io.formats.excel",
    "openpyxl",
    "openpyxl.styles",
    "tifffile",
    "PIL.Image",
    "reportlab.pdfbase._fontdata",
    "reportlab.pdfbase.ttfonts",
    "reportlab.platypus",
    "reportlab.pdfgen",
]

datas = [
    (str(project_dir / "assets" / "icon.png"), "assets"),
    (str(project_dir / "assets" / "icon.ico"), "assets"),
    (str(project_dir / "LEGGIMI_RAPIDO.txt"), "."),
    (str(project_dir / "README.md"), "."),
    (str(project_dir / "DATASET.md"), "."),
    (str(project_dir / "CHANGELOG.md"), "."),
    (str(project_dir / "LICENSE"), "."),
    (str(project_dir / "THIRD_PARTY_LICENSES.md"), "."),
    (str(project_dir / "CITATION.cff"), "."),
    (str(project_dir / "RELEASE_NOTES_v2.1.0.md"), "."),
    (str(project_dir / "references.bib"), "."),
    (str(project_dir / "docs" / "DESCRIZIONE_COMPLETA.md"), "docs"),
    (str(project_dir / "docs" / "VALIDATION.md"), "docs"),
]

excludes = [
    "pytest",
    "pypdf",
    "tests",
    "tkinter",
    "skimage",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.Qt3DCore",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtMultimedia",
    "PySide6.QtPdf",
]

a = Analysis(
    [str(project_dir / "main.py")],
    pathex=[str(project_dir)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FRAGMIND",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(project_dir / "assets" / "icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="FRAGMIND",
)

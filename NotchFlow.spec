# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for NotchFlow standalone Windows application."""

from PyInstaller.utils.hooks import collect_all, collect_submodules

hidden_imports = []
datas = [("assets/notchflow.ico", "assets")]
binaries = []

for pkg in ("winrt", "pycaw", "comtypes", "wmi", "qrcode"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hidden_imports += h
    except Exception:
        pass

hidden_imports += [
    "win32com.client",
    "win32timezone",
    "pythoncom",
    "pywintypes",
    "screen_brightness_control",
    "screen_brightness_control.config",
    "screen_brightness_control.exceptions",
    "screen_brightness_control.helpers",
    "screen_brightness_control.types",
    "screen_brightness_control.windows",
    "screen_brightness_control._debug",
    "screen_brightness_control._version",
]

excludes = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DExtras",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "tkinter",
    "pytest",
]

a = Analysis(
    ["notchflow/main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=list(set(hidden_imports)),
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
    name="NotchFlow",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/notchflow.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="NotchFlow",
)

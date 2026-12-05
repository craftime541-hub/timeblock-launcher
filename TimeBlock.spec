# -*- mode: python ; coding: utf-8 -*-
"""Empaquetado de TimeBlock Launcher con PyInstaller (modo carpeta).

Optimizado para reducir tamaño: solo módulos Qt necesarios (Widgets/Gui/Core).
"""

from pathlib import Path

block_cipher = None

EXCLUDED_MODULES = [
    "tkinter",
    "unittest",
    "pydoc_data",
    "test",
    # Qt/PySide6 no usados por la app
    "PySide6.QtNetwork",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2",
    "PySide6.QtQmlModels",
    "PySide6.QtQmlMeta",
    "PySide6.QtQmlWorkerScript",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
    "PySide6.QtVirtualKeyboard",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.QtPositioning",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtPrintSupport",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtUiTools",
    "PySide6.QtXml",
    "PySide6.QtStateMachine",
    "PySide6.QtSerialPort",
    "PySide6.QtRemoteObjects",
    "PySide6.QtSensors",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtGraphs",
    "PySide6.QtHttpServer",
]

# Archivos/binarios pesados que no se usan en una app Qt Widgets simple.
EXCLUDED_BIN_MARKERS = (
    "opengl32sw.dll",
    "Qt6Quick.dll",
    "Qt6Qml.dll",
    "Qt6QmlModels.dll",
    "Qt6QmlMeta.dll",
    "Qt6QmlWorkerScript.dll",
    "Qt6Pdf.dll",
    "Qt6VirtualKeyboard.dll",
    "Qt6Network.dll",
    "Qt6Svg.dll",
    "Qt6OpenGL.dll",
    "QtNetwork.pyd",
    "QtOpenGL",
    "QtQml",
    "QtQuick",
    "QtPdf",
    "QtVirtualKeyboard",
    "QtSvg",
    "QtWebEngine",
    "Qt3D",
    "QtDesigner",
    "translations",  # se excluyen todas; la app no depende de traducciones Qt
)

# Mantener solo plugins Qt necesarios.
KEEP_PLUGIN_DIRS = {"platforms", "styles", "imageformats", "iconengines", "generic", "platforminputcontexts"}


def _filter_entries(entries):
    filtered = []
    for dest, src, kind in entries:
        norm = dest.replace("\\", "/")
        base = Path(norm).name
        if base in EXCLUDED_BIN_MARKERS or any(m in norm for m in EXCLUDED_BIN_MARKERS):
            continue
        # Filtrar plugins Qt no necesarios
        if norm.startswith("PySide6/plugins/"):
            parts = norm.split("/")
            if len(parts) >= 3 and parts[2] not in KEEP_PLUGIN_DIRS:
                continue
        if norm.startswith("PySide6/translations/"):
            continue
        filtered.append((dest, src, kind))
    return filtered


a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    datas=[("assets", "assets")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDED_MODULES,
    noarchive=False,
)

a.binaries = _filter_entries(a.binaries)
a.datas = _filter_entries(a.datas)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TimeBlockLauncher",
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
    icon="assets/timeblock.ico",
    version="version_info.txt",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="TimeBlockLauncher",
)

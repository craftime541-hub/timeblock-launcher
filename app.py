#!/usr/bin/env python3
"""TimeBlock Launcher: interfaz de escritorio (PySide6)."""

from __future__ import annotations

import getpass
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QPointF, QProcess, QSize, QThread, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QIcon,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPalette,
    QPixmap,
    QPolygonF,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from mc import __version__
from mc import diagnostics, transfer, updates, updater
from mc.branding import APP_DESCRIPTION, APP_NAME, ISSUES_URL, NEW_ISSUE_URL
from mc.instance import Instance
from mc.manifest import load_manifest
from mc.modrinth import (
    find_missing_dependencies,
    install_missing_dependencies,
    install_optifine,
    install_version,
    jar_conflicts_with_minecraft,
    search_mods,
)
from mc.runner import prepare_launch
from mc.settings import UserSettings
from mc.storage import AppPaths, default_root, slugify
from mc.version import install_loader, latest_loader, loader_versions

LOADER_NAMES = {
    "vanilla": "Vanilla",
    "fabric": "Fabric",
    "forge": "Forge",
    "neoforge": "NeoForge",
}

LOADER_INFO = {
    "vanilla": "La versión oficial de Mojang, sin mods.",
    "fabric": "Ligero y popular para mods modernos.",
    "forge": "El estándar de los modpacks clásicos.",
    "neoforge": "La continuación moderna de Forge.",
}

# color de texto, fondo y borde para las etiquetas de cada loader
LOADER_COLORS = {
    "vanilla": ("#6fe08a", "rgba(111,224,138,0.13)", "rgba(111,224,138,0.32)"),
    "fabric": ("#e0c9a6", "rgba(224,201,166,0.13)", "rgba(224,201,166,0.32)"),
    "forge": ("#ff9a6b", "rgba(255,122,69,0.14)", "rgba(255,122,69,0.34)"),
    "neoforge": ("#ffc266", "rgba(255,180,84,0.14)", "rgba(255,180,84,0.34)"),
}

MEMORY_RE = re.compile(r"^\d+[MG]$", re.IGNORECASE)

# Caché y workers compartidos de versiones de loaders (para no bloquear la GUI).
_LOADER_CACHE: dict[tuple[str, str], list[dict]] = {}
_LOADER_PENDING: dict[tuple[str, str], "LoaderVersionsWorker"] = {}
_LOADER_WORKERS: set["LoaderVersionsWorker"] = set()

APP_STYLE = """
QWidget { color: #e7e9f2; font-family: 'Segoe UI'; font-size: 13px; }
QMainWindow, QWidget#central { background: #0f1117; }
QDialog { background: #101219; }
QLabel { background: transparent; }
QLabel#brand { font-size: 20px; font-weight: 700; color: #ffffff; }
QLabel#versionChip { color: #8b93a7; font-size: 11px; font-weight: 600;
                     background: #1a1e29; border: 1px solid #262c3b;
                     border-radius: 7px; padding: 2px 7px; }
QLabel#title { font-size: 28px; font-weight: 700; color: #ffffff; }
QLabel#muted { color: #98a0b5; }
QLabel#meta { color: #7d859a; font-size: 11px; }
QLabel#status { color: #98a0b5; font-size: 12px; }
QLabel#section { font-size: 12px; font-weight: 700; color: #aab2c7; }
QLabel#dialogTitle { font-size: 22px; font-weight: 700; color: #ffffff; }
QLabel#hint { color: #8b93a7; font-size: 12px; }
QLabel#statKey { color: #7f879c; font-size: 10px; font-weight: 700; }
QLabel#statValue { color: #eef0f7; font-size: 15px; font-weight: 600; }
QLabel#emptyTitle { font-size: 24px; font-weight: 700; color: #ffffff; }
QLabel#cardName { font-size: 13px; font-weight: 600; color: #eef0f7; }
QLabel#cardDetail { font-size: 11px; color: #8b93a7; }
QLabel#cardMeta { font-size: 10px; color: #6f778c; }
QFrame#sidebar { background: #141720; border: 1px solid #232838; border-radius: 16px; }
QFrame#hero { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 #1b2233, stop:0.55 #171b27, stop:1 #141823);
              border: 1px solid #272d3d; border-radius: 16px; }
QFrame#statCard { background: #161a24; border: 1px solid #242a39; border-radius: 12px; }
QFrame#warning { background: #2a2014; border: 1px solid #6b4a1f; border-radius: 10px; }
QFrame#warning QLabel { color: #ffd8a8; }
QFrame#warning QPushButton { padding: 5px 12px; }
QFrame#info { background: #14212a; border: 1px solid #24516b; border-radius: 10px; }
QFrame#info QLabel { color: #bfe6ff; }
QFrame#info QPushButton { padding: 5px 12px; }
QFrame#instanceCard { background: #191d28; border: 1px solid #242a39; border-radius: 11px; }
QFrame#instanceCard:hover { background: #1f2432; border-color: #313a52; }
QFrame#instanceCard[selected="true"] { background: #1f2a4d; border: 1px solid #4c6ef5; }
QListWidget#instanceList { background: transparent; border: none; outline: none; }
QListWidget#instanceList::item { background: transparent; border: none; padding: 0; margin: 0; }
QListWidget#instanceList::item:selected { background: transparent; }
QPushButton { background: #1c2030; border: 1px solid #2c3244; border-radius: 9px;
              padding: 8px 14px; color: #e7e9f2; font-weight: 500; }
QPushButton:hover { background: #262b3d; border-color: #3a4258; }
QPushButton:pressed { background: #1e2232; }
QPushButton:disabled { color: #5f6579; background: #161922; border-color: #232838; }
QPushButton#primary { background: #4c6ef5; border: 1px solid #5b7cfa; color: white;
                      font-weight: 600; padding: 9px 16px; }
QPushButton#primary:hover { background: #5b7cfa; border-color: #6d8bff; }
QPushButton#primary:disabled { background: #24304f; border-color: #2c3a5e; color: #7d879e; }
QPushButton#play { background: #2f9e68; border: 1px solid #3fce8a; color: white;
                   font-weight: 700; padding: 10px 26px; font-size: 14px; }
QPushButton#play:hover { background: #36b578; }
QPushButton#play:disabled { background: #1c2f27; border-color: #2a4638; color: #6a8378; }
QPushButton#danger { color: #ff8a95; }
QPushButton#danger:hover { background: #341c22; border-color: #6b2b36; }
QPushButton#ghost { background: transparent; border: 1px solid transparent; color: #9aa2b8;
                    padding: 6px 10px; font-weight: 500; }
QPushButton#ghost:hover { background: #1c202c; color: #e7e9f2; border-color: #262c3b; }
QPushButton#ghost:disabled { color: #565d70; background: transparent; }
QToolButton#overflow { background: transparent; border: 1px solid #2c3244; border-radius: 9px;
                       color: #c7cede; font-size: 18px; padding: 0px 10px; }
QToolButton#overflow:hover { background: #262b3d; }
QToolButton#overflow::menu-indicator { image: none; }
QLineEdit, QComboBox { background: #141823; border: 1px solid #2c3244; border-radius: 9px;
                       padding: 8px 11px; color: #e7e9f2; selection-background-color: #3b5bdb; }
QLineEdit:focus, QComboBox:focus { border-color: #4c6ef5; }
QLineEdit:disabled, QComboBox:disabled { color: #6a7185; background: #14161d; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView { background: #161a24; border: 1px solid #2c3244;
                              selection-background-color: #2f3b63; padding: 4px; outline: none; }
QCheckBox { spacing: 9px; color: #c9cede; }
QPlainTextEdit#log { background: #0b0d13; border: 1px solid #232838; border-radius: 12px;
                     color: #b9c1d6; font-family: 'Cascadia Mono', 'Consolas',
                     'Courier New', monospace; font-size: 12px; padding: 10px;
                     selection-background-color: #3b5bdb; }
QProgressBar { border: none; border-radius: 3px; background: #1b1f2b; max-height: 6px;
               min-height: 6px; text-align: center; }
QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                     stop:0 #4c6ef5, stop:1 #9b5cf6); border-radius: 3px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #2a3042; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #37405a; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QMenu { background: #161a24; border: 1px solid #2c3244; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 22px 7px 12px; border-radius: 6px; color: #dfe3ee; }
QMenu::item:selected { background: #2f3b63; }
QMenu::separator { height: 1px; background: #262c3b; margin: 5px 8px; }
QToolTip { background: #1b1f2b; color: #e7e9f2; border: 1px solid #2c3244; padding: 6px; }
"""


# --------------------------------------------------------------------------- utils
def loader_label(instance: Instance) -> str:
    name = LOADER_NAMES.get(instance.loader, instance.loader.title())
    if instance.loader == "vanilla":
        return name
    return f"{name} {instance.loader_version}"


def normalize_memory(text: str) -> str:
    return re.sub(r"\s+", "", text or "").upper()


def memory_ok(text: str) -> bool:
    return bool(MEMORY_RE.match(normalize_memory(text)))


def relative_time(value: str | None) -> str:
    if not value:
        return "Nunca"
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return value
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    seconds = (datetime.now(timezone.utc) - moment).total_seconds()
    if seconds < 60:
        return "Ahora mismo"
    if seconds < 3600:
        return f"Hace {int(seconds // 60)} min"
    if seconds < 86400:
        return f"Hace {int(seconds // 3600)} h"
    if seconds < 86400 * 7:
        return f"Hace {int(seconds // 86400)} d"
    return moment.astimezone().strftime("%d/%m/%Y")


def open_path(path: Path) -> None:
    path = Path(path)
    if not path.exists():
        return
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))


def _update_version_for(instance: Instance, jar_path: Path):
    """Devuelve la versión más nueva de Modrinth distinta a la instalada."""
    name = jar_path.name
    stem = name[:-4] if name.lower().endswith(".jar") else name
    candidate = stem.split("-")[0]
    try:
        versions = search_mods(candidate, instance.mc_version, instance.loader, limit=10)
    except Exception:  # noqa: BLE001
        return None
    for version in versions or []:
        filename = (version.file or {}).get("filename") or ""
        if filename and filename != jar_path.name:
            return version
    return None


def make_app_icon() -> QIcon:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    icon_file = base / "assets" / "timeblock.ico"
    if icon_file.exists():
        icon = QIcon(str(icon_file))
        if not icon.isNull():
            return icon

    pixmap = QPixmap(256, 256)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    gradient = QLinearGradient(0, 0, 256, 256)
    gradient.setColorAt(0.0, QColor("#4c6ef5"))
    gradient.setColorAt(1.0, QColor("#9b5cf6"))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(0, 0, 256, 256, 60, 60)
    painter.setBrush(QColor(255, 255, 255, 235))
    painter.drawPolygon(
        QPolygonF(
            [
                QPointF(94, 70),
                QPointF(94, 186),
                QPointF(190, 128),
            ]
        )
    )
    painter.end()
    return QIcon(pixmap)


def standard_icon(widget: QWidget, pixmap: QStyle.StandardPixmap) -> QIcon:
    return widget.style().standardIcon(pixmap)


def apply_badge(label: QLabel, text: str, loader: str | None) -> None:
    label.setText(text)
    if loader is None:
        foreground = "#9fb0ff"
        background = "rgba(76,110,245,0.16)"
        border = "rgba(76,110,245,0.35)"
    else:
        foreground, background, border = LOADER_COLORS.get(
            loader, LOADER_COLORS["vanilla"]
        )
    label.setStyleSheet(
        "color: %s; background: %s; border: 1px solid %s; border-radius: 9px;"
        " padding: 3px 10px; font-size: 11px; font-weight: 600;"
        % (foreground, background, border)
    )


# --------------------------------------------------------------------------- workers
class ManifestWorker(QThread):
    loaded = Signal(object, str, str, bool)
    failed = Signal(str)

    def __init__(self, root: Path, parent=None) -> None:
        super().__init__(parent)
        self.root = root

    def run(self) -> None:
        try:
            manifest, from_cache = load_manifest(self.root)
            versions = [
                (entry["id"], entry.get("type", "?"), entry.get("releaseTime", ""))
                for entry in manifest["versions"]
            ]
            self.loaded.emit(
                versions,
                manifest["latest"]["release"],
                manifest["latest"]["snapshot"],
                from_cache,
            )
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class InstallWorker(QThread):
    message = Signal(str)
    progress = Signal(int, int)
    finished_ok = Signal()
    failed = Signal(str)

    def __init__(
        self,
        app: AppPaths,
        mc_version: str,
        loader: str,
        loader_version: str | None,
        with_assets: bool,
        java: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.app = app
        self.mc_version = mc_version
        self.loader = loader
        self.loader_version = loader_version
        self.with_assets = with_assets
        self.java = java

    def run(self) -> None:
        try:
            install_loader(
                self.app,
                self.mc_version,
                self.loader,
                self.loader_version,
                with_assets=self.with_assets,
                log=self.message.emit,
                on_progress=lambda done, total: self.progress.emit(done, total),
                java=self.java,
            )
            self.finished_ok.emit()
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class JavaDetectWorker(QThread):
    """Detecta la versión de un Java sin bloquear la interfaz."""

    done = Signal(str, object)

    def __init__(self, path: str, parent=None) -> None:
        super().__init__(parent)
        self.path = path

    def run(self) -> None:
        try:
            from mc.launch import java_major

            self.done.emit(self.path, java_major(self.path))
        except Exception:  # noqa: BLE001
            self.done.emit(self.path, None)


class LaunchWorker(QThread):
    message = Signal(str)
    progress = Signal(int, int)
    ready = Signal(object)
    failed = Signal(str)

    def __init__(self, app: AppPaths, instance: Instance, account: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        self.app = app
        self.instance = instance
        self.account = account
        self.refreshed_account: dict | None = None

    def run(self) -> None:
        try:
            from mc import skin as skin_service

            if self.instance.skin:
                try:
                    skin_service.apply_local_skin(
                        self.instance,
                        Path(self.instance.skin),
                        username=self.instance.username,
                    )
                except Exception as exc:  # noqa: BLE001
                    self.message.emit(f"No se pudo aplicar la skin local: {exc}")
            # Repara también un CustomSkinLoader instalado que impida arrancar.
            try:
                skin_service.ensure_customskinloader(
                    self.instance, log=self.message.emit
                )
            except Exception as exc:  # noqa: BLE001
                self.message.emit(f"CustomSkinLoader: {exc}")

            account = dict(self.account) if self.account else None
            plan = prepare_launch(
                self.app,
                self.instance,
                verify_assets=True,
                log=self.message.emit,
                on_progress=lambda done, total: self.progress.emit(done, total),
                account=account,
            )
            if account and account.get("_refreshed"):
                self.refreshed_account = account["_refreshed"]
            self.ready.emit(plan)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class LoaderVersionsWorker(QThread):
    loaded = Signal(str, str, object)
    failed = Signal(str, str, str)

    def __init__(self, loader: str, mc_version: str) -> None:
        super().__init__()
        self.loader = loader
        self.mc_version = mc_version

    def run(self) -> None:
        try:
            versions = loader_versions(self.loader, self.mc_version)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(self.loader, self.mc_version, str(exc))
        else:
            self.loaded.emit(self.loader, self.mc_version, versions)


def _finish_loader_worker(key: tuple[str, str], worker: "LoaderVersionsWorker") -> None:
    if _LOADER_PENDING.get(key) is worker:
        _LOADER_PENDING.pop(key, None)
    _LOADER_WORKERS.discard(worker)
    worker.deleteLater()


# --------------------------------------------------------------------------- widgets
class InstanceCard(QFrame):
    clicked = Signal(str)
    activated = Signal(str)
    menu_requested = Signal(str, object)

    def __init__(self, instance: Instance, parent=None) -> None:
        super().__init__(parent)
        self.instance_id = instance.id
        self.search_text = (
            f"{instance.name} {instance.mc_version} "
            f"{loader_label(instance)} {instance.username}"
        ).lower()
        self.setObjectName("instanceCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setProperty("selected", False)
        self.setFixedHeight(62)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        row = QHBoxLayout()
        row.setContentsMargins(12, 9, 12, 9)
        row.setSpacing(2)

        dot = QFrame()
        dot.setFixedSize(8, 8)
        foreground, _, _ = LOADER_COLORS.get(
            instance.loader, LOADER_COLORS["vanilla"]
        )
        dot.setStyleSheet("background: %s; border: none; border-radius: 4px;" % foreground)

        self.name_label = QLabel(instance.name)
        self.name_label.setObjectName("cardName")
        self.name_label.setTextFormat(Qt.TextFormat.PlainText)
        self.name_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )

        self.last_label = QLabel(relative_time(instance.last_played))
        self.last_label.setObjectName("cardMeta")
        self.last_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.name_label, 1)
        top.addWidget(self.last_label, 0)

        self.detail_label = QLabel(
            f"MC {instance.mc_version}  ·  {loader_label(instance)}"
        )
        self.detail_label.setObjectName("cardDetail")
        self.detail_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )

        row.addLayout(top)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)
        layout.addLayout(top)
        layout.addWidget(self.detail_label)
        self.setToolTip(
            f"Minecraft {instance.mc_version} · {loader_label(instance)}\n"
            f"{instance.base_dir}"
        )

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.instance_id)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self.instance_id)
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:
        self.menu_requested.emit(self.instance_id, event.globalPos())


class StatCard(QFrame):
    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)
        key = QLabel(title)
        key.setObjectName("statKey")
        self.value = QLabel("—")
        self.value.setObjectName("statValue")
        self.value.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(key)
        layout.addWidget(self.value)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, text: str, tooltip: str = "") -> None:
        self.value.setText(text)
        self.setToolTip(tooltip)

    def sizeHint(self) -> QSize:
        return QSize(120, 54)


class JavaPathRow(QWidget):
    def __init__(self, value: str = "", parent=None) -> None:
        super().__init__(parent)
        self.edit = QLineEdit(value)
        self.edit.setPlaceholderText("Automático (JAVA_HOME o PATH)")
        detect = QPushButton("Detectar")
        detect.setObjectName("ghost")
        detect.clicked.connect(self._detect)
        browse = QPushButton("Examinar")
        browse.setObjectName("ghost")
        browse.clicked.connect(self._browse)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.edit, 1)
        layout.addWidget(detect)
        layout.addWidget(browse)

    def _browse(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar Java",
            self.edit.text() or "",
            "Java (java.exe java);;Todos los archivos (*)",
        )
        if filename:
            self.edit.setText(filename)

    def _detect(self) -> None:
        from mc.launch import list_java_installations
        try:
            installs = list_java_installations()
        except Exception:
            installs = []
        menu = QMenu(self)
        if not installs:
            action = menu.addAction("No se encontraron JDKs")
            action.setEnabled(False)
        else:
            auto = menu.addAction("Automático (recomendado)")
            auto.triggered.connect(lambda: self.edit.setText(""))
            menu.addSeparator()
            for item in installs:
                text = f"{item['label']}  ?  {item['path']}"
                action = menu.addAction(text)
                path = item["path"]
                action.triggered.connect(lambda checked=False, p=path: self.edit.setText(p))
        menu.exec(self.mapToGlobal(self.rect().bottomLeft()))

    def value(self) -> str:
        return self.edit.text().strip()


# --------------------------------------------------------------------------- dialogs
class CreateInstanceDialog(QDialog):
    def __init__(self, versions, defaults: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        defaults = defaults or {}
        self.setWindowTitle("Nueva instancia")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumWidth(540)

        self.name_edit = QLineEdit("Mi instancia")
        self.name_edit.selectAll()
        self.version_combo = QComboBox()
        self.loader_combo = QComboBox()
        self.loader_version_combo = QComboBox()
        self.username_edit = QLineEdit(
            defaults.get("username")
            or os.environ.get("USERNAME")
            or getpass.getuser()
        )
        self.memory_combo = QComboBox()
        self.memory_combo.setEditable(True)
        self.memory_combo.addItems(["1G", "2G", "4G", "6G", "8G", "12G", "16G"])
        self.memory_combo.setCurrentText(defaults.get("memory") or "4G")
        self.java_row = JavaPathRow(defaults.get("java") or "")
        self.assets_check = QCheckBox("Descargar assets ahora (recomendado)")
        self.assets_check.setChecked(bool(defaults.get("assets", True)))
        self.loader_info = QLabel(LOADER_INFO["vanilla"])
        self.loader_info.setObjectName("hint")
        self.status = QLabel("")
        self.status.setObjectName("hint")
        self.summary = QLabel("")
        self.summary.setObjectName("hint")
        self._listening: set[tuple[str, str]] = set()

        releases = [v for v in versions if v[1] == "release"]
        others = [v for v in versions if v[1] != "release"]
        for version_id, version_type, _ in releases + others:
            label = (
                version_id
                if version_type == "release"
                else f"{version_id}  ({version_type})"
            )
            self.version_combo.addItem(label, version_id)

        self.loader_combo.addItem("Vanilla", "vanilla")
        self.loader_combo.addItem("Fabric", "fabric")
        self.loader_combo.addItem("Forge", "forge")
        self.loader_combo.addItem("NeoForge", "neoforge")

        title = QLabel("Nueva instancia")
        title.setObjectName("dialogTitle")
        hint = QLabel(
            "Elige la versión de Minecraft y el loader. "
            "El launcher descargará solo lo que falte."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(11)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.addRow("Nombre", self.name_edit)
        form.addRow("Minecraft", self.version_combo)
        form.addRow("Loader", self.loader_combo)
        form.addRow("", self.loader_info)
        form.addRow("Versión del loader", self.loader_version_combo)
        form.addRow("Usuario (offline)", self.username_edit)
        form.addRow("Memoria", self.memory_combo)
        form.addRow("Java (opcional)", self.java_row)
        form.addRow("", self.assets_check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        self.create_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.create_button.setText("Crear")
        self.create_button.setObjectName("primary")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(14)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(self.summary)
        layout.addWidget(self.status)
        layout.addWidget(buttons)

        self.version_combo.currentIndexChanged.connect(self._refresh_loader_versions)
        self.loader_combo.currentIndexChanged.connect(self._on_loader_changed)
        self.loader_combo.currentIndexChanged.connect(self._refresh_loader_versions)
        self.loader_version_combo.currentIndexChanged.connect(self._update_summary)
        self.memory_combo.currentTextChanged.connect(self._update_summary)
        self.username_edit.textChanged.connect(self._update_summary)
        self._refresh_loader_versions()

    def _on_loader_changed(self, *_args) -> None:
        loader = self.loader_combo.currentData()
        self.loader_info.setText(LOADER_INFO.get(loader, ""))
        self._update_summary()

    def _refresh_loader_versions(self, *_args) -> None:
        loader = self.loader_combo.currentData()
        mc_version = self.version_combo.currentData()
        self._update_summary()

        if loader == "vanilla":
            self.loader_version_combo.blockSignals(True)
            self.loader_version_combo.clear()
            self.loader_version_combo.addItem("No aplica", None)
            self.loader_version_combo.setEnabled(False)
            self.loader_version_combo.blockSignals(False)
            self.status.setText("")
            return

        self.loader_version_combo.setEnabled(False)
        self.loader_version_combo.clear()
        self.loader_version_combo.addItem("Cargando…", None)
        self.status.setText(f"Buscando builds de {LOADER_NAMES[loader]}…")
        if not mc_version:
            return

        key = (loader, mc_version)
        cached = _LOADER_CACHE.get(key)
        if cached is not None:
            self._populate_versions(cached)
            return

        worker = _LOADER_PENDING.get(key)
        if worker is None:
            worker = LoaderVersionsWorker(loader, mc_version)
            _LOADER_PENDING[key] = worker
            _LOADER_WORKERS.add(worker)
            worker.finished.connect(
                lambda k=key, w=worker: _finish_loader_worker(k, w)
            )
            worker.start()
        if key not in self._listening:
            worker.loaded.connect(self._versions_loaded)
            worker.failed.connect(self._versions_failed)
            worker.finished.connect(
                lambda k=key: self._listening.discard(k)
            )
            self._listening.add(key)

    def _versions_loaded(self, loader: str, mc_version: str, versions) -> None:
        _LOADER_CACHE[(loader, mc_version)] = list(versions)
        if (
            self.loader_combo.currentData() == loader
            and self.version_combo.currentData() == mc_version
        ):
            self._populate_versions(list(versions))

    def _versions_failed(self, loader: str, mc_version: str, error: str) -> None:
        if (
            self.loader_combo.currentData() == loader
            and self.version_combo.currentData() == mc_version
        ):
            self.loader_version_combo.clear()
            self.loader_version_combo.addItem("Última (automática)", None)
            self.loader_version_combo.setEnabled(True)
            self.status.setText(f"No se pudieron cargar las builds: {error}")

    def _populate_versions(self, versions: list[dict]) -> None:
        loader = self.loader_combo.currentData()
        mc_version = self.version_combo.currentData()
        self.loader_version_combo.blockSignals(True)
        self.loader_version_combo.clear()
        if not versions:
            self.loader_version_combo.addItem("Última (automática)", None)
            self.status.setText(
                f"No hay builds publicadas de {LOADER_NAMES[loader]} "
                f"para {mc_version}."
            )
        else:
            for item in versions:
                version = item.get("version")
                if not version:
                    continue
                label = version
                if item.get("stable"):
                    label += "   ·  recomendada"
                self.loader_version_combo.addItem(label, version)
            stable_index = next(
                (i for i, item in enumerate(versions) if item.get("stable")),
                0,
            )
            self.loader_version_combo.setCurrentIndex(stable_index)
            self.status.setText(
                f"{len(versions)} builds de {LOADER_NAMES[loader]} "
                f"para {mc_version}."
            )
        self.loader_version_combo.setEnabled(True)
        self.loader_version_combo.blockSignals(False)
        self._update_summary()

    def _update_summary(self, *_args) -> None:
        loader = self.loader_combo.currentData()
        mc_version = self.version_combo.currentData() or "?"
        parts = [f"Minecraft {mc_version}"]
        if loader == "vanilla":
            parts.append("Vanilla")
        else:
            version = self.loader_version_combo.currentData()
            if version is None:
                version = "última"
            parts.append(f"{LOADER_NAMES.get(loader, loader)} {version}")
        parts.append(normalize_memory(self.memory_combo.currentText()) or "4G")
        parts.append(self.username_edit.text().strip() or "Steve")
        try:
            from mc.launch import recommended_java_major
            rec = recommended_java_major(self.version_combo.currentData() or "")
            if rec:
                parts.append(f"Java recomendado: {rec}")
        except Exception:
            pass
        self.summary.setText("   ·   ".join(parts))

    def values(self) -> dict:
        loader = self.loader_combo.currentData()
        return {
            "name": self.name_edit.text().strip(),
            "mc_version": self.version_combo.currentData(),
            "loader": loader,
            "loader_version": (
                self.loader_version_combo.currentData()
                if loader != "vanilla"
                else None
            ),
            "username": self.username_edit.text().strip() or "Steve",
            "memory": normalize_memory(self.memory_combo.currentText()) or "4G",
            "java": self.java_row.value() or None,
            "with_assets": self.assets_check.isChecked(),
        }

    def accept(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(
                self, "Falta el nombre", "Ponle un nombre a la instancia."
            )
            return
        if not self.version_combo.currentData():
            QMessageBox.warning(
                self, "Falta la versión", "Elige una versión de Minecraft."
            )
            return
        if not memory_ok(self.memory_combo.currentText()):
            QMessageBox.warning(
                self,
                "Memoria no válida",
                "Usa un valor como 2G, 4G u 8G.",
            )
            return
        if (
            self.loader_combo.currentData() != "vanilla"
            and self.loader_version_combo.currentText() == "Cargando…"
        ):
            QMessageBox.information(
                self,
                "Cargando builds",
                "Espera a que terminen de cargar las versiones del loader.",
            )
            return
        super().accept()


class EditInstanceDialog(QDialog):
    def __init__(self, instance: Instance, parent=None) -> None:
        super().__init__(parent)
        self.instance = instance
        self.setWindowTitle(f"Editar · {instance.name}")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumWidth(540)

        self.name_edit = QLineEdit(instance.name)
        self.username_edit = QLineEdit(instance.username)
        self.memory_combo = QComboBox()
        self.memory_combo.setEditable(True)
        self.memory_combo.addItems(["1G", "2G", "4G", "6G", "8G", "12G", "16G"])
        self.memory_combo.setCurrentText(instance.memory)
        self.java_row = JavaPathRow(instance.java or "")
        self.skin_path: str | None = instance.skin
        self.skin_status = QLabel()
        self.skin_status.setObjectName("hint")
        self.skin_status.setWordWrap(True)
        self.skin_preview = QLabel()
        self.skin_preview.setFixedSize(96, 96)
        self.skin_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.skin_preview.setStyleSheet("background:#11141c; border:1px solid #2a3142; border-radius:10px;")
        self._refresh_skin_status()
        self.skin_pick_btn = QPushButton("Elegir PNG…")
        self.skin_pick_btn.clicked.connect(self._pick_skin)
        self.skin_clear_btn = QPushButton("Quitar")
        self.skin_clear_btn.clicked.connect(self._clear_skin)
        skin_buttons = QWidget()
        skin_buttons_layout = QVBoxLayout(skin_buttons)
        skin_buttons_layout.setContentsMargins(0, 0, 0, 0)
        skin_buttons_layout.setSpacing(8)
        skin_buttons_layout.addWidget(self.skin_pick_btn)
        skin_buttons_layout.addWidget(self.skin_clear_btn)
        skin_buttons_layout.addStretch(1)
        skin_row = QWidget()
        skin_layout = QHBoxLayout(skin_row)
        skin_layout.setContentsMargins(0, 0, 0, 0)
        skin_layout.setSpacing(10)
        skin_layout.addWidget(self.skin_preview)
        skin_layout.addWidget(skin_buttons, 1)
        skin_layout.addStretch(1)

        title = QLabel("Editar instancia")
        title.setObjectName("dialogTitle")
        subtitle = QLabel(
            f"Minecraft {instance.mc_version}",
        )
        subtitle.setObjectName("hint")

        info = QLabel(
            f"Perfil actual: {loader_label(instance)}  ·  "
            "la versión y el loader solo cambian creando otra instancia."
        )
        info.setObjectName("hint")
        info.setWordWrap(True)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(11)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.addRow("Nombre", self.name_edit)
        form.addRow("Usuario (offline)", self.username_edit)
        form.addRow("Memoria", self.memory_combo)
        form.addRow("Java (opcional)", self.java_row)
        form.addRow("Skin", skin_row)
        form.addRow("", self.skin_status)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        save_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        save_button.setText("Guardar")
        save_button.setObjectName("primary")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(14)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(info)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _refresh_skin_status(self) -> None:
        if self.skin_path:
            name = Path(self.skin_path).name
            self.skin_status.setText(f"Skin seleccionada: {name}")
        else:
            self.skin_status.setText(
                "Opcional. En modo offline necesitas CustomSkinLoader (Fabric/Forge/NeoForge)."
            )
        try:
            from mc.skin import render_skin_preview

            pixmap = render_skin_preview(self.skin_path, size=96)
            self.skin_preview.setPixmap(pixmap)
        except Exception:
            self.skin_preview.setText("Sin vista")

    def _pick_skin(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Elegir skin (PNG)",
            str(Path.home()),
            "Imagen PNG (*.png);;Todos los archivos (*)",
        )
        if not path:
            return
        self.skin_path = path
        self._refresh_skin_status()

    def _clear_skin(self) -> None:
        self.skin_path = None
        self._refresh_skin_status()

    def values(self) -> dict:
        return {
            "name": self.name_edit.text().strip() or self.instance.name,
            "username": self.username_edit.text().strip() or "Steve",
            "memory": normalize_memory(self.memory_combo.currentText()) or "2G",
            "java": self.java_row.value() or None,
            "skin": self.skin_path,
        }

    def accept(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(
                self, "Falta el nombre", "El nombre no puede quedar vacío."
            )
            return
        if not memory_ok(self.memory_combo.currentText()):
            QMessageBox.warning(
                self, "Memoria no válida", "Usa un valor como 2G, 4G u 8G."
            )
            return
        super().accept()


class ModpackImportWorker(QThread):
    message = Signal(str)
    progress = Signal(int, int)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, app: AppPaths, mrpack: Path, name: str | None, defaults: dict, parent=None):
        super().__init__(parent)
        self.app = app
        self.mrpack = mrpack
        self.name = name
        self.defaults = defaults

    def run(self) -> None:
        try:
            from mc.modpack import import_mrpack
            instance = import_mrpack(
                self.app,
                self.mrpack,
                name=self.name,
                username=self.defaults.get("username") or "Steve",
                memory=self.defaults.get("memory") or "4G",
                java=self.defaults.get("java") or None,
                log=self.message.emit,
                on_progress=lambda done, total: self.progress.emit(done, total),
            )
            self.finished_ok.emit(instance)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class InstanceTransferWorker(QThread):
    message = Signal(str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, mode: str, app: AppPaths, path: Path, instance=None, parent=None):
        super().__init__(parent)
        self.mode = mode
        self.app = app
        self.path = path
        self.instance = instance

    def run(self) -> None:
        try:
            if self.mode == "export":
                result = transfer.export_instance(
                    self.instance, self.path, log=self.message.emit
                )
            else:
                result = transfer.import_instance(
                    self.app, self.path, log=self.message.emit
                )
            self.finished_ok.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class UpdateCheckWorker(QThread):
    found = Signal(object)
    up_to_date = Signal()
    failed = Signal(str)

    def __init__(self, current: str, parent=None) -> None:
        super().__init__(parent)
        self.current = current

    def run(self) -> None:
        try:
            info = updates.check_for_updates(self.current)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
            return
        if info is None:
            self.up_to_date.emit()
        else:
            self.found.emit(info)


class UpdateInstallWorker(QThread):
    message = Signal(str)
    progress = Signal(int, int)
    ready_to_apply = Signal(object)  # staged_dir path
    failed = Signal(str)

    def __init__(self, info: updates.UpdateInfo, parent=None) -> None:
        super().__init__(parent)
        self.info = info

    def run(self) -> None:
        try:
            archive = updater.download_update(
                self.info.url,
                expected_sha256=self.info.sha256,
                log=self.message.emit,
                on_progress=lambda done, total: self.progress.emit(done, total),
            )
            staged = updater.stage_update(archive, log=self.message.emit)
            self.ready_to_apply.emit(staged)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class MicrosoftLoginWorker(QThread):
    code_ready = Signal(object)
    message = Signal(str)
    success = Signal(object)
    failed = Signal(str)

    def __init__(self, client_id: str, parent=None) -> None:
        super().__init__(parent)
        self.client_id = client_id
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            from mc.microsoft_auth import start_device_code, poll_device_code, complete_login_from_ms_token
            device = start_device_code(self.client_id)
            self.code_ready.emit(device)
            token_data = poll_device_code(
                self.client_id,
                device,
                log=self.message.emit,
                should_cancel=lambda: self._cancel,
            )
            account = complete_login_from_ms_token(self.client_id, token_data, log=self.message.emit)
            self.success.emit(account)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))



class ReportDialog(QDialog):
    def __init__(self, main_window: "MainWindow", parent=None) -> None:
        super().__init__(parent or main_window)
        self.main = main_window
        self.setWindowTitle("Reportar un problema")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumSize(760, 680)
        self._screenshots: list[Path] = []

        title = QLabel("Reportar un problema")
        title.setObjectName("dialogTitle")
        hint = QLabel(
            "Describe qu? pas? y adjunta capturas. Al abrir GitHub podr?s "
            "pegarlas o arrastrarlas al reporte; tambi?n puedes guardar un ZIP "
            "con las capturas y los logs para adjuntarlo."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)

        self.type_combo = QComboBox()
        self.type_combo.addItem("Error / bug", "bug")
        self.type_combo.addItem("Sugerencia / mejora", "idea")
        self.type_combo.addItem("Pregunta", "question")

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Ejemplo: El juego no abre al usar Forge 1.20.1")

        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setPlaceholderText(
            "Qu? pas?:\n\n"
            "Pasos para reproducirlo:\n1.\n2.\n3.\n\n"
            "Qu? esperabas que pasara:\n"
        )

        self.include_diag_check = QCheckBox("Incluir diagn?stico (versi?n, SO, instancia y logs recientes)")
        self.include_diag_check.setChecked(True)

        shots_label = QLabel("Capturas")
        shots_label.setObjectName("section")
        self.shots_list = QListWidget()
        self.shots_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.shots_list.setMinimumHeight(120)
        self.add_shots_btn = QPushButton("Agregar capturas...")
        self.add_shots_btn.setObjectName("ghost")
        self.add_shots_btn.clicked.connect(self._add_screenshots)
        self.remove_shot_btn = QPushButton("Quitar")
        self.remove_shot_btn.setObjectName("ghost")
        self.remove_shot_btn.clicked.connect(self._remove_selected)
        self.open_shot_btn = QPushButton("Ver")
        self.open_shot_btn.setObjectName("ghost")
        self.open_shot_btn.clicked.connect(self._open_selected)

        shots_buttons = QHBoxLayout()
        shots_buttons.setSpacing(6)
        shots_buttons.addWidget(self.add_shots_btn)
        shots_buttons.addWidget(self.remove_shot_btn)
        shots_buttons.addWidget(self.open_shot_btn)
        shots_buttons.addStretch(1)

        self.status = QLabel("")
        self.status.setObjectName("hint")
        self.status.setWordWrap(True)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.addRow("Tipo", self.type_combo)
        form.addRow("T?tulo", self.title_edit)
        form.addRow("Descripci?n", self.desc_edit)
        form.addRow("", self.include_diag_check)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.copy_btn = QPushButton("Copiar reporte")
        self.copy_btn.clicked.connect(self._copy_report)
        self.zip_btn = QPushButton("Guardar paquete ZIP")
        self.zip_btn.clicked.connect(self._save_zip)
        self.github_btn = QPushButton("Abrir en GitHub")
        self.github_btn.setObjectName("primary")
        self.github_btn.clicked.connect(self._open_github)
        self.close_btn = QPushButton("Cerrar")
        self.close_btn.clicked.connect(self.reject)
        actions.addWidget(self.copy_btn)
        actions.addWidget(self.zip_btn)
        actions.addStretch(1)
        actions.addWidget(self.close_btn)
        actions.addWidget(self.github_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(shots_label)
        layout.addWidget(self.shots_list, 1)
        layout.addLayout(shots_buttons)
        layout.addWidget(self.status)
        layout.addLayout(actions)

    # ------------------------------------------------------------- screenshots
    def _add_screenshots(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Seleccionar capturas",
            str(Path.home()),
            "Im?genes (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;Todos los archivos (*.*)",
        )
        added = 0
        for name in files:
            path = Path(name)
            if path.exists() and path not in self._screenshots:
                self._screenshots.append(path)
                item = QListWidgetItem(path.name)
                item.setToolTip(str(path))
                item.setData(Qt.ItemDataRole.UserRole, str(path))
                self.shots_list.addItem(item)
                added += 1
        if added:
            self.status.setText(f"{len(self._screenshots)} captura(s) seleccionada(s).")

    def _selected_paths(self) -> list[Path]:
        paths: list[Path] = []
        for item in self.shots_list.selectedItems():
            raw = item.data(Qt.ItemDataRole.UserRole)
            if raw:
                paths.append(Path(str(raw)))
        return paths

    def _remove_selected(self) -> None:
        selected = set(str(p) for p in self._selected_paths())
        if not selected:
            return
        keep: list[Path] = []
        self.shots_list.clear()
        for path in self._screenshots:
            if str(path) in selected:
                continue
            keep.append(path)
            item = QListWidgetItem(path.name)
            item.setToolTip(str(path))
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.shots_list.addItem(item)
        self._screenshots = keep
        self.status.setText(f"{len(self._screenshots)} captura(s) seleccionada(s).")

    def _open_selected(self) -> None:
        paths = self._selected_paths() or self._screenshots[:1]
        for path in paths:
            open_path(path)

    # ----------------------------------------------------------------- report
    def _current_instance(self):
        return self.main._current_instance()

    def _collect_context(self) -> str:
        import platform

        lines = [
            f"- Launcher: {APP_NAME} {__version__}",
            f"- Sistema: {platform.system()} {platform.release()} ({platform.version()})",
            f"- Python: {platform.python_version()}",
            f"- Ejecutable: {'s? (frozen)' if getattr(sys, 'frozen', False) else 'no (c?digo fuente)'}",
            f"- Carpeta de datos: {self.main.app_paths.root}",
        ]
        instance = self._current_instance()
        if instance:
            mods_count = 0
            try:
                if instance.mods_dir.exists():
                    mods_count = len([p for p in instance.mods_dir.glob('*.jar') if p.is_file()])
            except OSError:
                mods_count = 0
            lines.extend(
                [
                    f"- Instancia: {instance.name} ({instance.id})",
                    f"- Minecraft: {instance.mc_version}",
                    f"- Loader: {instance.loader} {instance.loader_version or ''}".rstrip(),
                    f"- Java: {instance.java or 'autom?tico'}",
                    f"- Memoria: {instance.memory}",
                    f"- Mods instalados: {mods_count}",
                    f"- Carpeta instancia: {instance.base_dir}",
                ]
            )
            try:
                findings, sources = diagnostics.analyze(instance)
            except Exception:
                findings, sources = [], []
            if findings:
                lines.append("- Diagn?stico detectado:")
                for finding in findings[:5]:
                    lines.append(f"  - {finding.title}: {finding.detail}")
            if sources:
                lines.append("- Logs revisados:")
                for source in sources[:5]:
                    lines.append(f"  - {source}")
        else:
            lines.append("- Instancia: (ninguna seleccionada)")
        return "\n".join(lines)

    def _build_report(self) -> tuple[str, str]:
        kind = str(self.type_combo.currentData() or "bug")
        kind_label = self.type_combo.currentText()
        title = self.title_edit.text().strip() or "Reporte de problema"
        desc = self.desc_edit.toPlainText().strip() or "(sin descripci?n)"
        shots = self._screenshots
        shot_lines = "\n".join(f"- {p.name}" for p in shots) if shots else "- (sin capturas seleccionadas)"

        body_parts = [
            f"## Tipo\n{kind_label}",
            f"## Qu? pas?\n{desc}",
            "## Capturas\n"
            + (
                "Adjunto capturas en este reporte (nombres):\n" + shot_lines
                if shots
                else "No se adjuntaron capturas. Si puedes, agrega una imagen o video."
            ),
        ]
        if self.include_diag_check.isChecked():
            body_parts.append("## Contexto\n" + self._collect_context())
        body_parts.append(
            "## Notas\n"
            "Generado desde TimeBlock Launcher. Si guardaste el ZIP, adj?ntalo en GitHub "
            "(contiene capturas y logs)."
        )
        body = "\n\n".join(body_parts).strip() + "\n"

        prefix = {
            "bug": "[Bug]",
            "idea": "[Sugerencia]",
            "question": "[Pregunta]",
        }.get(kind, "[Reporte]")
        issue_title = f"{prefix} {title}"
        return issue_title, body

    # ---------------------------------------------------------------- actions
    def _copy_report(self) -> None:
        _, body = self._build_report()
        QApplication.clipboard().setText(body)
        self.status.setText("Reporte copiado al portapapeles.")

    def _save_zip(self) -> None:
        import zipfile
        from datetime import datetime

        issue_title, body = self._build_report()
        default_name = f"reporte-timeblock-{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
        target, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar paquete de reporte",
            str(Path.home() / "Desktop" / default_name),
            "ZIP (*.zip)",
        )
        if not target:
            return
        target_path = Path(target)
        try:
            with zipfile.ZipFile(target_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("reporte.txt", body)
                zf.writestr("titulo.txt", issue_title + "\n")
                # Capturas seleccionadas
                for shot in self._screenshots:
                    if shot.exists() and shot.is_file():
                        zf.write(shot, arcname=f"capturas/{shot.name}")
                # Logs ?tiles
                instance = self._current_instance()
                if self.include_diag_check.isChecked() and instance:
                    for name, path in (
                        ("logs/last-game.log", instance.base_dir / "last-game.log"),
                        ("logs/latest.log", instance.logs_dir / "latest.log"),
                    ):
                        if path.exists() and path.is_file() and path.stat().st_size <= 2_000_000:
                            zf.write(path, arcname=name)
                    crash = diagnostics.latest_crash_report(instance.game_dir)
                    if crash and crash.exists() and crash.is_file() and crash.stat().st_size <= 2_000_000:
                        zf.write(crash, arcname=f"logs/{crash.name}")
        except OSError as exc:
            QMessageBox.warning(self, "No se pudo guardar", f"No se pudo crear el ZIP:\n{exc}")
            return
        self.status.setText(f"Paquete guardado: {target_path}")
        open_path(target_path.parent)

    def _open_github(self) -> None:
        import urllib.parse

        issue_title, body = self._build_report()
        # GitHub limita la longitud de la URL; recortamos el cuerpo si hace falta.
        max_body = 6000
        body_url = body
        if len(body_url) > max_body:
            body_url = body_url[:max_body].rstrip() + "\n\n(Reporte recortado por longitud de URL. Adjunta el ZIP generado.)\n"
        query = urllib.parse.urlencode({"title": issue_title, "body": body_url})
        url = f"{NEW_ISSUE_URL}?{query}"
        QDesktopServices.openUrl(QUrl(url))
        self.status.setText(
            "Se abri? GitHub. Adjunta ah? tus capturas (arrastrar y soltar) o el ZIP guardado."
        )


class SettingsDialog(QDialog):
    def __init__(self, app: AppPaths, settings: UserSettings, parent=None) -> None:
        super().__init__(parent)
        self.app_paths = app
        self.setWindowTitle("Ajustes")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumWidth(560)

        self.username_edit = QLineEdit(str(settings.get("username") or ""))
        self.memory_combo = QComboBox()
        self.memory_combo.setEditable(True)
        self.memory_combo.addItems(["1G", "2G", "4G", "6G", "8G", "12G", "16G"])
        self.memory_combo.setCurrentText(str(settings.get("memory") or "4G"))
        self.java_row = JavaPathRow(str(settings.get("java") or ""))
        self.assets_check = QCheckBox("Descargar assets al crear una instancia")
        self.assets_check.setChecked(bool(settings.get("assets", True)))
        self.close_on_launch_check = QCheckBox("Ocultar el launcher mientras corre el juego")
        self.close_on_launch_check.setChecked(bool(settings.get("close_on_launch", False)))
        self.check_updates_check = QCheckBox("Buscar actualizaciones al iniciar")
        self.check_updates_check.setChecked(bool(settings.get("check_updates", True)))
        self.forget_update_btn = QPushButton("Olvidar versión omitida")
        self.forget_update_btn.setObjectName("ghost")
        self.forget_update_btn.clicked.connect(self._forget_skipped_update)

        self.ms_client_id_edit = QLineEdit(str(settings.get("ms_client_id") or ""))
        self.ms_client_id_edit.setPlaceholderText("Client ID de Azure (app pública)")
        self.ms_status_label = QLabel("")
        self.ms_status_label.setObjectName("hint")
        self.ms_status_label.setWordWrap(True)
        self.ms_login_btn = QPushButton("Iniciar sesión")
        self.ms_login_btn.setObjectName("ghost")
        self.ms_logout_btn = QPushButton("Cerrar sesión")
        self.ms_logout_btn.setObjectName("ghost")
        self._ms_device: dict | None = None
        self._settings = settings
        self._ms_account = settings.get("ms_account")
        self._ms_worker: MicrosoftLoginWorker | None = None
        self.ms_login_btn.clicked.connect(self._ms_login)
        self.ms_logout_btn.clicked.connect(self._ms_logout)
        self._refresh_ms_status()

        title = QLabel("Ajustes")
        title.setObjectName("dialogTitle")
        hint = QLabel(
            "Estos valores se usan como predeterminados en las instancias nuevas. "
            "Cada instancia puede sobrescribirlos."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(11)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.addRow("Usuario por defecto", self.username_edit)
        form.addRow("Memoria por defecto", self.memory_combo)
        form.addRow("Java por defecto", self.java_row)
        form.addRow("", self.assets_check)
        form.addRow("", self.close_on_launch_check)
        form.addRow("", self.check_updates_check)
        form.addRow("Actualizaciones", self.forget_update_btn)

        ms_row = QWidget()
        ms_layout = QHBoxLayout(ms_row)
        ms_layout.setContentsMargins(0, 0, 0, 0)
        ms_layout.setSpacing(6)
        ms_layout.addWidget(self.ms_login_btn)
        ms_layout.addWidget(self.ms_logout_btn)
        ms_layout.addStretch(1)
        form.addRow("Cuenta Microsoft", ms_row)
        form.addRow("Client ID", self.ms_client_id_edit)
        form.addRow("", self.ms_status_label)

        data_label = QLabel(str(app.root))
        data_label.setObjectName("hint")
        data_label.setWordWrap(True)
        data_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        data_row = QWidget()
        data_layout = QHBoxLayout(data_row)
        data_layout.setContentsMargins(0, 0, 0, 0)
        data_layout.setSpacing(6)
        data_layout.addWidget(data_label, 1)
        open_button = QPushButton("Abrir carpeta")
        open_button.setObjectName("ghost")
        open_button.clicked.connect(lambda: open_path(self.app_paths.root))
        data_layout.addWidget(open_button)
        form.addRow("Datos", data_row)

        about = QLabel(
            f"{APP_NAME} {__version__}\n"
            f"{APP_DESCRIPTION}"
        )
        about.setObjectName("hint")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        save_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        save_button.setText("Guardar")
        save_button.setObjectName("primary")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(14)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(about)
        layout.addWidget(buttons)

    def _refresh_ms_status(self) -> None:
        account = self._ms_account if isinstance(self._ms_account, dict) else None
        if account and account.get("username"):
            self.ms_status_label.setText(f"Sesión iniciada como: {account.get('username')}")
            self.ms_login_btn.setText("Cambiar cuenta")
            self.ms_logout_btn.setEnabled(True)
        else:
            self.ms_status_label.setText("Sin cuenta Microsoft (se usará modo offline).")
            self.ms_login_btn.setText("Iniciar sesión")
            self.ms_logout_btn.setEnabled(False)

    def _ms_login(self) -> None:
        client_id = self.ms_client_id_edit.text().strip()
        if not client_id:
            QMessageBox.warning(
                self,
                "Falta client_id",
                "Configura el Client ID de Azure (aplicación pública con permiso XboxLive.signin).",
            )
            return
        if self._ms_worker and self._ms_worker.isRunning():
            return
        self.ms_login_btn.setEnabled(False)
        self.ms_status_label.setText("Iniciando sesión...")
        worker = MicrosoftLoginWorker(client_id, self)
        self._ms_worker = worker
        worker.code_ready.connect(self._on_ms_code)
        worker.message.connect(lambda msg: self.ms_status_label.setText(msg))
        worker.success.connect(self._on_ms_success)
        worker.failed.connect(self._on_ms_failed)
        worker.finished.connect(lambda: self.ms_login_btn.setEnabled(True))
        worker.start()

    def _on_ms_code(self, device) -> None:
        import webbrowser
        msg = device.message or f"Ve a {device.verification_uri} y escribe el código: {device.user_code}"
        self.ms_status_label.setText(msg)
        try:
            webbrowser.open(device.verification_uri)
        except Exception:
            pass
        QMessageBox.information(self, "Inicio de sesión Microsoft", msg)

    def _on_ms_success(self, account_obj) -> None:
        self._ms_account = account_obj.to_dict()
        self._settings.set("ms_account", self._ms_account)
        self._settings.set("ms_client_id", self.ms_client_id_edit.text().strip())
        self._settings.set("account_type", "microsoft")
        self._refresh_ms_status()
        QMessageBox.information(self, "Cuenta Microsoft", f"Sesión iniciada como {account_obj.username}.")

    def _on_ms_failed(self, error: str) -> None:
        self.ms_status_label.setText(f"Error: {error}")
        QMessageBox.critical(self, "Cuenta Microsoft", error)

    def _ms_logout(self) -> None:
        self._ms_account = None
        self._settings.set("ms_account", None)
        self._settings.set("account_type", "offline")
        self._refresh_ms_status()

    def _forget_skipped_update(self) -> None:
        self._settings.set("update_skipped_version", "")
        self._settings.save()
        QMessageBox.information(
            self,
            "Actualizaciones",
            "Se olvidó la versión omitida. Volverá a avisar si sigue disponible.",
        )

    def values(self) -> dict:
        return {
            "username": self.username_edit.text().strip(),
            "memory": normalize_memory(self.memory_combo.currentText()) or "4G",
            "java": self.java_row.value(),
            "assets": self.assets_check.isChecked(),
            "close_on_launch": self.close_on_launch_check.isChecked(),
            "check_updates": self.check_updates_check.isChecked(),
            "ms_client_id": self.ms_client_id_edit.text().strip(),
            "ms_account": self._ms_account,
            "account_type": "microsoft" if self._ms_account else "offline",
        }

    def accept(self) -> None:
        if not memory_ok(self.memory_combo.currentText()):
            QMessageBox.warning(
                self, "Memoria no válida", "Usa un valor como 2G, 4G u 8G."
            )
            return
        super().accept()

    def reject(self) -> None:
        if self._ms_worker and self._ms_worker.isRunning():
            self._ms_worker.cancel()
            self._ms_worker.wait(2000)
        super().reject()


_ICON_MEMORY: dict[str, bytes] = {}


class ModIconWorker(QThread):
    """Descarga en segundo plano los iconos de los resultados de Modrinth."""

    loaded = Signal(str, bytes)

    def __init__(self, urls: list[str], parent=None) -> None:
        super().__init__(parent)
        self.urls = [u for u in urls if u]

    def run(self) -> None:
        for url in self.urls:
            data = _ICON_MEMORY.get(url)
            if data is None:
                try:
                    request = urllib.request.Request(
                        url, headers={"User-Agent": f"{APP_NAME}/{__version__}"}
                    )
                    with urllib.request.urlopen(request, timeout=15) as response:
                        data = response.read()
                    if not data:
                        continue
                    _ICON_MEMORY[url] = data
                except (urllib.error.URLError, OSError, ValueError):
                    continue
            self.loaded.emit(url, data)


class ModsWorker(QThread):
    results = Signal(list)
    failed = Signal(str)
    install_done = Signal(str)
    install_failed = Signal(str)
    deps_done = Signal(str, str)

    def __init__(self, instance: Instance, parent=None) -> None:
        super().__init__(parent)
        self.instance = instance
        self._query = ""
        self.pending_install = None
        self.pending_deps: list[str] | None = None

    def run(self) -> None:
        deps = self.pending_deps
        self.pending_deps = None
        if deps is not None:
            try:
                paths, not_found = install_missing_dependencies(
                    self.instance.mods_dir,
                    deps,
                    self.instance.mc_version,
                    self.instance.loader,
                )
            except Exception as exc:  # noqa: BLE001
                self.install_failed.emit(str(exc))
                return
            if paths:
                names = ", ".join(p.name for p in paths)
                self.deps_done.emit(names, ", ".join(not_found))
            elif not_found:
                self.deps_done.emit("", ", ".join(not_found))
            else:
                self.deps_done.emit("", "")
            return
        version = self.pending_install
        self.pending_install = None
        if version is not None:
            if version is False:
                self.install_failed.emit("No se encontró una actualización compatible en Modrinth.")
                return
            try:
                path = install_version(version, self.instance.mods_dir)
            except Exception as exc:  # noqa: BLE001
                self.install_failed.emit(str(exc))
                return
            if self.instance.loader in {"forge", "neoforge"} and jar_conflicts_with_minecraft(path):
                # Un mod con clases de Minecraft dentro no puede convivir con el
                # módulo JPMS "minecraft": el juego moriría antes de arrancar.
                try:
                    path.unlink()
                except OSError:
                    pass
                self.install_failed.emit(
                    f"{path.name} trae clases de Minecraft y rompe el arranque "
                    "de Forge/NeoForge; se conserva la versión instalada."
                )
                return
            self.install_done.emit(path.name)
            return
        try:
            versions = search_mods(
                self._query,
                self.instance.mc_version,
                self.instance.loader,
                limit=20,
            )
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
            return
        self.results.emit(versions)


class OptiFineWorker(QThread):
    install_done = Signal(str)
    install_failed = Signal(str)
    message = Signal(str)

    def __init__(self, instance: Instance, parent=None) -> None:
        super().__init__(parent)
        self.instance = instance
        self.pending = False

    def run(self) -> None:
        if not self.pending:
            return
        self.pending = False
        loader = self.instance.loader
        game_version = self.instance.mc_version
        try:
            self.message.emit(f"Buscando OptiFine compatible ({loader} {game_version})...")
            result = install_optifine(
                loader, game_version, self.instance.mods_dir, log=self.message.emit
            )
        except Exception as exc:  # noqa: BLE001
            self.install_failed.emit(str(exc))
            return
        if result is None:
            if loader == "forge":
                self.install_failed.emit(
                    "No hay OptiFine para Forge en Minecraft "
                    f"{game_version} en Modrinth.\n\n"
                    "El OptiFine oficial solo se publica en optifine.net: "
                    "descárgalo ahí y arrastra el .jar a la instancia con el "
                    "botón «Gestión de mods»."
                )
            else:
                self.install_failed.emit(
                    f"No se encontró OptiFine para {loader} en Minecraft "
                    f"{game_version}."
                )
            return
        slug, path = result
        self.install_done.emit(f"{slug} → {path.name}")


class CslInstallWorker(QThread):
    """Instala CustomSkinLoader en segundo plano (sin bloquear la GUI)."""

    message = Signal(str)

    def __init__(self, instance: Instance, parent=None) -> None:
        super().__init__(parent)
        self.instance = instance

    def run(self) -> None:
        from mc import skin as skin_service

        try:
            skin_service.ensure_customskinloader(
                self.instance,
                log=self.message.emit,
                install_even_without_skin=True,
            )
        except Exception as exc:  # noqa: BLE001
            self.message.emit(f"CustomSkinLoader: {exc}")


class LanStatusWorker(QThread):
    """Comprueba IP local, firewall, red de Windows y puertos del juego."""

    done = Signal(dict)

    def __init__(
        self, java_exe: str | None, game_pid: int | None, parent=None
    ) -> None:
        super().__init__(parent)
        self.java_exe = java_exe
        self.game_pid = game_pid

    def run(self) -> None:
        from mc import lan

        data = lan.snapshot(self.java_exe)
        data["ports"] = lan.listening_ports(self.game_pid) if self.game_pid else []
        self.done.emit(data)


class LanFixWorker(QThread):
    """Aplica un arreglo que requiere permiso de administrador."""

    done = Signal(str, bool)

    def __init__(self, kind: str, java_exe: str | None = None, parent=None) -> None:
        super().__init__(parent)
        self.kind = kind
        self.java_exe = java_exe

    def run(self) -> None:
        from mc import lan

        if self.kind == "firewall" and self.java_exe:
            ok = lan.allow_firewall(self.java_exe)
        elif self.kind == "network":
            ok = lan.make_network_private()
        else:
            ok = False
        self.done.emit(self.kind, ok)


class LanTestWorker(QThread):
    """Prueba la conexión TCP al mundo de otro equipo."""

    done = Signal(bool, str)

    def __init__(self, host: str, port: int, parent=None) -> None:
        super().__init__(parent)
        self.host = host
        self.port = port

    def run(self) -> None:
        from mc import lan

        ok, message = lan.test_connection(self.host, self.port)
        self.done.emit(ok, message)


class LanDialog(QDialog):
    """Multijugador LAN: firewall, red, IP/puerto y prueba de conexión."""

    def __init__(
        self,
        instance: Instance,
        java_exe: str | None,
        game_pid: int | None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.instance = instance
        self.java_exe = java_exe
        self.game_pid = game_pid
        self.setWindowTitle("Multijugador en LAN")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumWidth(580)

        self._status_worker: LanStatusWorker | None = None
        self._fix_worker: LanFixWorker | None = None
        self._test_worker: LanTestWorker | None = None
        self._ip: str | None = None
        self._ports: list[int] = []

        title = QLabel("Multijugador en LAN")
        title.setObjectName("dialogTitle")
        hint = QLabel(
            "Para jugar con otro equipo en la misma red: en el juego abre el "
            "mundo y pulsa «Abrir al LAN». Aquí verás la dirección exacta que "
            "debe usar el otro equipo. También puedes permitir el juego en el "
            "firewall y comprobar la red de Windows."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hint")

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.ip_label = QLabel("Comprobando…")
        self.ip_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        copy_ip = QPushButton("Copiar")
        copy_ip.setObjectName("ghost")
        copy_ip.clicked.connect(self._copy_ip)
        ip_row = QHBoxLayout()
        ip_row.addWidget(self.ip_label, 1)
        ip_row.addWidget(copy_ip)
        form.addRow("Tu IP:", ip_row)

        self.port_label = QLabel("Comprobando…")
        self.port_label.setWordWrap(True)
        self.port_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        refresh_btn = QPushButton("Actualizar")
        refresh_btn.setObjectName("ghost")
        refresh_btn.clicked.connect(self._refresh_status)
        self.copy_addr_btn = QPushButton("Copiar dirección")
        self.copy_addr_btn.setObjectName("ghost")
        self.copy_addr_btn.setEnabled(False)
        self.copy_addr_btn.clicked.connect(self._copy_address)
        port_row = QHBoxLayout()
        port_row.addWidget(self.port_label, 1)
        port_row.addWidget(refresh_btn)
        port_row.addWidget(self.copy_addr_btn)
        form.addRow("Dirección para el otro equipo:", port_row)

        self.firewall_label = QLabel("Comprobando…")
        self.firewall_label.setWordWrap(True)
        self.firewall_btn = QPushButton("Permitir")
        self.firewall_btn.setObjectName("ghost")
        self.firewall_btn.setEnabled(False)
        self.firewall_btn.clicked.connect(lambda: self._fix("firewall"))
        fw_row = QHBoxLayout()
        fw_row.addWidget(self.firewall_label, 1)
        fw_row.addWidget(self.firewall_btn)
        form.addRow("Firewall de Windows:", fw_row)

        self.network_label = QLabel("Comprobando…")
        self.network_label.setWordWrap(True)
        self.network_btn = QPushButton("Hacer privada")
        self.network_btn.setObjectName("ghost")
        self.network_btn.setEnabled(False)
        self.network_btn.clicked.connect(lambda: self._fix("network"))
        net_row = QHBoxLayout()
        net_row.addWidget(self.network_label, 1)
        net_row.addWidget(self.network_btn)
        form.addRow("Red de Windows:", net_row)

        test_title = QLabel("Probar conexión con el otro equipo")
        test_title.setObjectName("hint")
        self.test_input = QLineEdit()
        self.test_input.setPlaceholderText(
            "IP:puerto del otro equipo, por ejemplo 192.168.1.70:51043"
        )
        self.test_input.returnPressed.connect(self._run_test)
        self.test_btn = QPushButton("Probar")
        self.test_btn.clicked.connect(self._run_test)
        test_row = QHBoxLayout()
        test_row.addWidget(self.test_input, 1)
        test_row.addWidget(self.test_btn)
        self.test_result = QLabel("")
        self.test_result.setWordWrap(True)
        self.test_result.setObjectName("hint")

        tips = QLabel(
            "• Los dos equipos deben estar en la misma red (mismo router/WiFi).\n"
            "• El puerto cambia cada vez que se abre el mundo al LAN.\n"
            "• Con VPN activa la red local suele quedar bloqueada: apágala.\n"
            "• La red de invitados o el «aislamiento de clientes» del router "
            "impide que los equipos se vean aunque el firewall esté bien."
        )
        tips.setWordWrap(True)
        tips.setObjectName("hint")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addSpacing(6)
        layout.addWidget(test_title)
        layout.addLayout(test_row)
        layout.addWidget(self.test_result)
        layout.addSpacing(6)
        layout.addWidget(tips)
        layout.addWidget(buttons)

        self._refresh_status()

    def _refresh_status(self) -> None:
        if self._status_worker is not None:
            return
        self.ip_label.setText("Comprobando…")
        self.firewall_label.setText("Comprobando…")
        self.network_label.setText("Comprobando…")
        worker = LanStatusWorker(self.java_exe, self.game_pid, self)
        worker.done.connect(self._status_ready)
        worker.finished.connect(worker.deleteLater)
        self._status_worker = worker
        worker.start()

    def _status_ready(self, data: dict) -> None:
        self._status_worker = None
        self._ip = data.get("ip")
        self._ports = list(data.get("ports") or [])
        self.ip_label.setText(self._ip or "No se detectó una red local")

        if self._ports:
            address = f"{self._ip or 'IP'}:{self._ports[0]}"
            extra = ""
            if len(self._ports) > 1:
                ports = ", ".join(str(port) for port in self._ports)
                extra = f" (también escucha en: {ports})"
            self.port_label.setText(f"Comparte: <b>{address}</b>{extra}")
            self.copy_addr_btn.setEnabled(bool(self._ip))
        else:
            self.port_label.setText(
                "Abre el mundo y pulsa «Abrir al LAN» en el juego; después "
                "pulsa «Actualizar» para ver el puerto exacto."
            )
            self.copy_addr_btn.setEnabled(False)

        firewall = data.get("firewall")
        if firewall == "ok":
            self.firewall_label.setText("Permitido: pueden entrar a tus mundos.")
            self.firewall_btn.setEnabled(False)
        elif firewall == "missing":
            self.firewall_label.setText(
                "Falta permiso: nadie podrá entrar a tu mundo abierto al LAN."
            )
            self.firewall_btn.setEnabled(True)
        elif firewall == "blocked":
            self.firewall_label.setText(
                "Bloqueado por una regla del firewall: no acepta conexiones."
            )
            self.firewall_btn.setEnabled(True)
        else:
            self.firewall_label.setText(
                "Inicia el juego una vez y vuelve a abrir esta ventana para "
                "comprobarlo."
            )
            self.firewall_btn.setEnabled(False)

        public = data.get("public")
        if public is True:
            self.network_label.setText(
                "Marcada como Pública: Windows bloquea la red local."
            )
            self.network_btn.setEnabled(True)
        elif public is False:
            self.network_label.setText("Privada (correcto).")
            self.network_btn.setEnabled(False)
        else:
            self.network_label.setText("No se pudo comprobar.")
            self.network_btn.setEnabled(False)

    def _fix(self, kind: str) -> None:
        if self._fix_worker is not None:
            return
        if kind == "firewall":
            if not self.java_exe:
                return
            self.firewall_btn.setEnabled(False)
            self.firewall_label.setText("Pidiendo permiso de administrador…")
        else:
            self.network_btn.setEnabled(False)
            self.network_label.setText("Pidiendo permiso de administrador…")
        worker = LanFixWorker(kind, self.java_exe, self)
        worker.done.connect(self._fix_done)
        worker.finished.connect(worker.deleteLater)
        self._fix_worker = worker
        worker.start()

    def _fix_done(self, kind: str, ok: bool) -> None:
        self._fix_worker = None
        if not ok:
            QMessageBox.warning(
                self,
                "Multijugador",
                "No se pudo aplicar el cambio. ¿Cancelaste el permiso de "
                "administrador de Windows?",
            )
        self._refresh_status()

    def _run_test(self) -> None:
        if self._test_worker is not None:
            return
        raw = self.test_input.text().strip().replace(" ", "")
        if not raw:
            self.test_result.setText(
                "Escribe la dirección del otro equipo (IP:puerto)."
            )
            return
        host, _, port_text = raw.rpartition(":")
        if not host or not port_text.isdigit():
            self.test_result.setText(
                "Formato: IP:puerto (por ejemplo 192.168.1.70:51043)."
            )
            return
        self.test_btn.setEnabled(False)
        self.test_result.setText("Probando conexión…")
        worker = LanTestWorker(host, int(port_text), self)
        worker.done.connect(self._test_done)
        worker.finished.connect(worker.deleteLater)
        self._test_worker = worker
        worker.start()

    def _test_done(self, ok: bool, message: str) -> None:
        self._test_worker = None
        self.test_btn.setEnabled(True)
        self.test_result.setText(("✅ " if ok else "❌ ") + message)

    def _copy_ip(self) -> None:
        if self._ip:
            QApplication.clipboard().setText(self._ip)

    def _copy_address(self) -> None:
        if self._ip and self._ports:
            QApplication.clipboard().setText(f"{self._ip}:{self._ports[0]}")

    def _busy(self) -> bool:
        return (
            self._status_worker is not None
            or self._fix_worker is not None
            or self._test_worker is not None
        )

    def reject(self) -> None:
        if self._busy():
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self._busy():
            event.ignore()
            return
        super().closeEvent(event)


class ModsDialog(QDialog):
    def __init__(self, app: AppPaths, instance: Instance, parent=None) -> None:
        super().__init__(parent)
        self.app_paths = app
        self.instance = instance
        self.setWindowTitle("Gestión de mods")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumWidth(720)

        self._worker: ModsWorker | None = None
        self._icon_worker: ModIconWorker | None = None
        self._icon_rows: dict[str, list[int]] = {}
        self._results: list = []
        self._deps_dismissed: set[str] = set()
        self._pending_old_jar: Path | None = None

        title = QLabel("Gestión de mods")
        title.setObjectName("dialogTitle")
        hint = QLabel(
            "Busca en Modrinth y añade mods a esta instancia. Fabric, Forge y "
            "NeoForge cargan los mods y sus dependencias automáticamente. "
            "También puedes arrastrar archivos .jar aquí."
        )
        self.setAcceptDrops(True)
        hint.setObjectName("hint")
        hint.setWordWrap(True)

        self.filter_label = QLabel(
            f"Filtro activo: Minecraft {self.instance.mc_version} · {self.instance.loader} (solo resultados compatibles)"
        )
        self.filter_label.setObjectName("meta")

        self.search_line = QLineEdit()
        self.search_line.setPlaceholderText("Buscar mod (ej. sodium, lithium, create) y pulsa Enter...")
        self.search_line.textChanged.connect(self._on_query_changed)
        self.search_line.returnPressed.connect(self._on_search)
        self.search_btn = QPushButton("Buscar")
        self.search_btn.setObjectName("ghost")
        self.search_btn.clicked.connect(self._on_search)

        self.results_list = QListWidget()
        self.results_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.results_list.setWordWrap(True)
        self.results_list.setSpacing(2)
        self.results_list.setIconSize(QSize(32, 32))
        self.results_list.itemDoubleClicked.connect(self._on_install_selected)
        self.results_hint = QLabel("Sin búsquedas todavía.")
        self.results_hint.setObjectName("meta")

        self.install_btn = QPushButton("Instalar")
        self.install_btn.setObjectName("primary")
        self.install_btn.clicked.connect(self._on_install)

        self.installed_label = QLabel("Mods instalados")
        self.installed_label.setObjectName("section")
        self.installed_list = QListWidget()
        self.installed_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)

        self.toggle_btn = QPushButton("Activar/Desactivar")
        self.toggle_btn.setObjectName("ghost")
        self.toggle_btn.clicked.connect(self._on_toggle)
        self.update_btn = QPushButton("Actualizar")
        self.update_btn.setObjectName("ghost")
        self.update_btn.clicked.connect(self._on_update)
        self.update_all_btn = QPushButton("Actualizar todo")
        self.update_all_btn.setObjectName("ghost")
        self.update_all_btn.clicked.connect(self._on_update_all)
        self.remove_btn = QPushButton("Eliminar")
        self.remove_btn.setObjectName("ghost")
        self.remove_btn.clicked.connect(self._on_remove)
        self.open_btn = QPushButton("Abrir carpeta")
        self.open_btn.setObjectName("ghost")
        self.open_btn.clicked.connect(lambda: open_path(self.instance.mods_dir))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self.filter_label)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        search_row.addWidget(self.search_line, 1)
        search_row.addWidget(self.search_btn)
        layout.addLayout(search_row)

        layout.addWidget(self.results_list, 1)
        layout.addWidget(self.results_hint)
        install_row = QHBoxLayout()
        install_row.setSpacing(8)
        install_row.addWidget(self.install_btn)
        install_row.addWidget(self.toggle_btn)
        install_row.addWidget(self.update_btn)
        install_row.addWidget(self.update_all_btn)
        install_row.addWidget(self.remove_btn)
        install_row.addWidget(self.open_btn)
        install_row.addStretch(1)
        layout.addLayout(install_row)

        layout.addWidget(self.installed_label)
        layout.addWidget(self.installed_list, 1)
        layout.addWidget(buttons)

        QTimer.singleShot(0, self._check_dependencies)

    # ------------------------------------------------------------ installed
    def _refresh_installed(self) -> None:
        self.installed_list.clear()
        mods_dir = self.instance.mods_dir
        enabled = 0
        disabled = 0
        if mods_dir.exists():
            files = list(mods_dir.glob("*.jar")) + list(mods_dir.glob("*.jar.disabled"))
            for jar in sorted(files, key=lambda p: p.name.lower()):
                name = jar.name
                is_disabled = name.lower().endswith(".jar.disabled")
                label = name
                if is_disabled:
                    label = f"[Desactivado] {name[:-len('.disabled')]}"
                    disabled += 1
                else:
                    enabled += 1
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, str(jar))
                if is_disabled:
                    item.setForeground(QColor("#8b93a7"))
                self.installed_list.addItem(item)
        total = enabled + disabled
        if total == 0:
            self.installed_list.addItem("Sin mods instalados.")
        detail = f"{enabled} activos"
        if disabled:
            detail += f", {disabled} desactivados"
        self.installed_label.setText(f"Mods instalados ({total} · {detail})")
        QTimer.singleShot(0, self._check_dependencies)

    def _check_dependencies(self) -> None:
        try:
            missing = find_missing_dependencies(self.instance.mods_dir)
        except Exception:  # noqa: BLE001
            return
        if not missing:
            return
        key = ",".join(missing)
        if key in self._deps_dismissed:
            return
        names = ", ".join(missing)
        reply = QMessageBox.question(
            self,
            "Dependencias faltantes",
            (
                f"Faltan dependencias requeridas por tus mods:\n\n{names}\n\n"
                "¿Quieres instalarlas automáticamente desde Modrinth?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            self._deps_dismissed.add(key)
            return
        self._deps_dismissed.add(key)
        worker = self._take_worker()
        if worker is not None:
            return
        self._worker = ModsWorker(self.instance, self)
        self._worker.results.connect(self._on_results)
        self._worker.failed.connect(self._on_results_failed)
        self._worker.install_done.connect(self._on_install_done)
        self._worker.install_failed.connect(self._on_install_failed)
        self._worker.deps_done.connect(self._on_deps_done)
        self._worker.finished.connect(self._worker.deleteLater)
        self._worker.pending_deps = missing
        self._worker.start()

    def _selected_installed_path(self) -> Path | None:
        row = self.installed_list.currentRow()
        if row < 0:
            return None
        item = self.installed_list.item(row)
        if not item:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            return Path(str(data))
        name = item.text()
        if name == "Sin mods instalados.":
            return None
        return self.instance.mods_dir / name

    # ------------------------------------------------------------ search
    def _on_query_changed(self, text: str) -> None:
        if (text or "").strip():
            self.results_hint.setText("Pulsa Buscar para buscar en Modrinth.")

    def _take_worker(self) -> ModsWorker | None:
        """Devuelve el worker actual y lo descarta si ya terminó."""
        worker = self._worker
        self._worker = None
        running = False
        if worker is not None:
            try:
                running = worker.isRunning()
            except RuntimeError:
                running = False
        if running:
            return worker
        return None

    def _on_search(self) -> None:
        query = self.search_line.text().strip()
        if not query:
            return
        worker = self._take_worker()
        if worker is not None:
            return
        self._worker = ModsWorker(self.instance, self)
        self._worker.results.connect(self._on_results)
        self._worker.failed.connect(self._on_results_failed)
        self._worker.install_done.connect(self._on_install_done)
        self._worker.install_failed.connect(self._on_install_failed)
        self._worker.finished.connect(self._worker.deleteLater)
        self._worker._query = query
        self._worker.start()

    def _on_results(self, versions) -> None:
        self._results = list(versions or [])
        self.results_list.clear()
        self._icon_rows: dict[str, list[int]] = {}
        self.results_list.setIconSize(QSize(32, 32))
        for version in self._results:
            title = version.title or version.slug or version.project_id
            extra = ", ".join(version.loaders) or ", ".join(version.game_versions)
            text = f"{title}\n{version.slug}  ·  v{version.version_number}  ·  {extra}"
            item = QListWidgetItem(text)
            item.setToolTip(version.description or title)
            row = self.results_list.count()
            self.results_list.addItem(item)
            if version.icon_url:
                self._icon_rows.setdefault(version.icon_url, []).append(row)
        if not self._results:
            self.results_hint.setText("No se encontraron mods compatibles.")
        else:
            self.results_hint.setText(
                f"{len(self._results)} mod(s) compatible(s) con "
                f"Minecraft {self.instance.mc_version} · {self.instance.loader}"
            )
            self._load_result_icons()

    def _load_result_icons(self) -> None:
        urls = list(self._icon_rows)
        if not urls:
            return
        worker = ModIconWorker(urls, self)
        self._icon_worker = worker
        worker.loaded.connect(self._apply_icon)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _apply_icon(self, url: str, data: bytes) -> None:
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            return
        icon = QIcon(pixmap)
        for row in self._icon_rows.get(url, []):
            item = self.results_list.item(row)
            if item is not None:
                item.setIcon(icon)

    def _on_results_failed(self, error: str) -> None:
        self.results_hint.setText(f"Error: {error}")

    def _on_install_selected(self) -> None:
        row = self.results_list.currentRow()
        if row < 0 or row >= len(self._results):
            return
        version = self._results[row]
        worker = self._take_worker()
        if worker is not None:
            return
        self._worker = ModsWorker(self.instance, self)
        self._worker.results.connect(self._on_results)
        self._worker.failed.connect(self._on_results_failed)
        self._worker.install_done.connect(self._on_install_done)
        self._worker.install_failed.connect(self._on_install_failed)
        self._worker.finished.connect(self._worker.deleteLater)
        self._worker.pending_install = version
        self._worker.start()

    def _on_install(self) -> None:
        row = self.results_list.currentRow()
        if row < 0 or row >= len(self._results):
            QMessageBox.information(
                self, "Mod", "Selecciona un mod de la lista de búsqueda."
            )
            return
        worker = self._take_worker()
        if worker is not None:
            return
        self._worker = ModsWorker(self.instance, self)
        self._worker.results.connect(self._on_results)
        self._worker.failed.connect(self._on_results_failed)
        self._worker.install_done.connect(self._on_install_done)
        self._worker.install_failed.connect(self._on_install_failed)
        self._worker.finished.connect(self._worker.deleteLater)
        self._worker.pending_install = self._results[row]
        self._worker.start()

    def _on_install_done(self, filename: str) -> None:
        old = self._pending_old_jar
        self._pending_old_jar = None
        if old is not None and old.exists() and old.name != filename:
            # Tras una actualización no debe quedar la versión anterior
            # (mods duplicados hacen fallar a Forge/NeoForge).
            try:
                old.unlink()
            except OSError:
                pass
        self._refresh_installed()
        QMessageBox.information(self, "Mod instalado", f"Se instaló: {filename}")

    def _on_deps_done(self, installed: str, not_found: str) -> None:
        self._refresh_installed()
        lines: list[str] = []
        if installed:
            lines.append(f"Instaladas:\n{installed}")
        if not_found:
            lines.append(
                "No están en Modrinth, instálalas a mano desde la web del mod:\n"
                f"{not_found}"
            )
        if not lines:
            lines.append("No había dependencias pendientes.")
        QMessageBox.information(self, "Dependencias", "\n\n".join(lines))

    def _on_install_failed(self, error: str) -> None:
        self._pending_old_jar = None
        QMessageBox.critical(self, "Error al instalar", error)

    def _on_update(self) -> None:
        path = self._selected_installed_path()
        if not path or not path.exists():
            QMessageBox.information(self, "Actualización", "Selecciona un mod instalado.")
            return
        if path.name.lower().endswith(".jar.disabled"):
            QMessageBox.information(self, "Actualización", "Activa el mod antes de actualizarlo.")
            return
        version = _update_version_for(self.instance, path)
        if version is None:
            QMessageBox.information(self, "Actualización", "No se encontró una actualización compatible en Modrinth.")
            return
        worker = self._take_worker()
        if worker is not None:
            return
        self._pending_old_jar = path
        self._worker = ModsWorker(self.instance, self)
        self._worker.results.connect(self._on_results)
        self._worker.failed.connect(self._on_results_failed)
        self._worker.install_done.connect(self._on_install_done)
        self._worker.install_failed.connect(self._on_install_failed)
        self._worker.finished.connect(self._worker.deleteLater)
        self._worker.pending_install = version
        self._worker.start()

    def _on_remove(self) -> None:
        path = self._selected_installed_path()
        if not path or not path.exists():
            return
        reply = QMessageBox.question(
            self,
            "Eliminar mod",
            f"¿Eliminar {path.name} de la instancia?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            path.unlink()
        except OSError as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        self._refresh_installed()

    def _on_toggle(self) -> None:
        path = self._selected_installed_path()
        if not path or not path.exists():
            return
        name = path.name
        if name.lower().endswith(".jar.disabled"):
            new_path = path.with_name(name[: -len(".disabled")])
            action = "activado"
        elif name.lower().endswith(".jar"):
            new_path = path.with_name(name + ".disabled")
            action = "desactivado"
        else:
            return
        try:
            path.rename(new_path)
        except OSError as exc:
            QMessageBox.critical(self, "Mods", str(exc))
            return
        self._refresh_installed()
        self.results_hint.setText(f"Mod {action}: {new_path.name}")

    def _on_update_all(self) -> None:
        mods_dir = self.instance.mods_dir
        if not mods_dir.exists():
            return
        jars = sorted(mods_dir.glob("*.jar"))
        if not jars:
            QMessageBox.information(self, "Mods", "No hay mods activos para actualizar.")
            return
        self.results_hint.setText("Buscando actualizaciones...")
        QApplication.processEvents()
        updated = 0
        skipped = 0
        failed = 0
        for jar in jars:
            try:
                version = _update_version_for(self.instance, jar)
            except Exception:  # noqa: BLE001
                failed += 1
                continue
            if version is None:
                skipped += 1
                continue
            try:
                new_path = install_version(version, mods_dir)
                if (
                    self.instance.loader in {"forge", "neoforge"}
                    and jar_conflicts_with_minecraft(new_path)
                ):
                    # La nueva versión rompería el arranque: se conserva la actual.
                    try:
                        new_path.unlink()
                    except OSError:
                        pass
                    failed += 1
                    continue
                if jar.exists():
                    jar.unlink()
                updated += 1
            except Exception:  # noqa: BLE001
                failed += 1
        self._refresh_installed()
        self.results_hint.setText(
            f"Actualización terminada: {updated} actualizado(s), {skipped} sin cambios, {failed} con error."
        )

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        urls = event.mimeData().urls()
        copied = 0
        for url in urls:
            local = url.toLocalFile()
            if not local:
                continue
            path = Path(local)
            if path.is_file() and path.suffix.lower() == ".jar":
                dest = self.instance.mods_dir / path.name
                try:
                    shutil.copy2(path, dest)
                    copied += 1
                except OSError:
                    continue
        if copied:
            self._refresh_installed()
            self.results_hint.setText(f"Se agregaron {copied} mod(s) por arrastrar y soltar.")
        event.acceptProposedAction()


# --------------------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1000, 650)
        self.app_paths = AppPaths(default_root()).ensure()
        self.settings = UserSettings(self.app_paths.root)
        self.app_icon = make_app_icon()
        self.setWindowIcon(self.app_icon)

        self.versions: list[tuple[str, str, str]] = []
        self.instances: dict[str, Instance] = {}
        self.current_instance_id: str | None = None
        self.manifest_ready = False
        self.install_worker: InstallWorker | None = None
        self.transfer_worker: InstanceTransferWorker | None = None
        self.launch_worker: LaunchWorker | None = None
        self._java_detect_worker: JavaDetectWorker | None = None
        self._java_checked: set[str] = set()
        self._launch_instance_id: str | None = None
        self._user_stopped = False
        self.optifine_worker: OptiFineWorker | None = None
        self.csl_worker: CslInstallWorker | None = None
        self._last_java_exe: str | None = None
        self._lan_hint_worker: LanStatusWorker | None = None
        self._lan_hint_shown = False
        self._deps_worker: ModsWorker | None = None
        self.manifest_worker: ManifestWorker | None = None
        self.update_worker: UpdateCheckWorker | None = None
        self.update_install_worker: UpdateInstallWorker | None = None
        self._pending_update: updates.UpdateInfo | None = None
        self._manual_update_check = False
        self.game_process: QProcess | None = None
        self._game_log_fh = None
        self._game_log_path: Path | None = None
        self._hidden_for_game = False
        self._shortcuts: list[QShortcut] = []
        self._meta_full = ""
        self._title_full = ""

        self._build_ui()
        self._restore_window()
        self.load_instances()
        self._load_manifest()
        self._install_shortcuts()
        if bool(self.settings.get("check_updates", True)):
            QTimer.singleShot(1200, self._check_updates)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        root = QHBoxLayout(central)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(16)

        root.addWidget(self._build_sidebar())

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(12)

        self.update_banner = QFrame()
        self.update_banner.setObjectName("info")
        update_layout = QHBoxLayout(self.update_banner)
        update_layout.setContentsMargins(14, 10, 12, 10)
        update_layout.setSpacing(10)
        self.update_banner_text = QLabel("")
        self.update_banner_text.setWordWrap(True)
        self.update_banner_install = QPushButton("Descargar e instalar")
        self.update_banner_install.setObjectName("primary")
        self.update_banner_install.clicked.connect(self.install_pending_update)
        self.update_banner_btn = QPushButton("Ver novedades")
        self.update_banner_btn.clicked.connect(self._show_pending_update)
        self.update_banner_skip = QPushButton("Omitir")
        self.update_banner_skip.setObjectName("ghost")
        self.update_banner_skip.clicked.connect(self._skip_pending_update)
        update_layout.addWidget(self.update_banner_text, 1)
        update_layout.addWidget(self.update_banner_install)
        update_layout.addWidget(self.update_banner_btn)
        update_layout.addWidget(self.update_banner_skip)
        self.update_banner.setVisible(False)

        self.banner = QFrame()
        self.banner.setObjectName("warning")
        banner_layout = QHBoxLayout(self.banner)
        banner_layout.setContentsMargins(14, 10, 12, 10)
        banner_layout.setSpacing(10)
        self.banner_text = QLabel("")
        retry = QPushButton("Reintentar")
        retry.setObjectName("ghost")
        retry.clicked.connect(self._load_manifest)
        banner_layout.addWidget(self.banner_text, 1)
        banner_layout.addWidget(retry)
        self.banner.setVisible(False)

        self.stack = QStackedWidget()
        self.empty_page = self._build_empty_page()
        self.instance_page = self._build_instance_page()
        self.stack.addWidget(self.empty_page)
        self.stack.addWidget(self.instance_page)

        footer = QWidget()
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(2, 0, 2, 0)
        footer_layout.setSpacing(6)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setTextVisible(False)
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.status = QLabel("Listo")
        self.status.setObjectName("status")
        self.status.setToolTip(str(self.app_paths.root))
        version_label = QLabel(f"{APP_NAME} v{__version__}")
        version_label.setObjectName("meta")
        status_row.addWidget(self.status, 1)
        status_row.addWidget(version_label)
        footer_layout.addWidget(self.progress)
        footer_layout.addLayout(status_row)

        right_layout.addWidget(self.update_banner)
        right_layout.addWidget(self.banner)
        right_layout.addWidget(self.stack, 1)
        right_layout.addWidget(footer)
        root.addWidget(right, 1)
        self.setCentralWidget(central)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(306)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(10)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(self.app_icon.pixmap(34, 34))
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        chip = QLabel(f"v{__version__}")
        chip.setObjectName("versionChip")
        brand_row.addWidget(logo)
        brand_row.addWidget(brand)
        brand_row.addStretch(1)
        brand_row.addWidget(chip)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar instancia…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter_instances)

        self.instance_list = QListWidget()
        self.instance_list.setObjectName("instanceList")
        self.instance_list.setFrameShape(QFrame.Shape.NoFrame)
        self.instance_list.setSpacing(6)
        self.instance_list.setVerticalScrollMode(
            QListWidget.ScrollMode.ScrollPerPixel
        )
        self.instance_list.currentItemChanged.connect(self._on_select)

        self.list_hint = QLabel("")
        self.list_hint.setObjectName("hint")
        self.list_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.list_hint.setWordWrap(True)
        self.list_hint.setVisible(False)

        self.new_btn = QPushButton("+  Nueva instancia")
        self.new_btn.setObjectName("primary")
        self.new_btn.clicked.connect(self.create_instance)

        self.import_btn = QPushButton("Importar modpack (.mrpack)")
        self.import_btn.setObjectName("ghost")
        self.import_btn.clicked.connect(self.import_modpack)

        self.import_instance_btn = QPushButton("Importar instancia (.zip)")
        self.import_instance_btn.setObjectName("ghost")
        self.import_instance_btn.clicked.connect(self.import_instance)

        self.settings_btn = QPushButton("Ajustes")
        self.settings_btn.setObjectName("ghost")
        self.settings_btn.clicked.connect(self.open_settings)
        self.data_btn = QPushButton("Datos")
        self.data_btn.setObjectName("ghost")
        self.data_btn.clicked.connect(lambda: open_path(self.app_paths.root))
        self.update_btn = QPushButton("Actualizar")
        self.update_btn.setObjectName("ghost")
        self.update_btn.setToolTip("Buscar actualizaciones del launcher")
        self.update_btn.clicked.connect(lambda: self._check_updates(manual=True))
        self.report_btn = QPushButton("Reportar")
        self.report_btn.setObjectName("ghost")
        self.report_btn.setToolTip("Reportar un error o sugerencia")
        self.report_btn.clicked.connect(self.open_report_dialog)
        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(4)
        buttons_row.addWidget(self.settings_btn)
        buttons_row.addWidget(self.data_btn)
        buttons_row.addWidget(self.update_btn)
        buttons_row.addWidget(self.report_btn)
        buttons_row.addStretch(1)

        layout.addLayout(brand_row)
        layout.addSpacing(2)
        layout.addWidget(self.search)
        layout.addWidget(self.instance_list, 1)
        layout.addWidget(self.list_hint)
        layout.addWidget(self.new_btn)
        import_row = QHBoxLayout()
        import_row.setSpacing(4)
        import_row.addWidget(self.import_btn, 1)
        import_row.addWidget(self.import_instance_btn, 1)
        layout.addLayout(import_row)
        layout.addLayout(buttons_row)
        return sidebar

    def _build_empty_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(12)

        layout.addStretch(1)
        icon = QLabel()
        icon.setPixmap(self.app_icon.pixmap(104, 104))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel("Tu próxima aventura empieza aquí")
        title.setObjectName("emptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text = QLabel(
            "Crea una instancia con Vanilla, Fabric, Forge o NeoForge.\n"
            "Cada una guarda sus mods, mundos y ajustes por separado."
        )
        text.setObjectName("muted")
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.empty_create_btn = QPushButton("+  Crear mi primera instancia")
        self.empty_create_btn.setObjectName("primary")
        self.empty_create_btn.setMinimumWidth(250)
        self.empty_create_btn.clicked.connect(self.create_instance)
        button_row = QHBoxLayout()
        button_row.addStretch(1)
        button_row.addWidget(self.empty_create_btn)
        button_row.addStretch(1)

        layout.addWidget(icon)
        layout.addWidget(title)
        layout.addWidget(text)
        layout.addSpacing(10)
        layout.addLayout(button_row)
        layout.addStretch(1)
        return page

    def _build_instance_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        hero = QFrame()
        hero.setObjectName("hero")
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(22, 18, 22, 18)
        hero_layout.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.skin_preview_main = QLabel()
        self.skin_preview_main.setFixedSize(56, 56)
        self.skin_preview_main.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.skin_preview_main.setStyleSheet("background:#11141c; border:1px solid #2a3142; border-radius:8px;")
        self.title = QLabel("")
        self.title.setObjectName("title")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.mc_badge = QLabel()
        self.loader_badge = QLabel()
        top.addWidget(self.skin_preview_main)
        top.addWidget(self.title, 1)
        badges = QHBoxLayout()
        badges.setSpacing(8)
        badges.addWidget(self.mc_badge)
        badges.addWidget(self.loader_badge)
        badges.addStretch(1)

        self.meta = QLabel("")
        self.meta.setObjectName("meta")
        self.meta.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.meta.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.play_btn = QPushButton("  Jugar")
        self.play_btn.setObjectName("play")
        self.play_btn.setIcon(
            standard_icon(self, QStyle.StandardPixmap.SP_MediaPlay)
        )
        self.play_btn.setIconSize(QSize(16, 16))
        self.play_btn.setMinimumHeight(40)
        self.play_btn.clicked.connect(self.play)

        self.stop_btn = QPushButton("  Detener")
        self.stop_btn.setIcon(
            standard_icon(self, QStyle.StandardPixmap.SP_MediaStop)
        )
        self.stop_btn.setIconSize(QSize(14, 14))
        self.stop_btn.clicked.connect(self.stop_game)
        self.stop_btn.setVisible(False)

        self.folder_btn = QPushButton("  Carpeta")
        self.folder_btn.setIcon(
            standard_icon(self, QStyle.StandardPixmap.SP_DirOpenIcon)
        )
        self.folder_btn.setIconSize(QSize(15, 15))
        self.folder_btn.setToolTip("Abrir la carpeta de datos de la instancia")
        self.folder_btn.clicked.connect(self.open_folder)

        self.edit_btn = QPushButton("Editar")
        self.edit_btn.clicked.connect(self.edit_instance)

        self.mods_btn = QPushButton("Mods")
        self.mods_btn.setObjectName("ghost")
        self.mods_btn.setToolTip("Buscar e instalar mods con Modrinth")
        self.mods_btn.clicked.connect(self.open_mods_dialog)

        self.optifine_btn = QPushButton("OptiFine")
        self.optifine_btn.setObjectName("ghost")
        self.optifine_btn.setToolTip("Instalar OptiFine para esta instancia")
        self.optifine_btn.clicked.connect(self.install_optifine)

        self.lan_btn = QPushButton("LAN")
        self.lan_btn.setObjectName("ghost")
        self.lan_btn.setToolTip(
            "Multijugador LAN: firewall, red de Windows, IP y puerto"
        )
        self.lan_btn.clicked.connect(self.open_lan_dialog)

        self.more_btn = QToolButton()
        self.more_btn.setObjectName("overflow")
        self.more_btn.setText("⋯")
        self.more_btn.setToolTip("Más opciones")
        self.more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more_btn.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup
        )
        self.more_btn.setFixedSize(40, 38)

        actions.addWidget(self.play_btn)
        actions.addWidget(self.stop_btn)
        actions.addStretch(1)
        actions.addWidget(self.folder_btn)
        actions.addWidget(self.edit_btn)
        actions.addWidget(self.mods_btn)
        actions.addWidget(self.optifine_btn)
        actions.addWidget(self.lan_btn)
        actions.addWidget(self.more_btn)

        hero_layout.addLayout(top)
        hero_layout.addLayout(badges)
        hero_layout.addWidget(self.meta)
        hero_layout.addSpacing(4)
        hero_layout.addLayout(actions)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.stat_account = StatCard("CUENTA")
        self.stat_memory = StatCard("MEMORIA")
        self.stat_java = StatCard("JAVA")
        self.stat_last = StatCard("ÚLTIMA SESIÓN")
        for card in (
            self.stat_account,
            self.stat_memory,
            self.stat_java,
            self.stat_last,
        ):
            stats.addWidget(card, 1)

        log_header = QHBoxLayout()
        log_header.setSpacing(8)
        log_title = QLabel("Registro")
        log_title.setObjectName("section")
        log_hint = QLabel("Descargas, consola y errores")
        log_hint.setObjectName("meta")
        self.copy_log_btn = QPushButton("Copiar")
        self.copy_log_btn.setObjectName("ghost")
        self.copy_log_btn.clicked.connect(self.copy_log)
        self.save_log_btn = QPushButton("Guardar")
        self.save_log_btn.setObjectName("ghost")
        self.save_log_btn.clicked.connect(self.save_log)
        self.clear_log_btn = QPushButton("Limpiar")
        self.clear_log_btn.setObjectName("ghost")
        self.clear_log_btn.clicked.connect(self.clear_log)
        log_header.addWidget(log_title)
        log_header.addWidget(log_hint)
        log_header.addStretch(1)
        log_header.addWidget(self.copy_log_btn)
        log_header.addWidget(self.save_log_btn)
        log_header.addWidget(self.clear_log_btn)

        self.log = QPlainTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(8000)
        self.log.setPlaceholderText(
            "Aquí verás las descargas, los logs de Minecraft y los errores."
        )

        layout.addWidget(hero)
        layout.addLayout(stats)
        layout.addSpacing(2)
        layout.addLayout(log_header)
        layout.addWidget(self.log, 1)
        return page

    def _install_shortcuts(self) -> None:
        bindings = [
            ("Ctrl+N", self.create_instance),
            ("Ctrl+Return", self.play),
            ("Ctrl+Enter", self.play),
            ("F5", self._load_manifest),
            ("F2", self.edit_instance),
            ("Ctrl+F", self._focus_search),
            ("Ctrl+D", self.duplicate_instance),
        ]
        for sequence, handler in bindings:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(handler)
            self._shortcuts.append(shortcut)

    def _focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def _restore_window(self) -> None:
        geometry = self.settings.get("geometry")
        if (
            isinstance(geometry, list)
            and len(geometry) == 4
            and all(isinstance(value, int) for value in geometry)
        ):
            self.setGeometry(*geometry)
        else:
            self.resize(1140, 740)
        if self.settings.get("maximized"):
            self.setWindowState(Qt.WindowState.WindowMaximized)

    # -------------------------------------------------------------- helpers
    def append_log(self, text: str) -> None:
        text = (text or "").rstrip("\n")
        if not text:
            return
        self.log.appendPlainText(text)
        scrollbar = self.log.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def copy_log(self) -> None:
        QApplication.clipboard().setText(self.log.toPlainText())
        self.status.setText("Registro copiado al portapapeles.")

    def save_log(self) -> None:
        text = self.log.toPlainText()
        if not text.strip():
            self.status.setText("El registro está vacío.")
            return
        default = self.app_paths.root / (
            "timeblock-log-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".txt"
        )
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar registro",
            str(default),
            "Texto (*.txt);;Todos los archivos (*)",
        )
        if not filename:
            return
        try:
            Path(filename).write_text(text, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        self.status.setText("Registro guardado.")

    def clear_log(self) -> None:
        self.log.clear()
        self.status.setText("Registro limpiado.")

    def _current_instance(self) -> Instance | None:
        if not self.current_instance_id:
            return None
        return self.instances.get(self.current_instance_id)

    def _busy(self) -> bool:
        return (
            self.install_worker is not None
            or self.launch_worker is not None
            or self.optifine_worker is not None
            or self._deps_worker is not None
            or self.transfer_worker is not None
            or self.update_install_worker is not None
        )

    def _game_running(self) -> bool:
        return (
            self.game_process is not None
            and self.game_process.state() != QProcess.ProcessState.NotRunning
        )

    def _refresh_buttons(self) -> None:
        busy = self._busy()
        running = self._game_running()
        has_instance = self._current_instance() is not None
        if self.install_worker is not None:
            self.new_btn.setEnabled(False)
            if hasattr(self, "import_btn"):
                self.import_btn.setEnabled(False)
            if hasattr(self, "import_instance_btn"):
                self.import_instance_btn.setEnabled(False)
            self.empty_create_btn.setEnabled(False)
        else:
            self.new_btn.setEnabled(self.manifest_ready)
        if hasattr(self, "import_btn"):
            self.import_btn.setEnabled(not busy)
            self.empty_create_btn.setEnabled(self.manifest_ready)
        if hasattr(self, "import_instance_btn"):
            self.import_instance_btn.setEnabled(not busy)
        self.play_btn.setEnabled(has_instance and not busy and not running)
        self.play_btn.setVisible(not running)
        self.edit_btn.setEnabled(has_instance and not busy and not running)
        self.folder_btn.setEnabled(has_instance and not busy)
        self.mods_btn.setEnabled(has_instance and not busy and not running)
        self.optifine_btn.setEnabled(has_instance and not busy)
        self.lan_btn.setEnabled(has_instance and not busy)
        self.stop_btn.setEnabled(running)
        self.stop_btn.setVisible(running)
        self.settings_btn.setEnabled(not busy)
        self.report_btn.setEnabled(not busy)
        self.instance_list.setEnabled(not busy)
        self.search.setEnabled(not busy)
        self.more_btn.setEnabled(has_instance and not busy)
        self.copy_log_btn.setEnabled(True)
        self.save_log_btn.setEnabled(True)
        self.clear_log_btn.setEnabled(True)

    # --------------------------------------------------------------- cache
    def load_instances(self, select_id: str | None = None) -> None:
        target = select_id or self.current_instance_id
        self.instances = {
            instance.id: instance
            for instance in Instance.list_all(self.app_paths.instances)
        }

        self.instance_list.blockSignals(True)
        self.instance_list.clear()
        for instance in sorted(self.instances.values(), key=lambda i: i.name.lower()):
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, instance.id)
            item.setSizeHint(QSize(0, 62))
            card = InstanceCard(instance)
            card.clicked.connect(self._select_instance)
            card.activated.connect(self._play_instance)
            card.menu_requested.connect(self._show_context_menu)
            self.instance_list.addItem(item)
            self.instance_list.setItemWidget(item, card)
        self.instance_list.blockSignals(False)

        self._filter_instances(self.search.text())

        if target and target in self.instances:
            self._select_instance(target)
        elif self.instances:
            first = sorted(
                self.instances.values(), key=lambda i: i.name.lower()
            )[0]
            self._select_instance(first.id)
        else:
            self.current_instance_id = None
            self._show_empty()

    def _select_instance(self, instance_id: str) -> None:
        for row in range(self.instance_list.count()):
            item = self.instance_list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == instance_id:
                self.instance_list.setCurrentRow(row)
                return

    def _play_instance(self, instance_id: str) -> None:
        self._select_instance(instance_id)
        self.play()

    def _on_select(self, current: QListWidgetItem | None, _previous) -> None:
        for row in range(self.instance_list.count()):
            item = self.instance_list.item(row)
            card = self.instance_list.itemWidget(item)
            if isinstance(card, InstanceCard):
                card.set_selected(item is current)
        if current is None:
            self.current_instance_id = None
            self._show_empty()
            return
        instance_id = current.data(Qt.ItemDataRole.UserRole)
        instance = self.instances.get(instance_id)
        if not instance:
            return
        self.current_instance_id = instance.id
        self._show_instance(instance)

    def _filter_instances(self, text: str) -> None:
        query = (text or "").strip().lower()
        visible = 0
        for row in range(self.instance_list.count()):
            item = self.instance_list.item(row)
            card = self.instance_list.itemWidget(item)
            haystack = card.search_text if isinstance(card, InstanceCard) else ""
            hidden = bool(query) and query not in haystack
            item.setHidden(hidden)
            if not hidden:
                visible += 1

        if not self.instances:
            self.list_hint.setText("Aún no hay instancias.")
            self.list_hint.setVisible(True)
        elif visible == 0:
            self.list_hint.setText("Sin resultados para esa búsqueda.")
            self.list_hint.setVisible(True)
        else:
            self.list_hint.setVisible(False)

    def _show_instance(self, instance: Instance) -> None:
        self._title_full = instance.name
        self._refresh_title()
        self.title.setToolTip(instance.name)
        apply_badge(self.mc_badge, f"Minecraft {instance.mc_version}", None)
        apply_badge(self.loader_badge, loader_label(instance), instance.loader)
        skin = Path(instance.skin).name if instance.skin else "sin skin"
        self._meta_full = f"Carpeta  ·  {instance.base_dir}  ·  Skin: {skin}"
        self._refresh_meta()
        self.meta.setToolTip(str(instance.base_dir))
        try:
            from mc.skin import render_skin_preview

            source = instance.skin
            if not source:
                # Usa la skin local aplicada si existe.
                candidate = instance.game_dir / "CustomSkinLoader" / "LocalSkin" / "skins" / f"{instance.username}.png"
                if candidate.is_file():
                    source = str(candidate)
            self.skin_preview_main.setPixmap(render_skin_preview(source, size=56))
        except Exception:
            self.skin_preview_main.setText("")
        self._update_stats(instance)
        self.more_btn.setMenu(self._instance_menu(instance))
        self.setWindowTitle(f"{instance.name} · {APP_NAME}")
        self.stack.setCurrentWidget(self.instance_page)
        self._refresh_buttons()

    def _update_stats(self, instance: Instance) -> None:
        ms = self.settings.get("ms_account") if self.settings.get("account_type") == "microsoft" else None
        if isinstance(ms, dict) and ms.get("username"):
            self.stat_account.set_value(ms.get("username"), "Cuenta Microsoft")
        else:
            self.stat_account.set_value(instance.username, "Cuenta offline")
        self.stat_memory.set_value(instance.memory, "Memoria asignada a la JVM")
        java_text, java_tip = self._java_summary(instance)
        self.stat_java.set_value(java_text, java_tip)
        self.stat_last.set_value(
            relative_time(instance.last_played),
            instance.last_played or "Todavía no has jugado esta instancia",
        )
        java_path = self._java_path(instance)
        if java_path:
            from mc.launch import cached_java_major

            if cached_java_major(java_path) is None:
                self._detect_java(java_path, instance)

    def _java_path(self, instance: Instance) -> str | None:
        if instance.java:
            return instance.java
        executable = "java.exe" if os.name == "nt" else "java"
        java_home = os.environ.get("JAVA_HOME")
        if java_home:
            candidate = Path(java_home) / "bin" / executable
            if candidate.exists():
                return str(candidate)
        return shutil.which("java")

    def _detect_java(self, path: str, instance: Instance) -> None:
        if path in self._java_checked:
            return
        worker = self._java_detect_worker
        if worker is not None and worker.isRunning() and worker.path == path:
            return
        self._java_checked.add(path)
        worker = JavaDetectWorker(path, self)
        self._java_detect_worker = worker

        def done(detected: str, _major) -> None:
            self._java_detect_worker = None
            if self.current_instance_id == instance.id:
                self._update_stats(instance)

        worker.done.connect(done)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _java_summary(self, instance: Instance) -> tuple[str, str]:
        from mc.launch import cached_java_major, recommended_java_major

        rec = recommended_java_major(instance.mc_version)
        rec_text = f" (recomendado: Java {rec})" if rec else ""

        def with_major(path: str, label: str) -> tuple[str, str]:
            major = cached_java_major(path)
            if major:
                return f"{label} (Java {major}){rec_text}", path
            return f"{label}{rec_text}", path

        path = self._java_path(instance)
        if instance.java:
            return with_major(instance.java, "Personalizada")
        if path:
            executable = "java.exe" if os.name == "nt" else "java"
            java_home = os.environ.get("JAVA_HOME")
            if java_home:
                candidate = Path(java_home) / "bin" / executable
                if candidate.exists() and Path(path) == candidate:
                    return with_major(path, "JAVA_HOME")
            return with_major(path, "PATH")
        hint = "Instala un JDK o define JAVA_HOME"
        if rec:
            hint = f"Instala un JDK {rec}+ o define JAVA_HOME"
        return f"No encontrado{rec_text}", hint

    def _show_empty(self) -> None:
        self._title_full = ""
        self.title.setText("")
        self._meta_full = ""
        self.meta.setText("")
        self.more_btn.setMenu(None)
        self.stack.setCurrentWidget(self.empty_page)
        self.setWindowTitle(APP_NAME)
        self._refresh_buttons()

    def _refresh_title(self) -> None:
        if not hasattr(self, "title"):
            return
        available = self.title.width()
        if available < 120:
            available = max(200, self.width() - 380)
        elided = self.title.fontMetrics().elidedText(
            self._title_full,
            Qt.TextElideMode.ElideRight,
            available,
        )
        self.title.setText(elided)

    def _refresh_meta(self) -> None:
        if not hasattr(self, "meta"):
            return
        available = self.meta.width()
        if available < 120:
            available = max(160, self.width() - 420)
        elided = self.meta.fontMetrics().elidedText(
            self._meta_full,
            Qt.TextElideMode.ElideMiddle,
            available,
        )
        self.meta.setText(elided)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh_title()
        self._refresh_meta()
    # ------------------------------------------------------------ manifest
    def _load_manifest(self) -> None:
        if self.manifest_worker and self.manifest_worker.isRunning():
            return
        self.manifest_ready = False
        self.banner.setVisible(False)
        self.status.setText("Cargando versiones de Minecraft…")
        self._refresh_buttons()

        worker = ManifestWorker(self.app_paths.root, self)
        worker.loaded.connect(self._manifest_loaded)
        worker.failed.connect(self._manifest_failed)
        worker.finished.connect(worker.deleteLater)
        self.manifest_worker = worker
        worker.start()

    def _manifest_loaded(
        self, versions, release: str, snapshot: str, from_cache: bool
    ) -> None:
        self.manifest_worker = None
        self.versions = list(versions)
        self.manifest_ready = True
        suffix = " (caché local)" if from_cache else ""
        self.status.setText(
            f"{len(self.versions)} versiones disponibles{suffix} · "
            f"última release {release}"
        )
        self.banner.setVisible(False)
        self.append_log(
            f"Manifiesto cargado{suffix}: {len(self.versions)} versiones "
            f"(última release {release}, snapshot {snapshot})."
        )
        self._refresh_buttons()

    def _manifest_failed(self, error: str) -> None:
        self.manifest_worker = None
        self.manifest_ready = False
        self.banner_text.setText(
            "No se pudo cargar el manifiesto de Mojang. Revisa tu conexión."
        )
        self.banner.setVisible(True)
        self.status.setText("Sin conexión con Mojang")
        self.append_log(f"Error cargando versiones: {error}")
        self._refresh_buttons()

    # ------------------------------------------------------------- updates
    def _check_updates(self, manual: bool = False) -> None:
        if self.update_worker and self.update_worker.isRunning():
            return
        if not (updates.UPDATE_MANIFEST_URL or updates.GITHUB_REPO):
            if manual:
                QMessageBox.information(
                    self,
                    "Actualizaciones",
                    "La búsqueda de actualizaciones todavía no está configurada.\n\n"
                    "Define UPDATE_MANIFEST_URL o GITHUB_REPO en mc/branding.py.",
                )
            return
        self._manual_update_check = manual
        if manual:
            self.status.setText("Buscando actualizaciones…")
        worker = UpdateCheckWorker(__version__, self)
        worker.found.connect(self._update_found)
        worker.up_to_date.connect(self._update_up_to_date)
        worker.failed.connect(self._update_failed)
        worker.finished.connect(worker.deleteLater)
        self.update_worker = worker
        worker.start()

    def _update_found(self, info) -> None:
        self.update_worker = None
        self._pending_update = info
        manual = self._manual_update_check
        self._manual_update_check = False
        skipped = self.settings.get("update_skipped_version") == info.version
        if skipped and not manual:
            return
        self.update_banner_text.setText(
            f"Nueva versión {info.version} disponible · tienes {__version__}."
        )
        self.update_banner.setVisible(True)
        self.status.setText("Hay una actualización disponible.")
        self.append_log(f"Actualización disponible: {info.version}")
        if manual:
            self._show_pending_update()

    def _update_up_to_date(self) -> None:
        self.update_worker = None
        manual = self._manual_update_check
        self._manual_update_check = False
        if manual:
            self.status.setText("Listo")
            QMessageBox.information(
                self,
                "Actualizaciones",
                f"Ya tienes la última versión ({__version__}).",
            )

    def _update_failed(self, error: str) -> None:
        self.update_worker = None
        manual = self._manual_update_check
        self._manual_update_check = False
        self.append_log(f"No se pudo comprobar si hay actualizaciones: {error}")
        if manual:
            self.status.setText("Listo")
            QMessageBox.warning(
                self,
                "Actualizaciones",
                "No se pudo comprobar si hay una versión nueva.\n\n" + error,
            )

    def _show_pending_update(self) -> None:
        info = self._pending_update
        if info is None:
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle("Actualización disponible")
        box.setText(
            f"Hay una versión nueva: {info.version} (tienes {__version__})."
        )
        box.setInformativeText(
            (info.notes or "").strip() or "No hay notas de la versión."
        )
        install_btn = box.addButton(
            "Descargar e instalar", QMessageBox.ButtonRole.AcceptRole
        )
        open_btn = box.addButton("Abrir descarga", QMessageBox.ButtonRole.ActionRole)
        skip_btn = box.addButton(
            "Omitir esta versión", QMessageBox.ButtonRole.DestructiveRole
        )
        box.addButton("Ahora no", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is install_btn:
            self.install_pending_update()
        elif clicked is open_btn and info.url:
            QDesktopServices.openUrl(QUrl(info.url))
            self.update_banner.setVisible(False)
        elif clicked is skip_btn:
            self._skip_pending_update()

    def _skip_pending_update(self) -> None:
        info = self._pending_update
        if info is not None:
            self.settings.set("update_skipped_version", info.version)
            self.settings.save()
            self.append_log(f"Actualización {info.version} omitida.")
        self.update_banner.setVisible(False)

    def install_pending_update(self) -> None:
        info = self._pending_update
        if info is None:
            return
        if self.update_install_worker and self.update_install_worker.isRunning():
            return
        if not updater.is_frozen_app():
            QMessageBox.information(
                self,
                "Actualización",
                "La instalación automática solo funciona en la versión instalada (.exe).\n\n"
                "En modo desarrollo, actualiza con git pull o descarga el ZIP desde la release.",
            )
            if info.url:
                QDesktopServices.openUrl(QUrl(info.url))
            return
        if not info.sha256:
            QMessageBox.warning(
                self,
                "Actualización",
                "Esta actualización no incluye SHA-256. Por seguridad se abrirá la descarga manual.",
            )
            if info.url:
                QDesktopServices.openUrl(QUrl(info.url))
            return

        confirm = QMessageBox.question(
            self,
            "Instalar actualización",
            f"Se descargará e instalará TimeBlock Launcher {info.version}.\n\n"
            "El launcher se cerrará para aplicar la actualización y luego se abrirá de nuevo.",
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        self.update_banner.setVisible(False)
        self.status.setText(f"Descargando actualización {info.version}...")
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.progress.setValue(0)
        self.update_btn.setEnabled(False)
        self.append_log(f"Descargando actualización {info.version}...")

        worker = UpdateInstallWorker(info, self)
        worker.message.connect(self.append_log)
        worker.progress.connect(self._update_install_progress)
        worker.ready_to_apply.connect(self._update_ready_to_apply)
        worker.failed.connect(self._update_install_failed)
        worker.finished.connect(worker.deleteLater)
        self.update_install_worker = worker
        worker.start()

    def _update_install_progress(self, done: int, total: int) -> None:
        if total > 0:
            self.progress.setRange(0, total)
            self.progress.setValue(done)
            self.status.setText(f"Descargando actualización... {done * 100 // total}%")
        else:
            self.progress.setRange(0, 0)

    def _update_ready_to_apply(self, staged_dir: object) -> None:
        self.update_install_worker = None
        try:
            updater.launch_updater(Path(str(staged_dir)), log=self.append_log)
        except Exception as exc:  # noqa: BLE001
            self._update_install_failed(str(exc))
            return

        self.append_log("Actualización lista. Reiniciando...")
        self.status.setText("Reiniciando para aplicar la actualización...")
        self.progress.setVisible(False)
        # Cierra la app para que el script pueda reemplazar archivos.
        QApplication.quit()

    def _update_install_failed(self, error: str) -> None:
        self.update_install_worker = None
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.update_btn.setEnabled(True)
        self.status.setText("No se pudo actualizar")
        self.append_log(f"Error de actualización: {error}")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Actualización")
        box.setText("No se pudo instalar la actualización automáticamente.")
        box.setInformativeText(error)
        open_btn = box.addButton("Abrir descarga", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cerrar", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn and self._pending_update and self._pending_update.url:
            QDesktopServices.openUrl(QUrl(self._pending_update.url))

    # -------------------------------------------------------------- import modpack
    def import_modpack(self) -> None:
        if self._busy():
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importar modpack de Modrinth",
            "",
            "Modrinth modpack (*.mrpack);;Todos los archivos (*)",
        )
        if not path:
            return
        defaults = {
            "username": self.settings.get("username") or "",
            "memory": self.settings.get("memory") or "4G",
            "java": self.settings.get("java") or "",
        }
        name = Path(path).stem
        self.status.setText(f"Importando modpack {name}...")
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.append_log(f"Importando modpack: {path}")
        worker = ModpackImportWorker(self.app_paths, Path(path), name, defaults, self)
        worker.message.connect(self.append_log)
        worker.progress.connect(self._on_progress)
        worker.finished_ok.connect(self._modpack_imported)
        worker.failed.connect(self._modpack_import_failed)
        worker.finished.connect(worker.deleteLater)
        self.install_worker = worker
        worker.start()
        self._refresh_buttons()

    def _modpack_imported(self, instance: Instance) -> None:
        self.install_worker = None
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.load_instances()
        for index in range(self.instance_list.count()):
            item = self.instance_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == instance.id:
                self.instance_list.setCurrentItem(item)
                break
        self.status.setText(f"Modpack importado: {instance.name}")
        self.append_log(f"Modpack '{instance.name}' importado. Puedes pulsar Jugar para instalar/arrancar.")

    def _modpack_import_failed(self, error: str) -> None:
        self.install_worker = None
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText("No se pudo importar el modpack")
        self.append_log(f"Error: {error}")
        QMessageBox.critical(self, "Modpack", error)
        self._refresh_buttons()

    # ------------------------------------------------------- export / import instance
    def export_instance(self) -> None:
        instance = self._current_instance()
        if not instance or self._busy() or self._game_running():
            return
        safe_name = slugify(instance.name) if instance.name else "instancia"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar instancia",
            str(Path.home() / f"{safe_name}.timeblock.zip"),
            f"Instancia de {APP_NAME} (*.zip);;Todos los archivos (*)",
        )
        if not path:
            return
        dest = Path(path)
        if dest.suffix.lower() != ".zip":
            dest = dest.with_suffix(".zip")
        self.status.setText(f"Exportando {instance.name}…")
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.append_log(f"Exportando instancia: {instance.name}")
        worker = InstanceTransferWorker("export", self.app_paths, dest, instance, self)
        self.transfer_worker = worker
        worker.message.connect(self.append_log)
        worker.finished_ok.connect(self._export_done)
        worker.failed.connect(self._transfer_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()
        self._refresh_buttons()

    def _export_done(self, dest) -> None:
        self.transfer_worker = None
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText("Instancia exportada")
        self.append_log(f"Instancia exportada en: {dest}")
        self._refresh_buttons()
        QMessageBox.information(self, "Exportar instancia", f"Se guardó en:\n{dest}")

    def import_instance(self) -> None:
        if self._busy():
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"Importar instancia de {APP_NAME}",
            "",
            f"Instancia de {APP_NAME} (*.zip);;Todos los archivos (*)",
        )
        if not path:
            return
        self.status.setText("Importando instancia…")
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.append_log(f"Importando instancia desde: {path}")
        worker = InstanceTransferWorker("import", self.app_paths, Path(path), None, self)
        self.transfer_worker = worker
        worker.message.connect(self.append_log)
        worker.finished_ok.connect(self._import_done)
        worker.failed.connect(self._transfer_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()
        self._refresh_buttons()

    def _import_done(self, instance: Instance) -> None:
        self.transfer_worker = None
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.load_instances(select_id=instance.id)
        self.status.setText(f"Instancia importada: {instance.name}")
        self.append_log(f"Instancia «{instance.name}» importada.")
        self._refresh_buttons()
        QMessageBox.information(
            self,
            "Importar instancia",
            f"Se importó «{instance.name}».\nPulsa Jugar para descargar lo "
            "que falte y arrancar.",
        )

    def _transfer_failed(self, error: str) -> None:
        self.transfer_worker = None
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText("No se pudo completar la operación")
        self.append_log(f"Error: {error}")
        self._refresh_buttons()
        QMessageBox.critical(self, "Instancia", error)

    # -------------------------------------------------------------- create
    def create_instance(self) -> None:
        if not self.manifest_ready or self._busy():
            return

        defaults = {
            "username": self.settings.get("username") or "",
            "memory": self.settings.get("memory") or "4G",
            "java": self.settings.get("java") or "",
            "assets": bool(self.settings.get("assets", True)),
        }
        dialog = CreateInstanceDialog(self.versions, defaults, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        values = dialog.values()
        with_assets = values.pop("with_assets")

        if values["loader"] != "vanilla" and not values["loader_version"]:
            loader_name = LOADER_NAMES[values["loader"]]
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                values["loader_version"] = latest_loader(
                    values["loader"], values["mc_version"]
                )
            except Exception as exc:  # noqa: BLE001
                QApplication.restoreOverrideCursor()
                QMessageBox.critical(self, loader_name, str(exc))
                return
            QApplication.restoreOverrideCursor()
            if not values["loader_version"]:
                QMessageBox.critical(
                    self,
                    loader_name,
                    f"{loader_name} no tiene versiones para "
                    f"{values['mc_version']}.",
                )
                return

        try:
            instance = Instance.create(self.app_paths.instances, **values)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo crear", str(exc))
            return

        self.current_instance_id = instance.id
        self.load_instances(instance.id)
        self.append_log(f"Instancia '{instance.name}' creada.")
        self.start_install(instance, with_assets=with_assets)

    def start_install(self, instance: Instance, with_assets: bool = True) -> None:
        if self._busy():
            return

        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.status.setText(f"Instalando Minecraft {instance.mc_version}…")
        self.append_log(
            f"Instalando {instance.mc_version} ({loader_label(instance)})…"
        )

        worker = InstallWorker(
            self.app_paths,
            instance.mc_version,
            instance.loader,
            instance.loader_version,
            with_assets,
            instance.java,
            self,
        )
        worker.message.connect(self.append_log)
        worker.progress.connect(self._on_progress)
        worker.finished_ok.connect(lambda: self._install_done(instance))
        worker.failed.connect(self._install_failed)
        worker.finished.connect(worker.deleteLater)
        self.install_worker = worker
        self._refresh_buttons()
        worker.start()

    def _on_progress(self, done: int, total: int) -> None:
        if total <= 0:
            self.progress.setRange(0, 0)
            return
        self.progress.setRange(0, total)
        self.progress.setValue(done)

    def _install_done(self, instance: Instance) -> None:
        self.install_worker = None
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText("Instancia lista")
        self.append_log("Instalación completada. ¡Listo para jugar!")
        self.load_instances(instance.id)
        self._refresh_buttons()
        self._auto_install_csl(instance)

    def _auto_install_csl(self, instance: Instance) -> None:
        """Al crear una instancia, deja CustomSkinLoader listo para su versión."""
        if instance.loader not in ("fabric", "forge", "neoforge"):
            return
        if self.csl_worker is not None:
            return
        worker = CslInstallWorker(instance, self)
        worker.message.connect(self.append_log)
        worker.finished.connect(
            lambda w=worker: self._csl_finished(w)
        )
        self.csl_worker = worker
        worker.start()

    def _csl_finished(self, worker: CslInstallWorker) -> None:
        if self.csl_worker is worker:
            self.csl_worker = None
        worker.deleteLater()

    # ------------------------------------------------------- multijugador
    def open_lan_dialog(self) -> None:
        instance = self._current_instance()
        if not instance:
            return
        java_exe = self._last_java_exe or instance.java or None
        game_pid = None
        if self._game_running() and self.game_process is not None:
            game_pid = int(self.game_process.processId()) or None
        dialog = LanDialog(instance, java_exe, game_pid, self)
        dialog.exec()

    def _check_lan_hint(self, java_exe: str) -> None:
        """Avisa una vez si el firewall o la red pueden romper el LAN."""
        if self._lan_hint_shown or self._lan_hint_worker is not None:
            return
        worker = LanStatusWorker(java_exe, None, self)
        worker.done.connect(self._lan_hint_ready)
        worker.finished.connect(worker.deleteLater)
        self._lan_hint_worker = worker
        worker.start()

    def _lan_hint_ready(self, data: dict) -> None:
        self._lan_hint_worker = None
        problems: list[str] = []
        firewall = data.get("firewall")
        if firewall == "blocked":
            problems.append(
                "el firewall tiene una regla que bloquea el juego"
            )
        elif firewall == "missing":
            problems.append("el firewall no tiene permiso para el juego")
        if data.get("public"):
            problems.append("la red está marcada como Pública")
        if not problems:
            return
        self._lan_hint_shown = True
        self.append_log(
            "Aviso de multijugador LAN: "
            + "; ".join(problems)
            + ". Usa el botón «LAN» para arreglarlo con un clic."
        )

    def _install_failed(self, error: str) -> None:
        self.install_worker = None
        self.progress.setVisible(False)
        self.status.setText("Error durante la instalación")
        self.append_log(f"Error de instalación: {error}")
        self._refresh_buttons()
        QMessageBox.critical(self, "Error de instalación", error)

    # ------------------------------------------------------------- launching
    def play(self) -> None:
        instance = self._current_instance()
        if not instance or self._game_running() or self._busy():
            return

        if not self._confirm_mod_dependencies(instance):
            return

        self._launch_instance_id = instance.id
        self._user_stopped = False
        self.append_log(f"Preparando {instance.name}…")
        self.status.setText("Preparando el lanzamiento…")
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)

        account = None
        if self.settings.get("account_type") == "microsoft":
            account = self.settings.get("ms_account")
        worker = LaunchWorker(self.app_paths, instance, account=account, parent=self)
        worker.message.connect(self.append_log)
        worker.progress.connect(self._on_progress)
        worker.ready.connect(
            lambda plan, inst=instance: self._launch_ready(inst, plan)
        )
        worker.failed.connect(self._launch_failed)
        worker.finished.connect(worker.deleteLater)
        self.launch_worker = worker
        self._refresh_buttons()
        worker.start()

    def _confirm_mod_dependencies(self, instance: Instance) -> bool:
        """Aviso claro si faltan dependencias de mods. True = continuar."""
        try:
            missing = find_missing_dependencies(instance.mods_dir)
        except Exception:  # noqa: BLE001
            return True
        if not missing:
            return True

        names = "\n".join(f"  • {name}" for name in missing)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Faltan dependencias de mods")
        box.setText(
            f"Faltan dependencias requeridas por los mods de «{instance.name}»:\n\n"
            f"{names}\n\n"
            "Sin ellas el juego puede no arrancar o cerrarse al cargar los mods."
        )
        box.setInformativeText(
            "Si están en Modrinth se instalan solas. Si no, hay que bajarlas a "
            "mano y ponerlas en la carpeta mods."
        )
        install_btn = box.addButton(
            "Intentar instalar", QMessageBox.ButtonRole.AcceptRole
        )
        launch_btn = box.addButton(
            "Lanzar igualmente", QMessageBox.ButtonRole.DestructiveRole
        )
        box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(install_btn)  # type: ignore[arg-type]
        box.exec()
        clicked = box.clickedButton()

        if clicked is install_btn:
            self._install_missing_deps(instance, missing)
            return False
        if clicked is launch_btn:
            self.append_log(
                "Aviso: lanzando con dependencias faltantes: "
                + ", ".join(missing)
            )
            return True
        return False

    def _install_missing_deps(self, instance: Instance, missing: list[str]) -> None:
        self.append_log(f"Instalando dependencias: {', '.join(missing)}…")
        self.status.setText("Instalando dependencias…")
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)

        worker = ModsWorker(instance, self)
        worker.deps_done.connect(self._deps_install_done)
        worker.install_failed.connect(self._deps_install_failed)
        worker.finished.connect(worker.deleteLater)
        worker.pending_deps = missing
        self._deps_worker = worker
        self._refresh_buttons()
        worker.start()

    def _deps_install_done(self, installed: str, not_found: str) -> None:
        self._deps_worker = None
        self.progress.setVisible(False)
        self.status.setText("Listo")
        self._refresh_buttons()
        lines: list[str] = []
        if installed:
            lines.append(f"Instaladas:\n{installed}")
        if not_found:
            lines.append(
                "No están en Modrinth, instálalas a mano en la carpeta mods:\n"
                f"{not_found}"
            )
        if lines:
            QMessageBox.information(self, "Dependencias", "\n\n".join(lines))

    def _deps_install_failed(self, error: str) -> None:
        self._deps_worker = None
        self.progress.setVisible(False)
        self.status.setText("Error instalando dependencias")
        self.append_log(f"Error de dependencias: {error}")
        self._refresh_buttons()
        QMessageBox.critical(self, "Error instalando dependencias", error)

    def _launch_ready(self, instance: Instance, plan) -> None:
        worker = self.launch_worker
        self.launch_worker = None
        if worker and worker.refreshed_account:
            self.settings.set("ms_account", worker.refreshed_account)
            self.settings.save()
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)

        process = QProcess(self)
        process.setProgram(plan.program)
        process.setArguments(plan.args)
        process.setWorkingDirectory(str(plan.cwd))
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_game_output)
        process.readyReadStandardError.connect(self._read_game_output)
        process.finished.connect(self._game_finished)
        process.errorOccurred.connect(self._game_error)
        process.started.connect(self._game_started)

        self.game_process = process
        self._last_java_exe = str(plan.program)
        # Guarda la salida (stdout+stderr) del juego para poder diagnosticar
        # crashes: gran parte de los errores de arranque solo van a stderr.
        self._game_log_path = Path(instance.base_dir) / "last-game.log"
        try:
            self._game_log_fh = self._game_log_path.open("w", encoding="utf-8")
        except OSError:
            self._game_log_fh = None
        self.append_log("Lanzando Minecraft...")
        self.status.setText("Minecraft en ejecución")
        instance.mark_played()
        if self.current_instance_id == instance.id:
            self._update_stats(instance)
        process.start()
        self._check_lan_hint(str(plan.program))
        self._refresh_buttons()

    def _game_started(self) -> None:
        if not bool(self.settings.get("close_on_launch", False)):
            return
        app = QApplication.instance()
        if app is not None:
            app.setQuitOnLastWindowClosed(False)
        self._hidden_for_game = True
        self.hide()

    def _launch_failed(self, error: str) -> None:
        self.launch_worker = None
        self.progress.setVisible(False)
        self.status.setText("No se pudo preparar el lanzamiento")
        self.append_log(f"Error: {error}")
        self._refresh_buttons()
        QMessageBox.critical(self, "No se pudo lanzar", error)

    def _read_game_output(self) -> None:
        if not self.game_process:
            return
        data = bytes(self.game_process.readAllStandardOutput()).decode(
            "utf-8", "replace"
        )
        if data:
            self.append_log(data.rstrip())
            if self._game_log_fh is not None:
                try:
                    self._game_log_fh.write(data)
                    self._game_log_fh.flush()
                except OSError:
                    self._game_log_fh = None

    def _close_game_log(self) -> None:
        if self._game_log_fh is not None:
            try:
                self._game_log_fh.close()
            except OSError:
                pass
            self._game_log_fh = None

    def _game_finished(self, code: int, _status) -> None:
        self._close_game_log()
        self.append_log(f"Minecraft terminó (código {code}).")
        if code != 0 and self._game_log_path is not None:
            self.append_log(f"Salida guardada en: {self._game_log_path}")
        self.status.setText("Listo")
        if self.game_process:
            self.game_process.deleteLater()
        self.game_process = None
        self._refresh_buttons()
        instance = self.instances.get(self._launch_instance_id) if self._launch_instance_id else None
        if self._hidden_for_game:
            self._hidden_for_game = False
            app = QApplication.instance()
            if app is not None:
                app.setQuitOnLastWindowClosed(True)
            self.show()
            self.activateWindow()
        if code != 0 and instance is not None and not self._user_stopped:
            QTimer.singleShot(150, lambda: self._show_crash_dialog(instance, code))
        self._user_stopped = False

    def _show_crash_dialog(self, instance: Instance, code: int) -> None:
        self._show_diagnostics(
            instance, f"Minecraft terminó con el código {code}."
        )

    def _show_diagnostics(self, instance: Instance, intro: str | None = None) -> None:
        findings, sources = diagnostics.analyze(instance)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Diagnóstico de la instancia")
        box.setText(intro or f"Diagnóstico de «{instance.name}».")
        if findings:
            box.setInformativeText(diagnostics.summarize(findings))
        else:
            box.setInformativeText(
                "No se detectaron problemas claros en los logs recientes. "
                "Puedes abrir la carpeta de logs para revisar el detalle."
            )
        details: list[str] = []
        for source in sources:
            details.append(str(source))
        if sources:
            box.setDetailedText(
                "Archivos revisados:\n" + "\n".join(details)
            )
        open_btn = box.addButton("Abrir logs", QMessageBox.ButtonRole.ActionRole)
        report_btn = box.addButton("Reportar problema", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Cerrar", QMessageBox.ButtonRole.AcceptRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is open_btn:
            open_path(instance.logs_dir)
        elif clicked is report_btn:
            self.open_report_dialog()

    def _game_error(self, _error) -> None:
        self._close_game_log()
        message = (
            self.game_process.errorString()
            if self.game_process
            else "Error desconocido de Java"
        )
        self.append_log(f"Error del proceso: {message}")
        self.status.setText("Minecraft no pudo arrancar")
        if self._hidden_for_game:
            self._hidden_for_game = False
            app = QApplication.instance()
            if app is not None:
                app.setQuitOnLastWindowClosed(True)
            self.show()
            self.activateWindow()
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle("Minecraft")
        box.setText("Minecraft no pudo arrancar.")
        box.setInformativeText(message)
        report_btn = box.addButton("Reportar problema", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Cerrar", QMessageBox.ButtonRole.AcceptRole)
        box.exec()
        if box.clickedButton() is report_btn:
            self.open_report_dialog()
        if self.game_process:
            self.game_process.deleteLater()
        self.game_process = None
        self._refresh_buttons()

    def stop_game(self) -> None:
        if self.game_process and self._game_running():
            self._user_stopped = True
            self.append_log("Deteniendo Minecraft…")
            self.game_process.kill()

    # ---------------------------------------------------------------- actions
    def _instance_menu(self, instance: Instance) -> QMenu:
        menu = QMenu(self)
        if not self._game_running():
            play = menu.addAction(
                standard_icon(self, QStyle.StandardPixmap.SP_MediaPlay),
                "Jugar",
            )
            play.triggered.connect(self.play)
        edit = menu.addAction(
            standard_icon(self, QStyle.StandardPixmap.SP_FileDialogDetailedView),
            "Editar",
        )
        edit.triggered.connect(self.edit_instance)
        folder = menu.addAction(
            standard_icon(self, QStyle.StandardPixmap.SP_DirOpenIcon),
            "Abrir carpeta",
        )
        folder.triggered.connect(self.open_folder)
        manage_mods = menu.addAction("Gestionar mods (Modrinth)…")
        manage_mods.triggered.connect(self.open_mods_dialog)
        copy_path = menu.addAction("Copiar ruta")
        copy_path.triggered.connect(lambda: self.copy_instance_path(instance))
        export = menu.addAction("Exportar instancia…")
        export.triggered.connect(self.export_instance)
        diagnose = menu.addAction("Diagnosticar problemas…")
        diagnose.triggered.connect(lambda: self._show_diagnostics(instance))
        menu.addSeparator()
        mods = menu.addAction("Abrir carpeta de mods")
        mods.triggered.connect(lambda: open_path(instance.mods_dir))
        saves = menu.addAction("Abrir carpeta de mundos")
        saves.triggered.connect(lambda: open_path(instance.game_dir / "saves"))
        logs = menu.addAction("Abrir logs")
        logs.triggered.connect(lambda: open_path(instance.logs_dir))
        menu.addSeparator()
        duplicate = menu.addAction("Duplicar instancia")
        duplicate.triggered.connect(self.duplicate_instance)
        repair = menu.addAction("Reparar / reinstalar…")
        repair.triggered.connect(self.repair_instance)
        delete = menu.addAction(
            standard_icon(self, QStyle.StandardPixmap.SP_TrashIcon),
            "Eliminar instancia",
        )
        delete.triggered.connect(self.delete_instance)
        return menu

    def _show_context_menu(self, instance_id: str, position) -> None:
        instance = self.instances.get(instance_id)
        if not instance:
            return
        self._select_instance(instance.id)
        self._instance_menu(instance).exec(position)

    def open_folder(self) -> None:
        instance = self._current_instance()
        if not instance:
            return
        open_path(instance.base_dir)

    def open_mods_dialog(self) -> None:
        instance = self._current_instance()
        if not instance:
            return
        dialog = ModsDialog(self.app_paths, instance, self)
        dialog._refresh_installed()
        dialog.exec()

    def install_optifine(self) -> None:
        instance = self._current_instance()
        if not instance:
            return
        if instance.loader not in ("fabric", "forge", "neoforge"):
            QMessageBox.information(
                self,
                "OptiFine",
                "OptiFine se puede instalar en instancias de Fabric, Forge o NeoForge.",
            )
            return
        if self._busy() or self._game_running():
            return
        self.append_log(
            f"Buscando OptiFine para {instance.loader} en Minecraft {instance.mc_version}…"
        )
        self.status.setText("Instalando OptiFine…")
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        worker = OptiFineWorker(instance, self)
        worker.pending = True
        worker.message.connect(self.append_log)
        worker.install_done.connect(self._optifine_done)
        worker.install_failed.connect(self._optifine_failed)
        worker.finished.connect(worker.deleteLater)
        self.optifine_worker = worker
        self._refresh_buttons()
        worker.start()

    def _optifine_done(self, info: str) -> None:
        self.optifine_worker = None
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText("OptiFine instalado")
        self.append_log(f"OptiFine: {info}")
        self._refresh_buttons()

    def _optifine_failed(self, error: str) -> None:
        self.optifine_worker = None
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText("No se pudo instalar OptiFine")
        self.append_log(f"OptiFine: {error}")
        self._refresh_buttons()
        box = QMessageBox(QMessageBox.Icon.Critical, "OptiFine", error, self)
        open_btn = None
        if "optifine.net" in error:
            open_btn = box.addButton(
                "Abrir optifine.net", QMessageBox.ButtonRole.AcceptRole
            )
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if open_btn is not None and box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl("https://optifine.net/downloads"))

    def copy_instance_path(self, instance: Instance) -> None:
        QApplication.clipboard().setText(str(instance.base_dir))
        self.status.setText("Ruta de la instancia copiada.")

    def edit_instance(self) -> None:
        instance = self._current_instance()
        if not instance or self._busy() or self._game_running():
            return

        dialog = EditInstanceDialog(instance, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        values = dialog.values()
        instance.name = values["name"]
        instance.username = values["username"]
        instance.memory = values["memory"]
        instance.java = values["java"]
        instance.skin = values.get("skin") or None
        instance.save()

        skin_message = ""
        try:
            from mc import skin as skin_service

            if instance.skin:
                destination = skin_service.apply_local_skin(
                    instance, Path(instance.skin), username=instance.username
                )
                skin_message = f" Skin local aplicada: {destination.name}."
                if skin_service.installed_csl(instance):
                    skin_message += " CustomSkinLoader ya está instalado."
                elif instance.loader in {"fabric", "forge", "neoforge"}:
                    skin_message += " Se instalará CustomSkinLoader al iniciar la instancia."
                else:
                    skin_message += " Para verla en el juego usa Fabric/Forge/NeoForge con CustomSkinLoader."
            else:
                skin_service.remove_local_skin(instance, username=instance.username)
        except Exception as exc:  # noqa: BLE001
            skin_message = f" No se pudo aplicar la skin: {exc}"

        self.load_instances(instance.id)
        self.append_log(f"Instancia '{instance.name}' actualizada.{skin_message}")
        self.status.setText("Cambios guardados.")

    def duplicate_instance(self) -> None:
        source = self._current_instance()
        if not source or self._busy() or self._game_running():
            return

        try:
            copy = Instance.create(
                self.app_paths.instances,
                name=f"{source.name} (copia)",
                mc_version=source.mc_version,
                loader=source.loader,
                loader_version=source.loader_version,
                username=source.username,
                memory=source.memory,
                java=source.java,
            )
            copy.skin = source.skin
            copy.save()
            for folder in ("mods", "config", "resourcepacks", "shaderpacks", "CustomSkinLoader"):
                origin = source.game_dir / folder
                if origin.exists():
                    shutil.copytree(
                        origin,
                        copy.game_dir / folder,
                        dirs_exist_ok=True,
                    )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo duplicar", str(exc))
            return

        self.load_instances(copy.id)
        self.append_log(
            f"Instancia '{source.name}' duplicada como '{copy.name}' "
            "(mods, config, resourcepacks y shaderpacks copiados)."
        )
        self.status.setText("Instancia duplicada.")

    def repair_instance(self) -> None:
        instance = self._current_instance()
        if not instance or self._busy() or self._game_running():
            return
        answer = QMessageBox.question(
            self,
            "Reparar instancia",
            f"¿Volver a verificar/instalar los archivos de '{instance.name}'?\n\n"
            "Esto no borra tus mundos ni mods; solo repara la versión, "
            "librerías y loader.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.start_install(instance, with_assets=True)

    def delete_instance(self) -> None:
        instance = self._current_instance()
        if not instance or self._busy():
            return

        answer = QMessageBox.question(
            self,
            "Eliminar instancia",
            f"¿Borrar '{instance.name}' y todos sus archivos?\n\n{instance.base_dir}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        if self._game_running():
            self.game_process.kill()
        instance.delete()
        self.append_log(f"Instancia '{instance.name}' eliminada.")
        self.current_instance_id = None
        self.load_instances()
        self.status.setText("Instancia eliminada.")

    def open_settings(self) -> None:
        if self._busy():
            return
        dialog = SettingsDialog(self.app_paths, self.settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.settings.update(**dialog.values())
        self.settings.save()
        self.status.setText("Ajustes guardados.")

    def open_report_dialog(self) -> None:
        if self._busy():
            return
        dialog = ReportDialog(self, self)
        dialog.exec()

    # ------------------------------------------------------------ shut down
    def closeEvent(self, event) -> None:
        if self._busy():
            QMessageBox.information(
                self,
                "Operación en curso",
                "Espera a que termine la instalación o la preparación del juego.",
            )
            event.ignore()
            return

        if self._game_running():
            answer = QMessageBox.question(
                self,
                "Minecraft sigue abierto",
                "¿Cerrar el launcher y Minecraft?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.game_process.kill()
            self.game_process.waitForFinished(3000)

        if self.manifest_worker and self.manifest_worker.isRunning():
            self.manifest_worker.wait(2000)

        if self.update_worker and self.update_worker.isRunning():
            if not self.update_worker.wait(1500):
                self.update_worker.terminate()
                self.update_worker.wait(500)

        if self.update_install_worker and self.update_install_worker.isRunning():
            if not self.update_install_worker.wait(1500):
                self.update_install_worker.terminate()
                self.update_install_worker.wait(500)

        if self._lan_hint_worker and self._lan_hint_worker.isRunning():
            self._lan_hint_worker.wait(1500)

        for worker in list(_LOADER_WORKERS):
            if worker.isRunning():
                worker.wait(1500)
        for worker in list(_LOADER_WORKERS):
            if worker.isRunning():
                worker.terminate()
                worker.wait(500)

        if self.isMaximized() or self.isFullScreen():
            self.settings.set("maximized", True)
        else:
            self.settings.set("maximized", False)
            geometry = self.geometry()
            self.settings.set(
                "geometry",
                [geometry.x(), geometry.y(), geometry.width(), geometry.height()],
            )
        self.settings.save()
        event.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setStyle("Fusion")

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#0f1117"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#e7e9f2"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#141823"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#1a1e28"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#e7e9f2"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#1c2030"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#e7e9f2"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#4c6ef5"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#1b1f2b"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#e7e9f2"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#6f778c"))
    app.setPalette(palette)

    app.setStyleSheet(APP_STYLE)
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(make_app_icon())

    window = MainWindow()
    window.show()

    # Gancho de humo para CI/empaquetado: cierra sola y permite capturar la UI.
    smoke_ms = os.environ.get("TIMEBLOCK_SMOKE_EXIT_MS") or os.environ.get(
        "PYLAUNCH_SMOKE_EXIT_MS"
    )
    if smoke_ms:
        def _smoke_finish() -> None:
            shot = os.environ.get("TIMEBLOCK_SMOKE_SHOT") or os.environ.get(
                "PYLAUNCH_SMOKE_SHOT"
            )
            if shot:
                try:
                    window.grab().save(shot)
                except Exception:  # noqa: BLE001
                    pass
            window.close()
            app.quit()

        QTimer.singleShot(max(200, int(smoke_ms)), _smoke_finish)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

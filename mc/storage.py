"""Rutas de la aplicación y del almacén compartido."""

from __future__ import annotations

import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .branding import APP_DATA_DIR, LEGACY_APP_DATA_DIRS


def _app_directory() -> Path:
    """Carpeta del launcher (sirve igual en desarrollo y empaquetado)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _migrate_legacy(legacy: Path, target: Path) -> Path | None:
    """Renombra una carpeta antigua; si no se puede, sigue usando la antigua."""
    if not legacy.is_dir():
        return None
    if target.exists():
        return target
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        legacy.rename(target)
        return target
    except OSError:
        # Archivos bloqueados o permisos: mejor seguir con los datos antiguos
        # que arrancar con una carpeta vacía.
        return legacy


def default_root() -> Path:
    """Carpeta de datos: portable, TIMEBLOCK_HOME o %APPDATA%\\<launcher>."""
    env = os.environ.get("TIMEBLOCK_HOME") or os.environ.get("PYLAUNCH_HOME")
    if env:
        return Path(env).expanduser().resolve()

    portable = _app_directory() / "portable.txt"
    if portable.exists():
        return _app_directory() / "data"

    if os.name == "nt":
        base = os.environ.get("APPDATA")
        if base:
            target = Path(base) / APP_DATA_DIR
            if not target.exists():
                for name in LEGACY_APP_DATA_DIRS:
                    migrated = _migrate_legacy(Path(base) / name, target)
                    if migrated is not None:
                        return migrated
            return target

    target = Path.home() / ".timeblock"
    if not target.exists():
        migrated = _migrate_legacy(Path.home() / ".pylaunch", target)
        if migrated is not None:
            return migrated
    return target


def slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()
    return slug or "instancia"


@dataclass
class AppPaths:
    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.shared = self.root / "shared"
        self.libraries = self.shared / "libraries"
        self.assets = self.shared / "assets"
        self.versions = self.shared / "versions"
        self.instances = self.root / "instances"
        self.installers = self.root / "installers"

    def ensure(self) -> "AppPaths":
        for path in (
            self.root,
            self.shared,
            self.libraries,
            self.assets,
            self.versions,
            self.instances,
            self.installers,
        ):
            path.mkdir(parents=True, exist_ok=True)
        return self


@dataclass
class DataPaths:
    """Rutas de una versión concreta dentro del almacén compartido."""

    root: Path
    version_id: str

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.versions = self.root / "versions"
        self.version_dir = self.versions / self.version_id
        self.version_json = self.version_dir / f"{self.version_id}.json"
        self.client_jar = self.version_dir / f"{self.version_id}.jar"
        self.libraries = self.root / "libraries"
        self.assets = self.root / "assets"
        self.asset_objects = self.assets / "objects"
        self.asset_indexes = self.assets / "indexes"
        self.log_configs = self.assets / "log_configs"
        self.natives = self.version_dir / "natives"

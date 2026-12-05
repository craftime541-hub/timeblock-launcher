"""Rutas estándar de una instalación de Minecraft."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class GamePaths:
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

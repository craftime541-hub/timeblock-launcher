"""Modelo de instancia: una carpeta autocontenida con su perfil."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .storage import slugify


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Instance:
    id: str
    name: str
    mc_version: str
    loader: str = "vanilla"
    loader_version: str | None = None
    username: str = "Steve"
    memory: str = "2G"
    java: str | None = None
    skin: str | None = None
    created: str = field(default_factory=_now)
    last_played: str | None = None
    base_dir: Path = field(default=Path("."), repr=False, compare=False)

    @property
    def version_id(self) -> str:
        if self.loader == "fabric":
            if not self.loader_version:
                raise ValueError("La instancia Fabric no tiene loader_version")
            return f"fabric-loader-{self.loader_version}-{self.mc_version}"
        if self.loader == "forge":
            if not self.loader_version:
                raise ValueError("La instancia Forge no tiene loader_version")
            return f"{self.mc_version}-forge-{self.loader_version}"
        if self.loader == "neoforge":
            if not self.loader_version:
                raise ValueError("La instancia NeoForge no tiene loader_version")
            return f"neoforge-{self.loader_version}"
        return self.mc_version

    @property
    def game_dir(self) -> Path:
        return self.base_dir / "minecraft"

    @property
    def mods_dir(self) -> Path:
        return self.game_dir / "mods"

    @property
    def logs_dir(self) -> Path:
        return self.game_dir / "logs"

    @property
    def config_path(self) -> Path:
        return self.base_dir / "instance.json"

    def ensure_dirs(self) -> None:
        self.game_dir.mkdir(parents=True, exist_ok=True)
        self.mods_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "mc_version": self.mc_version,
            "loader": self.loader,
            "loader_version": self.loader_version,
            "username": self.username,
            "memory": self.memory,
            "java": self.java,
            "skin": self.skin,
            "created": self.created,
            "last_played": self.last_played,
        }

    def save(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def mark_played(self) -> None:
        self.last_played = _now()
        self.save()

    def delete(self) -> None:
        shutil.rmtree(self.base_dir, ignore_errors=True)

    @classmethod
    def load(cls, base_dir: Path) -> "Instance":
        base_dir = Path(base_dir)
        data = json.loads((base_dir / "instance.json").read_text(encoding="utf-8"))
        data["base_dir"] = base_dir
        return cls(**data)

    @classmethod
    def list_all(cls, instances_dir: Path) -> list["Instance"]:
        instances_dir = Path(instances_dir)
        if not instances_dir.exists():
            return []

        instances = []
        for child in sorted(instances_dir.iterdir()):
            if child.is_dir() and (child / "instance.json").exists():
                try:
                    instances.append(cls.load(child))
                except (OSError, ValueError, TypeError, json.JSONDecodeError):
                    continue
        return instances

    @classmethod
    def create(
        cls,
        instances_dir: Path,
        name: str,
        mc_version: str,
        loader: str = "vanilla",
        loader_version: str | None = None,
        username: str = "Steve",
        memory: str = "2G",
        java: str | None = None,
    ) -> "Instance":
        instances_dir = Path(instances_dir)
        instances_dir.mkdir(parents=True, exist_ok=True)

        slug = slugify(name)
        candidate = instances_dir / slug
        counter = 2
        while candidate.exists():
            candidate = instances_dir / f"{slug}-{counter}"
            counter += 1

        instance = cls(
            id=candidate.name,
            name=name.strip(),
            mc_version=mc_version,
            loader=loader,
            loader_version=loader_version,
            username=username.strip() or "Steve",
            memory=memory,
            java=java,
            base_dir=candidate,
        )
        instance.ensure_dirs()
        instance.save()
        return instance

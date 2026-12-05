"""Soporte de skins locales para modo offline (CustomSkinLoader).

La forma más compatible de mostrar una skin en offline es usar el mod
CustomSkinLoader (Fabric/Forge/NeoForge). Este módulo copia el PNG elegido a la
carpeta LocalSkin de la instancia y se asegura de que la config de CSL incluya
la fuente local.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .instance import Instance


class SkinError(RuntimeError):
    pass


def _csl_dir(instance: Instance) -> Path:
    return instance.game_dir / "CustomSkinLoader"


def _ensure_local_source(config: dict, username: str) -> dict:
    loadlist = config.get("loadlist")
    if not isinstance(loadlist, list):
        loadlist = []

    local = {
        "name": "LocalSkin",
        "type": "Legacy",
        "skin": "LocalSkin/skins/{USERNAME}.png",
        "model": "auto",
        "cape": "LocalSkin/capes/{USERNAME}.png",
        "elytra": "LocalSkin/elytras/{USERNAME}.png",
    }

    found = False
    new_list = []
    for entry in loadlist:
        if isinstance(entry, dict) and entry.get("name") == "LocalSkin":
            # Conserva la entrada pero asegura que apunte a LocalSkin.
            merged = dict(local)
            merged.update({k: v for k, v in entry.items() if v})
            merged["name"] = "LocalSkin"
            merged["type"] = "Legacy"
            merged.setdefault("skin", local["skin"])
            new_list.append(merged)
            found = True
        else:
            new_list.append(entry)

    if not found:
        # Prioridad: LocalSkin primero, luego las demás fuentes.
        new_list.insert(0, local)

    config["loadlist"] = new_list
    config.setdefault("enableDynamicSkull", True)
    config.setdefault("enableTransparentSkin", True)
    config.setdefault("forceLoadAllTextures", True)
    config.setdefault("enableUpdateSkull", False)
    config.setdefault("enableLocalProfileCache", False)
    config.setdefault("enableCacheAutoClean", False)
    return config


def apply_local_skin(instance: Instance, source: Path, username: str | None = None) -> Path:
    """Copia un PNG como skin local de CustomSkinLoader.

    Devuelve la ruta destino dentro de la instancia.
    """
    source = Path(source)
    if not source.is_file():
        raise SkinError(f"No se encontró el archivo de skin: {source}")
    if source.suffix.lower() != ".png":
        raise SkinError("La skin debe ser un archivo .png")

    name = (username or instance.username or "Player").strip() or "Player"
    csl_dir = _csl_dir(instance)
    skins_dir = csl_dir / "LocalSkin" / "skins"
    capes_dir = csl_dir / "LocalSkin" / "capes"
    elytras_dir = csl_dir / "LocalSkin" / "elytras"
    skins_dir.mkdir(parents=True, exist_ok=True)
    capes_dir.mkdir(parents=True, exist_ok=True)
    elytras_dir.mkdir(parents=True, exist_ok=True)

    destination = skins_dir / f"{name}.png"
    shutil.copy2(source, destination)

    config_path = csl_dir / "CustomSkinLoader.json"
    config: dict = {}
    if config_path.exists():
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                config = loaded
        except (OSError, ValueError):
            config = {}

    config = _ensure_local_source(config, name)
    config_path.write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return destination


def remove_local_skin(instance: Instance, username: str | None = None) -> None:
    """Elimina la skin local copiada para el usuario dado."""
    name = (username or instance.username or "Player").strip() or "Player"
    target = _csl_dir(instance) / "LocalSkin" / "skins" / f"{name}.png"
    try:
        target.unlink()
    except FileNotFoundError:
        return


def has_local_skin(instance: Instance, username: str | None = None) -> bool:
    name = (username or instance.username or "Player").strip() or "Player"
    return (_csl_dir(instance) / "LocalSkin" / "skins" / f"{name}.png").is_file()


def installed_csl(instance: Instance) -> bool:
    mods = instance.mods_dir
    if not mods.is_dir():
        return False
    for item in mods.iterdir():
        lowered = item.name.lower()
        if "customskinloader" in lowered and lowered.endswith((".jar", ".jar.disabled")):
            return True
    return False

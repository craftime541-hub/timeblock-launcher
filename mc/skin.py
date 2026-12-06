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

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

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

def _copy_rect(src, x, y, w, h):
    return src.copy(x, y, w, h)


def _scale_nearest(image, scale):
    from PySide6.QtCore import Qt
    return image.scaled(
        image.width() * scale,
        image.height() * scale,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )


def render_skin_preview(source, *, size: int = 192):
    """Renderiza una vista frontal simple de una skin de Minecraft (64x64/64x32)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

    canvas = QPixmap(size, size)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    if not source:
        painter.setPen(QColor("#8b93a7"))
        painter.drawText(canvas.rect(), Qt.AlignmentFlag.AlignCenter, "Sin skin")
        painter.end()
        return canvas

    image = QImage(str(source))
    if image.isNull():
        painter.setPen(QColor("#8b93a7"))
        painter.drawText(canvas.rect(), Qt.AlignmentFlag.AlignCenter, "PNG invalido")
        painter.end()
        return canvas

    if image.width() == 64 and image.height() == 32:
        expanded = QImage(64, 64, QImage.Format.Format_ARGB32)
        expanded.fill(Qt.GlobalColor.transparent)
        p = QPainter(expanded)
        p.drawImage(0, 0, image)
        def mirror(sx, sy, sw, sh, dx, dy):
            part = image.copy(sx, sy, sw, sh).mirrored(True, False)
            p.drawImage(dx, dy, part)
        mirror(4, 16, 4, 4, 20, 48)
        mirror(8, 16, 4, 4, 24, 48)
        mirror(0, 20, 4, 12, 24, 52)
        mirror(4, 20, 4, 12, 20, 52)
        mirror(8, 20, 4, 12, 16, 52)
        mirror(12, 20, 4, 12, 28, 52)
        mirror(44, 16, 4, 4, 36, 48)
        mirror(48, 16, 4, 4, 40, 48)
        mirror(40, 20, 4, 12, 40, 52)
        mirror(44, 20, 4, 12, 36, 52)
        mirror(48, 20, 4, 12, 32, 52)
        mirror(52, 20, 4, 12, 44, 52)
        p.end()
        image = expanded
    elif image.width() != 64 or image.height() != 64:
        scaled = image.scaled(size - 16, size - 16, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
        x = (size - scaled.width()) // 2
        y = (size - scaled.height()) // 2
        painter.drawImage(x, y, scaled)
        painter.end()
        return canvas

    scale = max(4, min(size // 40, 10))
    head = image.copy(8, 8, 8, 8)
    hat = image.copy(40, 8, 8, 8)
    body = image.copy(20, 20, 8, 12)
    arm_r = image.copy(44, 20, 4, 12)
    arm_l = image.copy(36, 52, 4, 12)
    leg_r = image.copy(4, 20, 4, 12)
    leg_l = image.copy(20, 52, 4, 12)
    body2 = image.copy(20, 36, 8, 12)
    arm_r2 = image.copy(44, 36, 4, 12)
    arm_l2 = image.copy(52, 52, 4, 12)
    leg_r2 = image.copy(4, 36, 4, 12)
    leg_l2 = image.copy(4, 52, 4, 12)

    total_w = 16 * scale
    total_h = 32 * scale
    ox = (size - total_w) // 2
    oy = (size - total_h) // 2

    def draw(part, px, py):
        painter.drawImage(ox + px * scale, oy + py * scale, part.scaled(part.width() * scale, part.height() * scale, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation))

    draw(arm_r, 0, 8)
    draw(arm_r2, 0, 8)
    draw(leg_r, 4, 20)
    draw(leg_r2, 4, 20)
    draw(body, 4, 8)
    draw(body2, 4, 8)
    draw(leg_l, 8, 20)
    draw(leg_l2, 8, 20)
    draw(head, 4, 0)
    draw(hat, 4, 0)
    draw(arm_l, 12, 8)
    draw(arm_l2, 12, 8)

    painter.end()
    return canvas


def ensure_customskinloader(instance: Instance, *, log=None) -> bool:
    """Instala CustomSkinLoader desde Modrinth si hace falta.

    Devuelve True si ya est? o se instal?; False si no aplica.
    """
    if installed_csl(instance):
        return True
    if instance.loader not in {"fabric", "forge", "neoforge"}:
        if log:
            log("La skin local necesita Fabric/Forge/NeoForge + CustomSkinLoader.")
        return False
    try:
        from .modrinth import install_version, search_mods
    except Exception:
        return False

    if log:
        log("Instalando CustomSkinLoader para mostrar la skin en el juego...")
    try:
        results = search_mods("CustomSkinLoader", instance.mc_version, instance.loader, limit=10) or []
    except Exception as exc:
        if log:
            log(f"No se pudo buscar CustomSkinLoader: {exc}")
        return False

    chosen = None
    for version in results:
        if getattr(version, "slug", "") == "customskinloader":
            chosen = version
            break
    if chosen is None and results:
        chosen = results[0]
    if chosen is None:
        if log:
            log("No se encontr? CustomSkinLoader compatible en Modrinth.")
        return False

    try:
        install_version(chosen, instance.mods_dir)
    except Exception as exc:
        if log:
            log(f"No se pudo instalar CustomSkinLoader: {exc}")
        return False
    if log:
        log("CustomSkinLoader instalado.")
    return True

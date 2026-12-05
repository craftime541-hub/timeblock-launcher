"""Exportar e importar instancias completas de TimeBlock Launcher (.zip)."""

from __future__ import annotations

import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .instance import Instance
from .storage import AppPaths, slugify

Log = Callable[[str], None]

EXPORT_META = "timeblock-export.json"
LEGACY_EXPORT_META = "pylaunch-export.json"
EXPORT_VERSION = 1


def _noop(_: str) -> None:
    pass


class TransferError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def export_instance(
    instance: Instance,
    dest: Path,
    *,
    include_logs: bool = False,
    log: Log | None = None,
) -> Path:
    """Empaqueta la carpeta de una instancia en ``dest`` (.zip)."""
    log = log or _noop
    dest = Path(dest)
    base = instance.base_dir.resolve()
    if not base.is_dir():
        raise TransferError(f"No se encontró la instancia: {base}")
    dest.parent.mkdir(parents=True, exist_ok=True)

    excluded = {".tmp", "__pycache__"}
    log(f"Empaquetando {instance.name}…")
    count = 0
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            EXPORT_META,
            json.dumps(
                {
                    "format": "timeblock-instance",
                    "version": EXPORT_VERSION,
                    "exported_at": _now(),
                    "name": instance.name,
                    "mc_version": instance.mc_version,
                    "loader": instance.loader,
                },
                indent=2,
                ensure_ascii=False,
            ),
        )
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(base)
            parts = rel.parts
            if any(part in excluded for part in parts):
                continue
            if not include_logs and any(
                part in {"logs", "crash-reports"} for part in parts
            ):
                continue
            if path.resolve() == dest.resolve():
                continue
            zf.write(path, rel.as_posix())
            count += 1
    log(f"Listo: {count} archivos en {dest.name}.")
    return dest


def _find_prefix(names: list[str]) -> str:
    for name in names:
        if name == "instance.json":
            return ""
        if name.endswith("/instance.json"):
            return name[: -len("instance.json")]
    raise TransferError(
        "El archivo .zip no parece una instancia de TimeBlock Launcher "
        "(falta instance.json)."
    )


def _safe_target(target: Path, rel: str) -> Path:
    candidate = (target / rel).resolve()
    try:
        candidate.relative_to(target.resolve())
    except ValueError:
        raise TransferError(f"Ruta no segura dentro del zip: {rel}") from None
    return candidate


def import_instance(
    app: AppPaths,
    archive: Path,
    *,
    name: str | None = None,
    log: Log | None = None,
) -> Instance:
    """Extrae un .zip exportado por TimeBlock Launcher como una instancia nueva."""
    log = log or _noop
    archive = Path(archive)
    if not archive.is_file():
        raise TransferError(f"No se encontró el archivo: {archive}")

    try:
        with zipfile.ZipFile(archive) as zf:
            names = zf.namelist()
            prefix = _find_prefix(names)
            meta = {}
            meta_name = next(
                (
                    candidate
                    for candidate in (EXPORT_META, LEGACY_EXPORT_META)
                    if candidate in names
                ),
                None,
            )
            if meta_name:
                try:
                    meta = json.loads(zf.read(meta_name).decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    meta = {}

            display = (
                name
                or meta.get("name")
                or archive.stem
            ).strip() or "Instancia importada"

            app.instances.mkdir(parents=True, exist_ok=True)
            slug = slugify(display)
            target = app.instances / slug
            counter = 2
            while target.exists():
                target = app.instances / f"{slug}-{counter}"
                counter += 1

            log(f"Importando «{display}»…")
            extracted = 0
            for info in zf.infolist():
                member = info.filename
                if member in {EXPORT_META, LEGACY_EXPORT_META} or info.is_dir():
                    continue
                if prefix and not member.startswith(prefix):
                    continue
                rel = member[len(prefix):] if prefix else member
                if not rel or rel == "instance.json":
                    continue
                if rel.startswith("/") or ".." in Path(rel).parts:
                    continue
                dest = _safe_target(target, rel)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, dest.open("wb") as out:
                    shutil.copyfileobj(src, out)
                extracted += 1
    except zipfile.BadZipFile as exc:
        raise TransferError("El archivo no es un .zip válido.") from exc

    instance = Instance(
        id=target.name,
        name=display,
        mc_version=str(meta.get("mc_version") or "1.21.1"),
        loader=str(meta.get("loader") or "vanilla"),
        base_dir=target,
        created=_now(),
    )
    # Si el zip trae instance.json, conservamos sus ajustes.
    try:
        with zipfile.ZipFile(archive) as zf:
            raw = zf.read(prefix + "instance.json")
        data = json.loads(raw.decode("utf-8"))
        instance.mc_version = str(data.get("mc_version") or instance.mc_version)
        instance.loader = str(data.get("loader") or instance.loader)
        instance.loader_version = data.get("loader_version")
        instance.username = str(data.get("username") or instance.username)
        instance.memory = str(data.get("memory") or instance.memory)
        instance.java = data.get("java")
        instance.created = str(data.get("created") or instance.created)
    except (KeyError, ValueError, UnicodeDecodeError, OSError):
        pass

    instance.id = target.name
    instance.name = display
    instance.base_dir = target
    instance.ensure_dirs()
    instance.save()
    log(f"Instancia importada: {instance.name} ({extracted} archivos).")
    return instance

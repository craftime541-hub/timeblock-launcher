"""Importación de modpacks de Modrinth (.mrpack)."""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path
from typing import Callable

from .instance import Instance
from .net import download_many
from .storage import AppPaths

Log = Callable[[str], None]


def _noop(_: str) -> None:
    pass


class ModpackError(RuntimeError):
    pass


def _loader_from_deps(deps: dict) -> tuple[str, str | None]:
    # Modrinth keys: fabric-loader, forge, neoforge, quilt-loader
    if "fabric-loader" in deps:
        return "fabric", str(deps["fabric-loader"])
    if "neoforge" in deps:
        return "neoforge", str(deps["neoforge"])
    if "forge" in deps:
        return "forge", str(deps["forge"])
    if "quilt-loader" in deps:
        # Quilt no está soportado aún; lo tratamos como fabric-like no soportado.
        raise ModpackError(
            "Este modpack usa Quilt, que aún no está soportado por TimeBlock Launcher."
        )
    return "vanilla", None


def import_mrpack(
    app: AppPaths,
    mrpack_path: Path,
    *,
    name: str | None = None,
    username: str = "Steve",
    memory: str = "4G",
    java: str | None = None,
    log: Log | None = None,
    on_progress=None,
) -> Instance:
    log = log or _noop
    mrpack_path = Path(mrpack_path)
    if not mrpack_path.exists():
        raise ModpackError(f"No se encontró el archivo: {mrpack_path}")

    with zipfile.ZipFile(mrpack_path) as zf:
        try:
            index = json.loads(zf.read("modrinth.index.json").decode("utf-8"))
        except KeyError as exc:
            raise ModpackError("El archivo no es un .mrpack válido (falta modrinth.index.json).") from exc
        except Exception as exc:
            raise ModpackError(f"No se pudo leer el modpack: {exc}") from exc

        deps = index.get("dependencies") or {}
        mc_version = deps.get("minecraft")
        if not mc_version:
            raise ModpackError("El modpack no especifica la versión de Minecraft.")

        loader, loader_version = _loader_from_deps(deps)
        pack_name = (name or index.get("name") or mrpack_path.stem).strip() or "Modpack"

        log(f"Creando instancia '{pack_name}' ({mc_version} / {loader})...")
        instance = Instance.create(
            app.instances,
            pack_name,
            mc_version,
            loader=loader,
            loader_version=loader_version,
            username=username,
            memory=memory,
            java=java,
        )

        files = index.get("files") or []
        tasks: list[tuple[str, Path, str | None, int | None]] = []
        skipped = 0
        for entry in files:
            env = entry.get("env") or {}
            if str(env.get("client", "")).lower() == "unsupported":
                skipped += 1
                continue
            rel = entry.get("path")
            downloads = entry.get("downloads") or []
            if not rel or not downloads:
                skipped += 1
                continue
            # Seguridad: evitar traversal
            dest = (instance.game_dir / rel).resolve()
            try:
                dest.relative_to(instance.game_dir.resolve())
            except Exception:
                skipped += 1
                continue
            hashes = entry.get("hashes") or {}
            sha1 = hashes.get("sha1")
            size = entry.get("fileSize")
            tasks.append((downloads[0], dest, sha1, size))

        log(f"Descargando {len(tasks)} archivos del modpack...")
        if tasks:
            download_many(tasks, workers=16, label="modpack", on_progress=on_progress)
        if skipped:
            log(f"Se omitieron {skipped} entradas no compatibles.")

        # Copiar overrides
        extracted = 0
        for prefix, target_root in (
            ("overrides/", instance.game_dir),
            ("client-overrides/", instance.game_dir),
        ):
            for info in zf.infolist():
                if not info.filename.startswith(prefix):
                    continue
                rel = info.filename[len(prefix):]
                if not rel or rel.endswith("/"):
                    continue
                # Seguridad
                dest = (target_root / rel).resolve()
                try:
                    dest.relative_to(target_root.resolve())
                except Exception:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, dest.open("wb") as out:
                    shutil.copyfileobj(src, out)
                extracted += 1
        if extracted:
            log(f"Se copiaron {extracted} archivos de overrides.")

    instance.ensure_dirs()
    instance.save()
    log(f"Modpack importado: {instance.name}")
    return instance

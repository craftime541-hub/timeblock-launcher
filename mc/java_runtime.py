"""Descarga y gestión de runtimes de Java provistos por Mojang."""

from __future__ import annotations

import json
import os
import platform
import shutil
import struct
from pathlib import Path
from typing import Callable

from .manifest import fetch_json
from .net import download_many
from .storage import AppPaths

RUNTIME_ALL_URL = (
    "https://launchermeta.mojang.com/v1/products/java-runtime/"
    "2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json"
)

Log = Callable[[str], None]


def _noop(_: str) -> None:
    pass


def component_for_major(major: int | None) -> str:
    """Elige un componente de runtime de Mojang seg?n la versi?n de Java."""
    if major and major >= 21:
        return "java-runtime-delta"
    if major and major >= 17:
        return "java-runtime-gamma"
    return "jre-legacy"


def runtime_platform() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch64 = struct.calcsize("P") == 8

    if system == "windows":
        if machine in ("arm64", "aarch64"):
            return "windows-arm64"
        return "windows-x64" if arch64 else "windows-x86"
    if system == "darwin":
        if machine in ("arm64", "aarch64"):
            return "mac-os-arm64"
        return "mac-os"
    if system == "linux":
        if machine in ("i386", "i686"):
            return "linux-i386"
        return "linux"
    raise RuntimeError(f"Plataforma no soportada para runtime Java: {system}/{machine}")


def _java_bin(runtime_dir: Path) -> Path:
    candidates = [
        runtime_dir / "bin" / ("java.exe" if os.name == "nt" else "java"),
        runtime_dir / "jre.bundle" / "Contents" / "Home" / "bin" / "java",
        runtime_dir / "Contents" / "Home" / "bin" / "java",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    # Fallback: búsqueda superficial
    for pattern in ("bin/java.exe", "bin/java", "*/bin/java.exe", "*/bin/java"):
        for found in runtime_dir.glob(pattern):
            if found.is_file():
                return found
    raise FileNotFoundError(f"No se encontró java en el runtime: {runtime_dir}")


def ensure_java_runtime(
    app: AppPaths,
    component: str,
    *,
    log: Log | None = None,
    on_progress=None,
) -> Path:
    """Descarga el runtime Java de Mojang para el componente indicado.

    Devuelve la ruta al ejecutable ``java`` dentro del runtime.
    """
    log = log or _noop
    platform_key = runtime_platform()

    all_data = fetch_json(RUNTIME_ALL_URL)
    platform_entries = (all_data.get(platform_key) or {}).get(component) or []
    if not platform_entries:
        raise RuntimeError(
            f"Mojang no ofrece el runtime '{component}' para {platform_key}."
        )

    entry = platform_entries[0]
    manifest_info = entry.get("manifest") or {}
    manifest_url = manifest_info.get("url")
    if not manifest_url:
        raise RuntimeError(f"Runtime '{component}' sin manifest.")

    runtime_dir = app.shared / "runtime" / component
    marker = runtime_dir / ".pylaunch-complete"
    java_bin = None
    if marker.exists():
        try:
            java_bin = _java_bin(runtime_dir)
            return java_bin
        except Exception:  # noqa: BLE001
            pass

    log(f"Descargando Java runtime '{component}' ({platform_key})...")
    manifest = fetch_json(manifest_url)

    tasks: list[tuple[str, Path, str | None, int | None]] = []
    links: list[tuple[str, Path]] = []
    exec_files: list[Path] = []
    files = manifest.get("files") or {}
    for rel, info in files.items():
        rel_path = Path(rel)
        # Seguridad básica contra traversal
        try:
            dest = (runtime_dir / rel_path).resolve()
            dest.relative_to(runtime_dir.resolve())
        except Exception:  # noqa: BLE001
            continue

        ftype = info.get("type")
        if ftype == "directory":
            dest.mkdir(parents=True, exist_ok=True)
        elif ftype == "link":
            target = info.get("target")
            if target:
                links.append((target, dest))
        elif ftype == "file":
            downloads = info.get("downloads") or {}
            raw = downloads.get("raw")
            if not raw or not raw.get("url"):
                continue
            tasks.append((raw["url"], dest, raw.get("sha1"), raw.get("size")))
            if info.get("executable"):
                exec_files.append(dest)

    if tasks:
        download_many(tasks, workers=16, label="runtime", on_progress=on_progress)

    if os.name != "nt":
        for p in exec_files:
            try:
                if p.exists():
                    p.chmod(p.stat().st_mode | 0o755)
            except OSError:
                pass

    for target, dest in links:
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() or dest.is_symlink():
                dest.unlink()
            os.symlink(target, dest)
        except Exception:  # noqa: BLE001
            # Fallback: copiar si el target existe como archivo relativo
            try:
                target_path = (dest.parent / target).resolve()
                if target_path.exists() and target_path.is_file():
                    shutil.copy2(target_path, dest)
            except Exception:  # noqa: BLE001
                pass

    # En Unix, asegurar ejecutable en bin
    if os.name != "nt":
        bin_dir = runtime_dir / "bin"
        if bin_dir.is_dir():
            for p in bin_dir.iterdir():
                if p.is_file():
                    try:
                        p.chmod(p.stat().st_mode | 0o755)
                    except OSError:
                        pass

    marker.write_text(entry.get("version", {}).get("name", "ok"), encoding="utf-8")
    java_bin = _java_bin(runtime_dir)
    log(f"Runtime Java listo: {java_bin}")
    return java_bin


def ensure_usable_java(
    app: AppPaths,
    *,
    java: str | None = None,
    required: int | None = None,
    component: str | None = None,
    log: Log | None = None,
    on_progress=None,
) -> str:
    """Devuelve un Java usable; si falta, descarga el runtime de Mojang."""
    from .launch import java_major, resolve_java

    log = log or _noop
    try:
        resolved = resolve_java(java)
        if required is None:
            return resolved
        major = java_major(resolved)
        if major is not None and major >= required:
            return resolved
        log(
            f"Java detectado ({major or 'desconocido'}) no cumple Java {required}+; "
            "se descargar? un runtime compatible."
        )
    except Exception as exc:
        if java:
            # El usuario pidi? un Java espec?fico: no lo reemplazamos en silencio.
            raise
        log(f"No se encontr? Java local ({exc}). Descargando runtime de Mojang...")

    chosen = component or component_for_major(required)
    return str(ensure_java_runtime(app, chosen, log=log, on_progress=on_progress))

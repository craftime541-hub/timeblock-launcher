"""Resolución de librerías Maven y extracción de nativos."""

from __future__ import annotations

import shutil
import struct
import zipfile
from pathlib import Path

from .rules import allowed, current_os


def _arch_bits() -> str:
    return "64" if struct.calcsize("P") == 8 else "32"


def maven_path(name: str) -> str:
    """``group:artifact:version[:classifier][:ext]`` -> ruta relativa."""
    parts = name.split(":")
    if len(parts) < 3:
        raise ValueError(f"Coordenada Maven inválida: {name}")

    group, artifact, version = parts[0], parts[1], parts[2]
    classifier = parts[3] if len(parts) > 3 and parts[3] else None
    extension = parts[4] if len(parts) > 4 and parts[4] else "jar"

    filename = f"{artifact}-{version}"
    if classifier:
        filename += f"-{classifier}"
    filename += f".{extension}"

    return "/".join(group.split(".") + [artifact, version, filename])


def _maven_artifact(lib: dict, classifier: str | None = None) -> dict:
    """Construye una entrada de descarga para librerías sin ``downloads``."""
    base = lib.get("url", "https://libraries.minecraft.net/")
    if not base.endswith("/"):
        base += "/"

    name = lib.get("name", "")
    if classifier:
        parts = name.split(":")
        if len(parts) == 3:
            name = f"{parts[0]}:{parts[1]}:{parts[2]}:{classifier}"

    path = maven_path(name)
    return {
        "path": path,
        "url": base + path,
        "sha1": lib.get("sha1"),
        "size": lib.get("size"),
    }


def collect_libraries(
    version: dict, features: dict[str, bool]
) -> tuple[list[dict], list[tuple[dict, dict]]]:
    """Devuelve (artefactos de classpath, [(artefacto nativo, librería)])."""
    classpath: list[dict] = []
    native_libs: list[tuple[dict, dict]] = []

    for lib in version.get("libraries", []):
        if not allowed(lib.get("rules"), features):
            continue

        downloads = lib.get("downloads") or {}
        artifact = downloads.get("artifact")

        if artifact and artifact.get("path"):
            if not artifact.get("url"):
                base = lib.get("url")
                if base:
                    artifact = {
                        **artifact,
                        "url": f"{base.rstrip('/')}/{artifact['path']}",
                    }
                else:
                    # Artefacto generado por el instalador del loader
                    # (por ejemplo forge:client o minecraft-client-patched).
                    artifact = {**artifact, "url": None}
            classpath.append(artifact)
        elif "natives" not in lib:
            classpath.append(_maven_artifact(lib))

        natives = lib.get("natives")
        if natives:
            classifier = natives.get(current_os())
            if classifier:
                classifier = classifier.replace("${arch}", _arch_bits())
                native = (downloads.get("classifiers") or {}).get(classifier)
                if not native:
                    native = _maven_artifact(lib, classifier=classifier)
                native_libs.append((native, lib))

    return classpath, native_libs


def extract_natives(
    natives_dir: Path, native_libs: list[tuple[dict, dict]], libraries_dir: Path
) -> None:
    """Descomprime los .dll/.so/.dylib en una carpeta plana."""
    natives_dir.mkdir(parents=True, exist_ok=True)
    # Las versiones modernas usan subcarpetas vía -Djna.tmpdir, -Dorg.lwjgl... etc.
    for subdir in ("java", "jna", "lwjgl", "netty"):
        (natives_dir / subdir).mkdir(parents=True, exist_ok=True)
    root = natives_dir.resolve()

    for artifact, lib in native_libs:
        jar = libraries_dir / artifact["path"]
        if not jar.exists():
            raise FileNotFoundError(f"Falta la librería nativa: {jar}")

        excludes = (lib.get("extract") or {}).get("exclude", [])
        with zipfile.ZipFile(jar) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue

                name = info.filename.replace("\\", "/")
                if name.startswith("META-INF/"):
                    continue
                if any(name.startswith(prefix) for prefix in excludes):
                    continue

                target = (natives_dir / name).resolve()
                # Protección contra entradas maliciosas tipo "../../evil".
                if target != root and root not in target.parents:
                    continue

                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, target.open("wb") as destination:
                    shutil.copyfileobj(source, destination)

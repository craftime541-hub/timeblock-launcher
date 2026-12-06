"""Instalación y resolución de versiones, incluida la herencia de loaders.

Una versión con ``inheritsFrom`` (Fabric, Forge, NeoForge...) se resuelve
fusionando el JSON del padre con el del hijo. El cliente y los assets siguen
viviendo en la carpeta de la versión vanilla base.
"""

from __future__ import annotations

import copy
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .assets import ensure_assets
from .launch import resolve_java
from .libraries import collect_libraries, extract_natives, maven_path
from .manifest import fetch_json, load_manifest
from .manifest import resolve_version as resolve_manifest_version
from .net import download, download_many, http_get
from .storage import AppPaths, DataPaths

FABRIC_META = "https://meta.fabricmc.net/v2"
FORGE_PROMOS = (
    "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
)
FORGE_MAVEN = "https://maven.minecraftforge.net"
FORGE_METADATA = f"{FORGE_MAVEN}/net/minecraftforge/forge/maven-metadata.xml"
NEOFORGE_MAVEN = "https://maven.neoforged.net/releases"
NEOFORGE_METADATA = (
    f"{NEOFORGE_MAVEN}/net/neoforged/neoforge/maven-metadata.xml"
)

FEATURES = {
    "is_demo_user": False,
    "has_custom_resolution": False,
    "has_quick_plays_support": False,
    "is_quick_play_singleplayer": False,
    "is_quick_play_multiplayer": False,
    "is_quick_play_realms": False,
}

Log = Callable[[str], None]
Progress = Callable[[int, int], None]


def _noop(_: str) -> None:
    pass


@dataclass
class ResolvedVersion:
    id: str
    base_id: str
    data: dict
    json_path: Path


@dataclass
class PreparedFiles:
    classpath: list[dict]
    natives: list[tuple[dict, dict]]
    paths: DataPaths
    assets_root: Path
    asset_index: str
    logging_config: Path | None


def fetch_vanilla(app: AppPaths, version_id: str) -> dict:
    manifest, _from_cache = load_manifest(app.root)
    entry = resolve_manifest_version(manifest, version_id)
    data = fetch_json(entry["url"])

    destination = DataPaths(app.shared, version_id).version_json
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return data


def _load_version_json(app: AppPaths, version_id: str) -> dict:
    path = DataPaths(app.shared, version_id).version_json
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))

    try:
        return fetch_vanilla(app, version_id)
    except SystemExit as exc:
        raise FileNotFoundError(
            f"No está instalada la versión {version_id}. Instálala primero."
        ) from exc


def resolve_version(app: AppPaths, version_id: str, _chain: list[str] | None = None) -> ResolvedVersion:
    chain = _chain or []
    if version_id in chain:
        raise ValueError(f"Herencia circular de versiones: {' -> '.join(chain + [version_id])}")

    data = _load_version_json(app, version_id)
    parent_id = data.get("inheritsFrom")

    if parent_id:
        parent = resolve_version(app, parent_id, chain + [version_id])
        merged = _merge_versions(parent.data, data)
        base_id = parent.base_id
    else:
        merged = copy.deepcopy(data)
        base_id = version_id

    merged["id"] = data.get("id", version_id)
    return ResolvedVersion(
        id=version_id,
        base_id=base_id,
        data=merged,
        json_path=DataPaths(app.shared, version_id).version_json,
    )


def _merge_versions(parent: dict, child: dict) -> dict:
    merged = copy.deepcopy(parent)

    for key, value in child.items():
        if key in ("id", "inheritsFrom"):
            continue
        if key == "libraries":
            merged["libraries"] = _merge_libraries(
                parent.get("libraries", []), value
            )
        elif key == "arguments":
            merged["arguments"] = _merge_arguments(parent.get("arguments"), value)
        elif key == "downloads":
            merged["downloads"] = {**merged.get("downloads", {}), **value}
        else:
            merged[key] = copy.deepcopy(value)

    if "arguments" in merged:
        merged.pop("minecraftArguments", None)
    merged["id"] = child.get("id", merged.get("id", ""))
    return merged


def _merge_libraries(parent: list[dict], child: list[dict]) -> list[dict]:
    result = copy.deepcopy(parent)
    positions = {lib.get("name"): index for index, lib in enumerate(result)}

    for lib in child:
        name = lib.get("name")
        if name in positions:
            result[positions[name]] = copy.deepcopy(lib)
        else:
            positions[name] = len(result)
            result.append(copy.deepcopy(lib))

    return result


def _merge_arguments(parent: dict | None, child: dict | None) -> dict:
    if not parent:
        return copy.deepcopy(child or {"game": [], "jvm": []})
    if not child:
        return copy.deepcopy(parent)

    return {
        "game": list(parent.get("game", [])) + list(child.get("game", [])),
        "jvm": list(parent.get("jvm", [])) + list(child.get("jvm", [])),
    }


def fabric_loader_versions(mc_version: str) -> list[dict]:
    url = f"{FABRIC_META}/versions/loader/{mc_version}"
    data = json.loads(http_get(url, timeout=30).decode("utf-8"))
    return [item.get("loader", {}) for item in data]


def latest_fabric_loader(mc_version: str) -> str | None:
    loaders = fabric_loader_versions(mc_version)
    for loader in loaders:
        if loader.get("stable"):
            return loader.get("version")
    return loaders[0].get("version") if loaders else None


def _version_key(text: str) -> tuple[int, ...]:
    return tuple(
        int(part) if part.isdigit() else -1 for part in re.split(r"[.\-+]", text)
    )


def _maven_versions(url: str) -> list[str]:
    xml = http_get(url, timeout=30).decode("utf-8", "replace")
    return re.findall(r"<version>([^<]+)</version>", xml)


def forge_versions(mc_version: str) -> list[dict]:
    """Versiones de Forge para una versión de Minecraft, la más nueva primero."""
    prefix = f"{mc_version}-"
    full_versions = [
        item for item in _maven_versions(FORGE_METADATA) if item.startswith(prefix)
    ]
    try:
        promos = json.loads(
            http_get(FORGE_PROMOS, timeout=20).decode("utf-8")
        ).get("promos", {})
    except Exception:  # noqa: BLE001 - las promociones son opcionales
        promos = {}

    stable_version = promos.get(f"{mc_version}-recommended") or promos.get(
        f"{mc_version}-latest"
    )

    versions = []
    for full in sorted(
        full_versions, key=lambda item: _version_key(item[len(prefix) :]), reverse=True
    ):
        version = full[len(prefix) :]
        versions.append(
            {"version": version, "stable": version == stable_version}
        )
    return versions


def latest_forge(mc_version: str) -> str | None:
    versions = forge_versions(mc_version)
    for item in versions:
        if item["stable"]:
            return item["version"]
    return versions[0]["version"] if versions else None


def _neoforge_prefix(mc_version: str) -> str:
    # 1.21.1 -> 21.1 ; 26.3 -> 26.3
    return mc_version[2:] if mc_version.startswith("1.") else mc_version


def neoforge_versions(mc_version: str) -> list[dict]:
    prefix = _neoforge_prefix(mc_version)
    versions = [
        item
        for item in _maven_versions(NEOFORGE_METADATA)
        if item == prefix or item.startswith(f"{prefix}.")
    ]
    result = []
    for version in sorted(versions, key=_version_key, reverse=True):
        lowered = version.lower()
        result.append(
            {
                "version": version,
                "stable": "beta" not in lowered and "alpha" not in lowered,
            }
        )
    return result


def latest_neoforge(mc_version: str) -> str | None:
    versions = neoforge_versions(mc_version)
    for item in versions:
        if item["stable"]:
            return item["version"]
    return versions[0]["version"] if versions else None


def loader_versions(loader: str, mc_version: str) -> list[dict]:
    """Lista uniforme ``[{version, stable}]`` para cualquier loader."""
    if loader == "fabric":
        return [
            {
                "version": item.get("version"),
                "stable": bool(item.get("stable")),
            }
            for item in fabric_loader_versions(mc_version)
            if item.get("version")
        ]
    if loader == "forge":
        return forge_versions(mc_version)
    if loader == "neoforge":
        return neoforge_versions(mc_version)
    return []


def latest_loader(loader: str, mc_version: str) -> str | None:
    if loader == "fabric":
        return latest_fabric_loader(mc_version)
    if loader == "forge":
        return latest_forge(mc_version)
    if loader == "neoforge":
        return latest_neoforge(mc_version)
    return None


def ensure_version_files(
    app: AppPaths,
    resolved: ResolvedVersion,
    with_assets: bool = False,
    workers: int = 16,
    log: Log | None = None,
    on_progress: Progress | None = None,
    game_dir: Path | None = None,
) -> PreparedFiles:
    log = log or _noop
    paths = DataPaths(app.shared, resolved.id)
    base_paths = DataPaths(app.shared, resolved.base_id)

    classpath_artifacts, native_libs = collect_libraries(resolved.data, FEATURES)

    client = (resolved.data.get("downloads") or {}).get("client")
    if not client:
        raise RuntimeError("El JSON de versión no incluye downloads.client")

    tasks: list[tuple[str, Path, str | None, int | None]] = [
        (client["url"], base_paths.client_jar, client.get("sha1"), client.get("size"))
    ]

    for artifact in classpath_artifacts:
        url = artifact.get("url")
        destination = paths.libraries / artifact["path"]
        if not url:
            # Artefacto generado localmente por el instalador (Forge/NeoForge).
            if not destination.exists():
                raise RuntimeError(
                    "Falta un archivo generado por el instalador del loader: "
                    f"{destination}. Reinstala el loader."
                )
            continue
        tasks.append(
            (
                url,
                destination,
                artifact.get("sha1"),
                artifact.get("size"),
            )
        )

    for artifact, _lib in native_libs:
        url = artifact.get("url")
        if not url:
            raise RuntimeError(f"Nativo sin URL: {artifact.get('path')}")
        tasks.append(
            (
                url,
                paths.libraries / artifact["path"],
                artifact.get("sha1"),
                artifact.get("size"),
            )
        )

    logging_config: Path | None = None
    client_logging = (resolved.data.get("logging") or {}).get("client")
    if client_logging:
        file_info = client_logging["file"]
        logging_config = paths.log_configs / file_info["id"]
        tasks.append(
            (
                file_info["url"],
                logging_config,
                file_info.get("sha1"),
                file_info.get("size"),
            )
        )

    log(f"Descargando {len(tasks)} archivos de {resolved.id}...")
    download_many(
        tasks, workers=workers, label="archivos", on_progress=on_progress
    )

    log("Extrayendo nativos...")
    extract_natives(paths.natives, native_libs, paths.libraries)

    if with_assets:
        log("Descargando assets...")
        assets_root, asset_index = ensure_assets(
            resolved.data,
            paths,
            workers,
            skip=False,
            game_dir=game_dir or app.root,
            on_progress=on_progress,
        )
    else:
        assets_root, asset_index = ensure_assets(
            resolved.data,
            paths,
            workers,
            skip=True,
            game_dir=game_dir or app.root,
        )

    return PreparedFiles(
        classpath=classpath_artifacts,
        natives=native_libs,
        paths=paths,
        assets_root=assets_root,
        asset_index=asset_index,
        logging_config=logging_config,
    )


def install_vanilla(
    app: AppPaths,
    version_id: str,
    with_assets: bool = True,
    workers: int = 16,
    log: Log | None = None,
    on_progress: Progress | None = None,
) -> ResolvedVersion:
    data = fetch_vanilla(app, version_id)
    resolved = ResolvedVersion(
        id=version_id,
        base_id=version_id,
        data=data,
        json_path=DataPaths(app.shared, version_id).version_json,
    )
    ensure_version_files(app, resolved, with_assets, workers, log, on_progress)
    return resolved


def install_fabric(
    app: AppPaths,
    mc_version: str,
    loader_version: str | None = None,
    with_assets: bool = True,
    workers: int = 16,
    log: Log | None = None,
    on_progress: Progress | None = None,
) -> ResolvedVersion:
    log = log or _noop

    if not loader_version:
        loader_version = latest_fabric_loader(mc_version)
        if not loader_version:
            raise RuntimeError(f"Fabric no tiene versiones para Minecraft {mc_version}")

    log(f"Preparando Minecraft {mc_version}...")
    install_vanilla(
        app,
        mc_version,
        with_assets=False,
        workers=workers,
        log=log,
        on_progress=on_progress,
    )

    url = f"{FABRIC_META}/versions/loader/{mc_version}/{loader_version}/profile/json"
    profile = json.loads(http_get(url).decode("utf-8"))
    profile["id"] = profile.get("id") or f"fabric-loader-{loader_version}-{mc_version}"

    destination = DataPaths(app.shared, profile["id"]).version_json
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    log(f"Instalando Fabric {loader_version} para {mc_version}...")
    resolved = resolve_version(app, profile["id"])
    ensure_version_files(app, resolved, with_assets, workers, log, on_progress)
    return resolved


def _resolve_installer_java(
    java: str | None,
    *,
    mc_version: str | None = None,
    app: AppPaths | None = None,
    log: Log | None = None,
    on_progress=None,
) -> str:
    required = None
    if mc_version:
        try:
            parts = [int(p) for p in str(mc_version).split('.')[:3]]
            if len(parts) >= 2:
                minor = parts[1]
                patch = parts[2] if len(parts) > 2 else 0
                if minor >= 21 or (minor == 20 and patch >= 5):
                    required = 21
                elif minor >= 18:
                    required = 17
                elif minor == 17:
                    required = 16
                else:
                    required = 8
        except Exception:
            required = 17
    try:
        return resolve_java(
            java,
            required=required,
            component=None,
            app=app,
            log=log,
            on_progress=on_progress,
        )
    except SystemExit as exc:
        # ?ltimo intento: descargar runtime de Mojang si tenemos app.
        if app is not None:
            try:
                from .java_runtime import component_for_major, ensure_java_runtime
                component = component_for_major(required or 17)
                log = log or (lambda _: None)
                log(f"Descargando Java (runtime {component}) para el instalador...")
                return str(ensure_java_runtime(app, component, log=log, on_progress=on_progress))
            except Exception:
                pass
        raise RuntimeError(str(exc)) from exc


def _write_launcher_profiles(target: Path) -> None:
    path = target / "launcher_profiles.json"
    if not path.exists():
        path.write_text(
            '{"profiles":{},"settings":{},"version":3}', encoding="utf-8"
        )


def _run_installer(java: str, installer: Path, target: Path, log: Log) -> None:
    _write_launcher_profiles(target)
    log(f"Ejecutando {installer.name} (puede tardar varios minutos)...")

    process = subprocess.Popen(
        [java, "-jar", str(installer), "--installClient", str(target)],
        cwd=str(target),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if process.stdout is None:
        raise RuntimeError("No se pudo leer la salida del instalador")

    lines = 0
    for raw in process.stdout:
        line = raw.rstrip()
        if not line:
            continue
        lines += 1
        # Los instaladores imprimen miles de líneas "Patching ...".
        if line.lstrip().startswith("Patching "):
            if lines % 500 == 0:
                log(f"  ... {lines} líneas del instalador")
            continue
        log(line)

    code = process.wait()
    if code != 0:
        raise RuntimeError(
            f"El instalador {installer.name} terminó con código {code}"
        )
    log("Instalador completado.")


def _installer_outputs(
    app: AppPaths, loader: str, mc_version: str, loader_version: str
) -> list[Path]:
    """Archivos parcheados que solo genera el instalador (no están en Maven)."""
    if loader == "forge":
        return [
            app.libraries
            / maven_path(
                f"net.minecraftforge:forge:{mc_version}-{loader_version}:client"
            ),
            app.libraries
            / maven_path(
                f"net.minecraftforge:forge:{mc_version}-{loader_version}:shim"
            ),
        ]
    if loader == "neoforge":
        return [
            app.libraries
            / maven_path(
                f"net.neoforged:minecraft-client-patched:{loader_version}"
            )
        ]
    return []


def _install_through_installer(
    app: AppPaths,
    loader: str,
    mc_version: str,
    loader_version: str,
    installer_url: str,
    installer_stem: str,
    version_id: str,
    with_assets: bool,
    workers: int,
    log: Log,
    on_progress: Progress | None,
    java: str | None,
) -> ResolvedVersion:
    outputs = _installer_outputs(app, loader, mc_version, loader_version)
    version_json = DataPaths(app.shared, version_id).version_json

    if not version_json.exists() or any(not path.exists() for path in outputs):
        log(f"Descargando el instalador de {installer_stem}...")
        installer = app.installers / f"{installer_stem}-installer.jar"
        download(installer_url, installer)
        _run_installer(
            _resolve_installer_java(
                java,
                mc_version=mc_version,
                app=app,
                log=log,
                on_progress=on_progress,
            ),
            installer,
            app.shared,
            log,
        )
    else:
        log(f"{installer_stem} ya está instalado; verificando archivos...")

    resolved = resolve_version(app, version_id)
    ensure_version_files(app, resolved, with_assets, workers, log, on_progress)
    return resolved


def install_forge(
    app: AppPaths,
    mc_version: str,
    loader_version: str | None = None,
    with_assets: bool = True,
    workers: int = 16,
    log: Log | None = None,
    on_progress: Progress | None = None,
    java: str | None = None,
) -> ResolvedVersion:
    log = log or _noop

    if not loader_version:
        loader_version = latest_forge(mc_version)
        if not loader_version:
            raise RuntimeError(
                f"Forge no tiene versiones para Minecraft {mc_version}"
            )

    log(f"Preparando Minecraft {mc_version}...")
    install_vanilla(
        app,
        mc_version,
        with_assets=False,
        workers=workers,
        log=log,
        on_progress=on_progress,
    )

    full = f"{mc_version}-{loader_version}"
    return _install_through_installer(
        app,
        "forge",
        mc_version,
        loader_version,
        f"{FORGE_MAVEN}/net/minecraftforge/forge/{full}/forge-{full}-installer.jar",
        f"forge-{full}",
        f"{mc_version}-forge-{loader_version}",
        with_assets,
        workers,
        log,
        on_progress,
        java,
    )


def install_neoforge(
    app: AppPaths,
    mc_version: str,
    loader_version: str | None = None,
    with_assets: bool = True,
    workers: int = 16,
    log: Log | None = None,
    on_progress: Progress | None = None,
    java: str | None = None,
) -> ResolvedVersion:
    log = log or _noop

    if not loader_version:
        loader_version = latest_neoforge(mc_version)
        if not loader_version:
            raise RuntimeError(
                f"NeoForge no tiene versiones para Minecraft {mc_version}"
            )

    log(f"Preparando Minecraft {mc_version}...")
    install_vanilla(
        app,
        mc_version,
        with_assets=False,
        workers=workers,
        log=log,
        on_progress=on_progress,
    )

    return _install_through_installer(
        app,
        "neoforge",
        mc_version,
        loader_version,
        f"{NEOFORGE_MAVEN}/net/neoforged/neoforge/{loader_version}"
        f"/neoforge-{loader_version}-installer.jar",
        f"neoforge-{loader_version}",
        f"neoforge-{loader_version}",
        with_assets,
        workers,
        log,
        on_progress,
        java,
    )


def install_loader(
    app: AppPaths,
    mc_version: str,
    loader: str = "vanilla",
    loader_version: str | None = None,
    with_assets: bool = True,
    workers: int = 16,
    log: Log | None = None,
    on_progress: Progress | None = None,
    java: str | None = None,
) -> ResolvedVersion:
    if loader == "fabric":
        return install_fabric(
            app,
            mc_version,
            loader_version,
            with_assets,
            workers,
            log,
            on_progress,
        )
    if loader == "forge":
        return install_forge(
            app,
            mc_version,
            loader_version,
            with_assets,
            workers,
            log,
            on_progress,
            java,
        )
    if loader == "neoforge":
        return install_neoforge(
            app,
            mc_version,
            loader_version,
            with_assets,
            workers,
            log,
            on_progress,
            java,
        )
    return install_vanilla(
        app, mc_version, with_assets, workers, log, on_progress
    )

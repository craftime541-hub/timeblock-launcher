#!/usr/bin/env python3
"""TimeBlock Launcher: lanzador minimalista de Minecraft Java (modo offline).

Flujo:
    manifiesto -> JSON de versión -> descargas -> classpath/nativos -> java
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from mc.assets import ensure_assets
from mc.launch import (
    LAUNCHER_NAME,
    LAUNCHER_VERSION,
    build_command,
    check_java,
    make_classpath,
    resolve_java,
)
from mc.libraries import collect_libraries, extract_natives
from mc.manifest import MANIFEST_URL, fetch_json, resolve_version
from mc.net import download_many
from mc.paths import GamePaths


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Lanzador minimalista de Minecraft Java (offline)."
    )
    parser.add_argument(
        "--version",
        default="latest",
        help="'latest', 'latest-snapshot' o un ID concreto (ej. 1.21.4)",
    )
    parser.add_argument(
        "--username",
        default=os.environ.get("USERNAME") or "Player",
        help="Nombre de jugador para el modo offline",
    )
    parser.add_argument(
        "--dir",
        default="minecraft",
        help="Carpeta de datos del juego (por defecto ./minecraft)",
    )
    parser.add_argument("--memory", default="2G", help="Memoria máxima, ej. 2G o 4096M")
    parser.add_argument("--java", default=None, help="Ruta al ejecutable de Java")
    parser.add_argument(
        "--workers", type=int, default=16, help="Descargas en paralelo (por defecto 16)"
    )
    parser.add_argument(
        "--skip-assets",
        action="store_true",
        help="No descargar assets (el juego arranca sin sonidos/idiomas)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Resolver todo y mostrar el comando sin descargar ni lanzar",
    )
    parser.add_argument(
        "--download-only",
        action="store_true",
        help="Descargar y preparar todo, pero no lanzar el juego",
    )
    parser.add_argument(
        "--list", action="store_true", help="Listar las versiones disponibles"
    )
    return parser.parse_args()


def offline_uuid(name: str) -> str:
    """UUID v3 determinista, igual que usa Java para jugadores offline."""
    digest = bytearray(
        hashlib.md5(f"OfflinePlayer:{name}".encode("utf-8")).digest()
    )
    digest[6] = (digest[6] & 0x0F) | 0x30
    digest[8] = (digest[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(digest)))


def show_versions(manifest: dict) -> None:
    latest = manifest["latest"]
    print(
        f"Última release: {latest['release']} | "
        f"Último snapshot: {latest['snapshot']}"
    )
    for entry in manifest["versions"][:40]:
        print(f"  {entry['id']:<22} {entry.get('type', '?'):<10} {entry.get('releaseTime', '')}")
    if len(manifest["versions"]) > 40:
        print(f"  ... ({len(manifest['versions'])} versiones en total)")


def main() -> int:
    args = parse_args()
    print(f"{LAUNCHER_NAME} {LAUNCHER_VERSION}")

    manifest = fetch_json(MANIFEST_URL)
    if args.list:
        show_versions(manifest)
        return 0

    entry = resolve_version(manifest, args.version)
    version_id = entry["id"]
    print(f"Versión: {version_id} ({entry.get('type', '?')})")

    version = fetch_json(entry["url"])

    root = Path(args.dir).expanduser().resolve()
    paths = GamePaths(root, version_id)
    paths.version_dir.mkdir(parents=True, exist_ok=True)
    paths.version_json.write_text(
        json.dumps(version, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    game_dir = root
    game_dir.mkdir(parents=True, exist_ok=True)

    features = {
        "is_demo_user": False,
        "has_custom_resolution": False,
        "has_quick_plays_support": False,
        "is_quick_play_singleplayer": False,
        "is_quick_play_multiplayer": False,
        "is_quick_play_realms": False,
    }

    classpath_artifacts, native_libs = collect_libraries(version, features)
    print(
        f"Librerías: {len(classpath_artifacts)} de classpath, "
        f"{len(native_libs)} nativas"
    )

    tasks: list[tuple[str, Path, str | None, int | None]] = []
    client = (version.get("downloads") or {}).get("client")
    if not client:
        raise SystemExit("El JSON de versión no incluye downloads.client")

    tasks.append((client["url"], paths.client_jar, client.get("sha1"), client.get("size")))

    library_files: list[Path] = []
    for artifact in classpath_artifacts:
        destination = paths.libraries / artifact["path"]
        tasks.append(
            (artifact["url"], destination, artifact.get("sha1"), artifact.get("size"))
        )
        library_files.append(destination)

    for artifact, _lib in native_libs:
        destination = paths.libraries / artifact["path"]
        tasks.append(
            (artifact["url"], destination, artifact.get("sha1"), artifact.get("size"))
        )

    logging_config: Path | None = None
    client_logging = (version.get("logging") or {}).get("client")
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

    java = resolve_java(args.java)
    required_java = (version.get("javaVersion") or {}).get("majorVersion")
    check_java(java, required_java)
    print(f"Java: {java} (requiere {required_java or '?'})")

    if args.dry_run:
        print("Dry-run: no se descarga nada.")
        assets_root = paths.assets
        asset_index = (version.get("assetIndex") or {}).get("id", "legacy")
    else:
        print(f"Descargando {len(tasks)} archivos...")
        download_many(tasks, workers=args.workers, label="archivos")
        extract_natives(paths.natives, native_libs, paths.libraries)
        assets_root, asset_index = ensure_assets(
            version, paths, args.workers, args.skip_assets
        )

    classpath = make_classpath(paths.client_jar, library_files)
    player_uuid = offline_uuid(args.username)

    command, missing = build_command(
        java=java,
        version=version,
        version_id=version_id,
        paths=paths,
        game_dir=game_dir,
        username=args.username,
        player_uuid=player_uuid,
        access_token="0",
        memory=args.memory,
        classpath=classpath,
        assets_root=assets_root,
        asset_index=asset_index,
        logging_config=logging_config,
        features=features,
    )

    if missing:
        print(
            "  aviso: placeholders sin resolver: " + ", ".join(sorted(missing)),
            file=sys.stderr,
        )

    print("\nComando:")
    if os.name == "nt":
        print("  " + subprocess.list2cmdline(command))
    else:
        print("  " + " ".join(command))

    if args.dry_run:
        return 0

    if args.download_only:
        print("\nTodo descargado y preparado. No se lanza el juego (--download-only).")
        return 0

    print(f"\nLanzando Minecraft {version_id} como {args.username}...")
    try:
        process = subprocess.Popen(command, cwd=str(game_dir))
    except FileNotFoundError:
        raise SystemExit("No se pudo ejecutar Java.")
    return process.wait()


if __name__ == "__main__":
    raise SystemExit(main())

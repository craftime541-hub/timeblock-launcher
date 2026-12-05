"""Descarga y materialización de assets."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .net import download, download_many

RESOURCES_URL = "https://resources.download.minecraft.net"


def ensure_assets(
    version: dict,
    paths,
    workers: int,
    skip: bool = False,
    game_dir: Path | None = None,
    on_progress=None,
) -> tuple[Path, str]:
    """Garantiza los assets de la versión y devuelve (assets_root, asset_index)."""
    info = version.get("assetIndex")
    if not info:
        return paths.assets, "legacy"

    index_path = paths.asset_indexes / f"{info['id']}.json"
    download(info["url"], index_path, info.get("sha1"), info.get("size"))
    index = json.loads(index_path.read_text(encoding="utf-8"))

    if not skip:
        tasks = []
        for obj in index.get("objects", {}).values():
            digest = obj["hash"]
            tasks.append(
                (
                    f"{RESOURCES_URL}/{digest[:2]}/{digest}",
                    paths.asset_objects / digest[:2] / digest,
                    digest,
                    obj.get("size"),
                )
            )
        download_many(tasks, workers=workers, label="assets", on_progress=on_progress)

    assets_root = paths.assets

    if index.get("virtual"):
        virtual_root = paths.assets / "virtual" / info["id"]
        _materialize(index, paths.asset_objects, virtual_root, skip)
        assets_root = virtual_root
    elif index.get("map_to_resources"):
        target = (game_dir or paths.root) / "resources"
        _materialize(index, paths.asset_objects, target, skip)

    return assets_root, info["id"]


def _materialize(index: dict, objects_dir: Path, target_root: Path, skip: bool) -> None:
    """Recrea el árbol de assets que esperan las versiones antiguas."""
    if skip:
        return

    for name, obj in index.get("objects", {}).items():
        source = objects_dir / obj["hash"][:2] / obj["hash"]
        target = target_root / name
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

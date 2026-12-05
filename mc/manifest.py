"""Acceso al manifiesto oficial de versiones de Mojang."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .net import http_get

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
CACHE_NAME = "version_manifest_v2.json"


def fetch_json(url: str) -> Any:
    return json.loads(http_get(url).decode("utf-8"))


def manifest_cache_path(root: Path) -> Path:
    return Path(root) / CACHE_NAME


def load_manifest(root: Path, timeout: int = 30) -> tuple[dict, bool]:
    """Descarga el manifiesto y guarda una copia local.

    Devuelve ``(manifiesto, desde_cache)``. Si no hay conexión pero existe una
    copia anterior, se usa la caché para que la app siga siendo utilizable.
    """
    cache = manifest_cache_path(root)
    try:
        data = json.loads(http_get(MANIFEST_URL, timeout=timeout).decode("utf-8"))
    except Exception as network_error:  # noqa: BLE001
        try:
            cached = json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise network_error from None
        return cached, True

    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache.with_name(cache.name + ".tmp")
        temporary.write_text(
            json.dumps(data, ensure_ascii=False),
            encoding="utf-8",
        )
        temporary.replace(cache)
    except OSError:
        pass
    return data, False


def resolve_version(manifest: dict, spec: str) -> dict:
    """Convierte 'latest' / 'latest-snapshot' / un ID en una entrada del manifiesto."""
    spec = spec.strip()
    if spec in ("latest", "release", "latest-release"):
        spec = manifest["latest"]["release"]
    elif spec in ("latest-snapshot", "snapshot"):
        spec = manifest["latest"]["snapshot"]

    for entry in manifest["versions"]:
        if entry["id"] == spec:
            return entry

    examples = ", ".join(entry["id"] for entry in manifest["versions"][:8])
    raise SystemExit(f"Versión desconocida: {spec}. Ejemplos: {examples}")

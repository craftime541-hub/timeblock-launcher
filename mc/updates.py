"""Comprobación de actualizaciones del launcher.

Nivel 1 (seguro): consulta un manifiesto ``latest.json`` o la última release de
GitHub y avisa al usuario. No descarga ni ejecuta nada solo; el jugador decide
si abre la página de descarga.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from .branding import APP_VERSION, GITHUB_REPO, RELEASES_URL, UPDATE_MANIFEST_URL
from .net import USER_AGENT


class UpdateError(RuntimeError):
    """No se pudo consultar o interpretar la información de actualización."""


@dataclass
class UpdateInfo:
    version: str
    url: str = ""
    notes: str = ""
    sha256: str = ""
    mandatory: bool = False


def version_tuple(text: str) -> tuple[int, ...]:
    """Convierte ``v0.6.0`` o ``0.6.0-beta`` en ``(0, 6, 0)``."""
    match = re.match(r"(\d+(?:\.\d+)*)", (text or "").strip().lstrip("vV"))
    if not match:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(remote: str, current: str = APP_VERSION) -> bool:
    remote_t = version_tuple(remote)
    if not remote_t:
        return False
    current_t = version_tuple(current)
    length = max(len(remote_t), len(current_t))
    remote_t += (0,) * (length - len(remote_t))
    current_t += (0,) * (length - len(current_t))
    return remote_t > current_t


def _get_json(url: str, timeout: float = 8.0) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except (urllib.error.URLError, OSError) as exc:
        raise UpdateError(f"No se pudo consultar {url}: {exc}") from exc
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise UpdateError("El manifiesto de actualizaciones no es JSON válido.") from exc
    if not isinstance(data, dict):
        raise UpdateError("El manifiesto de actualizaciones tiene un formato inesperado.")
    return data


def _from_manifest(data: dict) -> UpdateInfo:
    return UpdateInfo(
        version=str(
            data.get("version") or data.get("tag") or data.get("tag_name") or ""
        ),
        url=str(
            data.get("url") or data.get("html_url") or data.get("download_url") or ""
        ),
        notes=str(data.get("notes") or data.get("body") or data.get("changelog") or ""),
        sha256=str(data.get("sha256") or ""),
        mandatory=bool(data.get("mandatory", False)),
    )


def _from_github(data: dict, *, timeout: float = 8.0) -> UpdateInfo:
    url = str(data.get("html_url") or "")
    manifest_asset_url = ""
    for asset in data.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").lower()
        asset_url = str(asset.get("browser_download_url") or "")
        if name == "latest.json" and asset_url:
            manifest_asset_url = asset_url
        if name.endswith(".zip") and asset_url:
            url = asset_url
    info = UpdateInfo(
        version=str(data.get("tag_name") or data.get("name") or ""),
        url=url,
        notes=str(data.get("body") or ""),
    )

    # Si la release incluye latest.json, úsalo para obtener sha256/notas.
    if manifest_asset_url:
        try:
            manifest = _get_json(manifest_asset_url, timeout)
        except Exception:
            manifest = None
        if isinstance(manifest, dict):
            if not info.sha256:
                info.sha256 = str(manifest.get("sha256") or "")
            if not info.notes:
                info.notes = str(
                    manifest.get("notes") or manifest.get("body") or ""
                )
            manifest_url = str(manifest.get("url") or "")
            if manifest_url:
                info.url = manifest_url
            manifest_version = str(manifest.get("version") or "")
            if manifest_version:
                info.version = manifest_version
    return info


def check_for_updates(
    current: str = APP_VERSION,
    *,
    manifest_url: str | None = None,
    repo: str | None = None,
    timeout: float = 8.0,
) -> UpdateInfo | None:
    """Devuelve la actualización disponible o ``None`` si ya está al día."""
    manifest_url = UPDATE_MANIFEST_URL if manifest_url is None else manifest_url
    repo = GITHUB_REPO if repo is None else repo

    if manifest_url:
        info = _from_manifest(_get_json(manifest_url, timeout))
    elif repo:
        api = f"https://api.github.com/repos/{repo}/releases/latest"
        info = _from_github(_get_json(api, timeout), timeout=timeout)
    else:
        return None

    if not info.url:
        if RELEASES_URL:
            info.url = RELEASES_URL
        elif repo:
            info.url = f"https://github.com/{repo}/releases"
    if not info.version:
        raise UpdateError("La actualización no indica una versión.")
    if not is_newer(info.version, current):
        return None
    return info

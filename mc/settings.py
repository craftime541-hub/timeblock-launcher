"""Preferencias del usuario guardadas junto a los datos del launcher."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .secrets import SecretError, protect_json, unprotect_json

DEFAULTS: dict[str, Any] = {
    "username": "",
    "memory": "4G",
    "java": "",
    "assets": True,
    "close_on_launch": False,
    "ms_client_id": "",
    "ms_account": None,
    "account_type": "offline",
    "geometry": None,
    "maximized": False,
    "check_updates": True,
    "update_skipped_version": "",
}


class UserSettings:
    """Pequeño almacén JSON para preferencias globales.

    Se guarda en la carpeta de datos para que una instalación portable
    (``TIMEBLOCK_HOME``) mantenga también sus ajustes.
    """

    def __init__(self, root: Path) -> None:
        self.path = Path(root) / "settings.json"
        self.data: dict[str, Any] = dict(DEFAULTS)
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded = None
        if isinstance(loaded, dict):
            if "ms_account" in loaded:
                try:
                    loaded["ms_account"] = unprotect_json(loaded["ms_account"])
                except SecretError:
                    loaded["ms_account"] = None
                    loaded["account_type"] = "offline"
            self.data.update(loaded)

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def update(self, **values: Any) -> None:
        self.data.update(values)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = dict(self.data)
        # El refresh token de Microsoft nunca se escribe en claro en Windows.
        if payload.get("ms_account") is not None:
            payload["ms_account"] = protect_json(payload["ms_account"])
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        temporary.replace(self.path)

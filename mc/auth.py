"""Identidad de jugador. Por ahora solo modo offline."""

from __future__ import annotations

import hashlib
import uuid


def offline_uuid(name: str) -> str:
    """UUID v3 determinista, igual que usa Java para jugadores offline."""
    digest = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode("utf-8")).digest())
    digest[6] = (digest[6] & 0x0F) | 0x30
    digest[8] = (digest[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(digest)))

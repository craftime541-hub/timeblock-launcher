"""Protección local de secretos.

En Windows usa DPAPI (``CryptProtectData``), de modo que el token solo puede
descifrarlo la misma cuenta de usuario en el mismo equipo. En otros sistemas no
hay equivalente nativo aquí: se guarda un envoltorio "plain" para no romper la
app, pero no debe considerarse cifrado fuerte.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
from typing import Any

_WRAPPER_VERSION = 1
_CRYPTPROTECT_UI_FORBIDDEN = 0x01


class SecretError(RuntimeError):
    """No se pudo proteger o recuperar un secreto local."""


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_uint32),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _blob(data: bytes) -> tuple[_DataBlob, Any]:
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(
        len(data),
        ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)),
    )
    return blob, buffer


def _protect_bytes(data: bytes) -> bytes:
    if os.name != "nt":
        raise SecretError("DPAPI solo está disponible en Windows.")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    input_blob, _keep = _blob(data)
    output_blob = _DataBlob()
    ok = crypt32.CryptProtectData(
        ctypes.byref(input_blob),
        None,
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(output_blob),
    )
    if not ok:
        raise SecretError(f"DPAPI no pudo cifrar: {ctypes.WinError()}")
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree(output_blob.pbData)


def _unprotect_bytes(data: bytes) -> bytes:
    if os.name != "nt":
        raise SecretError("DPAPI solo está disponible en Windows.")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    input_blob, _keep = _blob(data)
    output_blob = _DataBlob()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(input_blob),
        None,
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(output_blob),
    )
    if not ok:
        raise SecretError(f"DPAPI no pudo descifrar: {ctypes.WinError()}")
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree(output_blob.pbData)


def protect_json(value: Any) -> dict:
    """Devuelve un envoltorio listo para guardar en JSON."""
    raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
    if os.name == "nt":
        try:
            protected = _protect_bytes(raw)
        except SecretError:
            protected = None
        if protected is not None:
            return {
                "v": _WRAPPER_VERSION,
                "dpapi": base64.b64encode(protected).decode("ascii"),
            }
    return {"v": _WRAPPER_VERSION, "plain": value}


def unprotect_json(value: Any) -> Any:
    """Recupera el valor original; acepta también el formato antiguo plano."""
    if not isinstance(value, dict):
        return value
    if "dpapi" in value:
        try:
            raw = base64.b64decode(str(value["dpapi"]), validate=True)
            return json.loads(_unprotect_bytes(raw).decode("utf-8"))
        except (ValueError, SecretError) as exc:
            raise SecretError(f"No se pudo descifrar el secreto: {exc}") from exc
    if "plain" in value and "v" in value:
        return value["plain"]
    # Formato anterior: el diccionario se guardaba tal cual.
    return value

"""Autenticación Microsoft / Xbox Live / Minecraft Services (device code flow).

Requiere un client_id de Azure (aplicación pública, permiso XboxLive.signin).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

DEVICE_CODE_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode"
TOKEN_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
XBL_AUTH_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_AUTH_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC_LOGIN_URL = "https://api.minecraftservices.com/authentication/login_with_xbox"
MC_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"
SCOPE = "XboxLive.signin offline_access"

Log = Callable[[str], None]


def _noop(_: str) -> None:
    pass


class AuthError(RuntimeError):
    pass


@dataclass
class DeviceCode:
    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int
    message: str


@dataclass
class MinecraftAccount:
    username: str
    uuid: str
    access_token: str
    refresh_token: str
    expires_at: float
    xuid: str = ""
    client_id: str = ""

    @property
    def kind(self) -> str:
        return "microsoft"

    def to_dict(self) -> dict:
        return {
            "type": "microsoft",
            "username": self.username,
            "uuid": self.uuid,
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "xuid": self.xuid,
            "client_id": self.client_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MinecraftAccount":
        return cls(
            username=str(data.get("username") or ""),
            uuid=str(data.get("uuid") or ""),
            access_token=str(data.get("access_token") or ""),
            refresh_token=str(data.get("refresh_token") or ""),
            expires_at=float(data.get("expires_at") or 0),
            xuid=str(data.get("xuid") or ""),
            client_id=str(data.get("client_id") or ""),
        )


def _post_json(url: str, payload: dict, headers: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"error": "http_error", "error_description": body}
        parsed.setdefault("status_code", e.code)
        raise AuthError(
            f"{e.code}: {parsed.get('error_description') or parsed.get('error') or body}"
        ) from None


def _post_form(url: str, payload: dict) -> dict:
    data = urllib.parse.urlencode(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"error": "http_error", "error_description": body}
        if "error" in parsed:
            return parsed
        raise AuthError(body) from None


def _get_json(url: str, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, method="GET")
    req.add_header("Accept", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise AuthError(f"{e.code}: {body}") from None


def start_device_code(client_id: str) -> DeviceCode:
    if not client_id:
        raise AuthError(
            "Falta el client_id de Microsoft. Registra una app en Azure "
            "(Mobile/Desktop, permiso XboxLive.signin) y configúralo en Ajustes."
        )
    data = _post_form(DEVICE_CODE_URL, {"client_id": client_id, "scope": SCOPE})
    if "device_code" not in data:
        raise AuthError(data.get("error_description") or str(data))
    return DeviceCode(
        device_code=data["device_code"],
        user_code=data.get("user_code", ""),
        verification_uri=data.get("verification_uri") or data.get("verification_url") or "",
        expires_in=int(data.get("expires_in", 900)),
        interval=int(data.get("interval", 5)),
        message=data.get("message", ""),
    )


def poll_device_code(client_id: str, device: DeviceCode, log: Log | None = None, should_cancel=None) -> dict:
    log = log or _noop
    deadline = time.time() + device.expires_in
    interval = max(1, device.interval)
    while time.time() < deadline:
        if should_cancel and should_cancel():
            raise AuthError("Inicio de sesión cancelado.")
        time.sleep(interval)
        data = _post_form(
            TOKEN_URL,
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": client_id,
                "device_code": device.device_code,
            },
        )
        if "access_token" in data:
            return data
        err = data.get("error")
        if err == "authorization_pending":
            continue
        if err == "slow_down":
            interval += 5
            continue
        if err == "authorization_declined":
            raise AuthError("Inicio de sesión rechazado.")
        if err == "expired_token":
            raise AuthError("El código expiró. Intenta de nuevo.")
        if err:
            raise AuthError(data.get("error_description") or err)
    raise AuthError("El código expiró. Intenta de nuevo.")


def refresh_microsoft_token(client_id: str, refresh_token: str) -> dict:
    data = _post_form(
        TOKEN_URL,
        {
            "grant_type": "refresh_token",
            "client_id": client_id,
            "refresh_token": refresh_token,
            "scope": SCOPE,
        },
    )
    if "access_token" not in data:
        raise AuthError(
            data.get("error_description") or data.get("error") or "No se pudo refrescar el token."
        )
    return data


def _xbox_live_auth(ms_access_token: str) -> tuple[str, str]:
    payload = {
        "Properties": {
            "AuthMethod": "RPS",
            "SiteName": "user.auth.xboxlive.com",
            "RpsTicket": f"d={ms_access_token}",
        },
        "RelyingParty": "http://auth.xboxlive.com",
        "TokenType": "JWT",
    }
    data = _post_json(XBL_AUTH_URL, payload)
    token = data.get("Token")
    uhs = ((data.get("DisplayClaims") or {}).get("xui") or [{}])[0].get("uhs")
    if not token or not uhs:
        raise AuthError("Respuesta de Xbox Live incompleta.")
    return token, uhs


def _xsts_auth(xbl_token: str) -> tuple[str, str]:
    payload = {
        "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl_token]},
        "RelyingParty": "rp://api.minecraftservices.com/",
        "TokenType": "JWT",
    }
    try:
        data = _post_json(XSTS_AUTH_URL, payload)
    except AuthError as e:
        msg = str(e)
        if "2148916233" in msg:
            raise AuthError("Esta cuenta de Microsoft no tiene cuenta Xbox. Crea una en xbox.com primero.") from None
        if "2148916238" in msg:
            raise AuthError("Cuenta de menor de edad: necesita agregarse a una familia Xbox.") from None
        raise
    token = data.get("Token")
    uhs = ((data.get("DisplayClaims") or {}).get("xui") or [{}])[0].get("uhs")
    if not token or not uhs:
        raise AuthError("Respuesta de XSTS incompleta.")
    return token, uhs


def _minecraft_login(xsts_token: str, uhs: str) -> dict:
    return _post_json(MC_LOGIN_URL, {"identityToken": f"XBL3.0 x={uhs};{xsts_token}"})


def _minecraft_profile(mc_access_token: str) -> dict:
    return _get_json(MC_PROFILE_URL, {"Authorization": f"Bearer {mc_access_token}"})


def complete_login_from_ms_token(client_id: str, token_data: dict, log: Log | None = None) -> MinecraftAccount:
    log = log or _noop
    ms_access = token_data.get("access_token")
    ms_refresh = token_data.get("refresh_token") or ""
    if not ms_access:
        raise AuthError("Falta access_token de Microsoft.")

    log("Autenticando con Xbox Live...")
    xbl_token, uhs = _xbox_live_auth(ms_access)
    log("Autenticando con XSTS...")
    xsts_token, uhs2 = _xsts_auth(xbl_token)
    uhs = uhs2 or uhs
    log("Iniciando sesión en Minecraft Services...")
    mc = _minecraft_login(xsts_token, uhs)
    mc_access = mc.get("access_token")
    expires_in = int(mc.get("expires_in", 86400))
    if not mc_access:
        raise AuthError("Minecraft Services no devolvió access_token.")

    log("Obteniendo perfil de Minecraft...")
    profile = _minecraft_profile(mc_access)
    name = profile.get("name")
    mc_uuid = profile.get("id")
    if not name or not mc_uuid:
        raise AuthError(
            "No se encontró perfil de Minecraft para esta cuenta. "
            "Verifica que tenga Minecraft Java comprado y perfil creado."
        )

    return MinecraftAccount(
        username=name,
        uuid=mc_uuid,
        access_token=mc_access,
        refresh_token=ms_refresh,
        expires_at=time.time() + expires_in - 60,
        xuid=uhs,
        client_id=client_id,
    )


def login_with_device_code(client_id: str, log: Log | None = None, should_cancel=None) -> tuple[DeviceCode, MinecraftAccount]:
    log = log or _noop
    device = start_device_code(client_id)
    log(device.message or f"Ve a {device.verification_uri} y escribe el código: {device.user_code}")
    token_data = poll_device_code(client_id, device, log=log, should_cancel=should_cancel)
    account = complete_login_from_ms_token(client_id, token_data, log=log)
    return device, account


def refresh_account(account: MinecraftAccount, log: Log | None = None) -> MinecraftAccount:
    log = log or _noop
    if not account.refresh_token:
        raise AuthError("La cuenta no tiene refresh_token. Inicia sesión de nuevo.")
    if not account.client_id:
        raise AuthError("La cuenta no tiene client_id configurado.")
    log("Refrescando sesión de Microsoft...")
    token_data = refresh_microsoft_token(account.client_id, account.refresh_token)
    if not token_data.get("refresh_token"):
        token_data["refresh_token"] = account.refresh_token
    return complete_login_from_ms_token(account.client_id, token_data, log=log)


def ensure_fresh_account(account: MinecraftAccount, log: Log | None = None) -> MinecraftAccount:
    if account.access_token and time.time() < account.expires_at - 300:
        return account
    return refresh_account(account, log=log)

"""Ayudas para el multijugador LAN: firewall de Windows, IP y puertos.

El multijugador local falla casi siempre por tres motivos que el launcher sí
puede arreglar o detectar:

- el firewall de Windows no deja recibir conexiones al ``java.exe`` del juego,
- la red activa está marcada como "Pública" (bloquea el tráfico local),
- se usa una IP o un puerto equivocados al conectar.

Este módulo expone comprobaciones y arreglos (con permiso de administrador)
para esos casos.
"""

from __future__ import annotations

import os
import socket
import subprocess
import tempfile
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

FIREWALL_RULE_NAME = "TimeBlock Launcher (Minecraft LAN)"


def local_ipv4() -> str | None:
    """IP local que se usa para salir a la red (no envía tráfico real)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            address = sock.getsockname()[0]
    except OSError:
        return None
    if not address or address.startswith("127."):
        return None
    return address


def _powershell(script: str, timeout: int = 45) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        creationflags=CREATE_NO_WINDOW,
        timeout=timeout,
    )


def _firewall_registry_status(java_exe: Path) -> str | None:
    """Estado del firewall leído del registro de Windows (muy rápido).

    Devuelve ``ok``/``missing``/``blocked`` o ``None`` si no se pudo leer.
    Las reglas se guardan como cadenas ``v2.x|Action=Allow|Dir=In|App=...``.
    """
    try:
        import winreg
    except ImportError:  # pragma: no cover - solo Windows
        return None
    target = str(Path(java_exe)).replace("/", "\\").lower()
    key_path = (
        r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters"
        r"\FirewallPolicy\FirewallRules"
    )
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path)
    except OSError:
        return None
    allow = False
    blocked = False
    try:
        count = winreg.QueryInfoKey(key)[1]
        for index in range(count):
            try:
                _, raw, _ = winreg.EnumValue(key, index)
            except OSError:
                continue
            text = str(raw)
            if "|App=" not in text:
                continue
            values: dict[str, str] = {}
            profiles: set[str] = set()
            for chunk in text.split("|"):
                name, sep, value = chunk.partition("=")
                if not sep:
                    continue
                name = name.strip().lower()
                value = value.strip()
                if name == "profile":
                    profiles.add(value.lower())
                else:
                    values[name] = value
            app = values.get("app", "").strip('"').replace("/", "\\").lower()
            if app != target:
                continue
            if values.get("active", "true").lower() == "false":
                continue
            if values.get("dir", "").lower() not in {"in", "inbound"}:
                continue
            if profiles and not profiles & {"private", "any", "*"}:
                continue
            action = values.get("action", "").lower()
            if action == "block":
                blocked = True
            elif action == "allow":
                allow = True
    finally:
        try:
            winreg.CloseKey(key)
        except OSError:
            pass
    if blocked:
        return "blocked"
    if allow:
        return "ok"
    return "missing"


def firewall_status(java_exe: str | Path) -> str:
    """Estado del firewall para ese java: ``ok``/``missing``/``blocked``/``unknown``.

    Forge/NeoForge/vanilla usan el ``java.exe`` del runtime; si no tiene una
    regla de entrada permitida (o tiene una de bloqueo) nadie puede entrar a un
    mundo abierto al LAN.
    """
    fast = _firewall_registry_status(Path(java_exe))
    if fast is not None:
        return fast

    program = str(Path(java_exe)).replace("'", "''")
    script = (
        f"$p = '{program}'; "
        "$rules = Get-NetFirewallApplicationFilter -Program $p "
        "-ErrorAction SilentlyContinue | ForEach-Object { $_ | Get-NetFirewallRule }; "
        "$in = $rules | Where-Object { $_.Enabled -eq 'True' "
        "-and $_.Direction -eq 'Inbound' }; "
        "$block = $in | Where-Object { $_.Action -eq 'Block' }; "
        "$allow = $in | Where-Object { $_.Action -eq 'Allow' -and "
        "($_.Profile -eq 'Any' -or $_.Profile -match 'Private|Domain') }; "
        "if ($block) { 'blocked' } elseif ($allow) { 'ok' } else { 'missing' }"
    )
    try:
        result = _powershell(script)
    except Exception:  # noqa: BLE001
        return "unknown"
    lines = [line.strip().lower() for line in (result.stdout or "").splitlines()]
    text = lines[-1] if lines else ""
    return text if text in {"ok", "missing", "blocked"} else "unknown"


def _run_elevated_script(script: str) -> bool:
    """Ejecuta un script de PowerShell pidiendo permiso de administrador (UAC)."""
    if os.name != "nt":
        return False
    try:
        tmp = Path(tempfile.gettempdir()) / f"timeblock-lan-{os.getpid()}.ps1"
        tmp.write_text(
            "$ErrorActionPreference = 'Stop'\n"
            + script
            + "\nRemove-Item -LiteralPath $PSCommandPath -Force "
            "-ErrorAction SilentlyContinue\n",
            encoding="utf-8-sig",
        )
        launcher = (
            "Start-Process -FilePath powershell -Verb RunAs -Wait "
            f"-ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"{tmp}\"'"
        )
        result = _powershell(launcher, timeout=120)
        return result.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def allow_firewall(java_exe: str | Path) -> bool:
    """Permite el java indicado en el firewall (borra reglas de bloqueo).

    Requiere confirmar el aviso de administrador de Windows. Devuelve True si
    al terminar el estado es correcto.
    """
    if os.name != "nt":
        return False
    program = str(Path(java_exe)).replace("'", "''")
    script = (
        f"$p = '{program}'\n"
        "Get-NetFirewallApplicationFilter -Program $p -ErrorAction SilentlyContinue | "
        "ForEach-Object { $_ | Get-NetFirewallRule } | "
        "Where-Object { $_.Direction -eq 'Inbound' } | "
        "Remove-NetFirewallRule -ErrorAction SilentlyContinue\n"
        f"New-NetFirewallRule -DisplayName '{FIREWALL_RULE_NAME}' "
        "-Direction Inbound -Program $p -Action Allow -Profile Private "
        "-Enabled True | Out-Null\n"
    )
    _run_elevated_script(script)
    return firewall_status(java_exe) == "ok"


def network_is_public() -> bool | None:
    """True si la red conectada está marcada como Pública; None si no se sabe."""
    try:
        result = _powershell(
            "(Get-NetConnectionProfile | Where-Object { "
            "$_.IPv4Connectivity -ne 'Disconnected' } | "
            "Select-Object -ExpandProperty NetworkCategory) -join ','"
        )
    except Exception:  # noqa: BLE001
        return None
    categories = [
        item.strip().lower()
        for item in (result.stdout or "").split(",")
        if item.strip()
    ]
    if not categories:
        return None
    return any(category == "public" for category in categories)


def snapshot(java_exe: str | None = None) -> dict:
    """IP, estado del firewall y de la red (una sola llamada a PowerShell)."""
    data: dict = {"ip": local_ipv4(), "firewall": "unknown", "public": None}
    parts: list[str] = []
    if java_exe:
        fast = _firewall_registry_status(Path(java_exe))
        if fast is not None:
            data["firewall"] = fast
        else:
            program = str(Path(java_exe)).replace("'", "''")
            parts.append(
                f"$p = '{program}'; "
                "$rules = Get-NetFirewallApplicationFilter -Program $p "
                "-ErrorAction SilentlyContinue | "
                "ForEach-Object { $_ | Get-NetFirewallRule }; "
                "$in = $rules | Where-Object { $_.Enabled -eq 'True' "
                "-and $_.Direction -eq 'Inbound' }; "
                "$block = $in | Where-Object { $_.Action -eq 'Block' }; "
                "$allow = $in | Where-Object { $_.Action -eq 'Allow' -and "
                "($_.Profile -eq 'Any' -or $_.Profile -match 'Private|Domain') }; "
                "if ($block) { 'FW=blocked' } "
                "elseif ($allow) { 'FW=ok' } else { 'FW=missing' }"
            )
    parts.append(
        "$profiles = @(Get-NetConnectionProfile | Where-Object { "
        "$_.IPv4Connectivity -ne 'Disconnected' }); "
        "if (-not $profiles.Count) { 'NET=unknown' } "
        "elseif ($profiles | Where-Object { "
        "$_.NetworkCategory -eq 'Public' }) { 'NET=public' } "
        "else { 'NET=private' }"
    )
    try:
        result = _powershell("\n".join(parts))
    except Exception:  # noqa: BLE001
        return data
    for raw_line in (result.stdout or "").splitlines():
        line = raw_line.strip().lower()
        if line.startswith("fw="):
            value = line[3:].strip()
            if value in {"ok", "missing", "blocked"}:
                data["firewall"] = value
        elif line.startswith("net="):
            value = line[4:].strip()
            if value in {"public", "private"}:
                data["public"] = value == "public"
    return data


def make_network_private() -> bool:
    """Marca como Privada la red activa (requiere permiso de administrador)."""
    if os.name != "nt":
        return False
    script = (
        "Get-NetConnectionProfile | "
        "Where-Object { $_.NetworkCategory -eq 'Public' } | "
        "Set-NetConnectionProfile -NetworkCategory Private\n"
    )
    _run_elevated_script(script)
    return network_is_public() is False


def listening_ports(pid: int) -> list[int]:
    """Puertos TCP en escucha del proceso dado (para el mundo abierto al LAN)."""
    try:
        result = _powershell(
            f"Get-NetTCPConnection -OwningProcess {int(pid)} -State Listen "
            "-ErrorAction SilentlyContinue | "
            "Select-Object -ExpandProperty LocalPort"
        )
    except Exception:  # noqa: BLE001
        return []
    ports = sorted(
        {
            int(line.strip())
            for line in (result.stdout or "").splitlines()
            if line.strip().isdigit()
        }
    )
    return [port for port in ports if 0 < port < 65536]


def test_connection(host: str, port: int, timeout: float = 3.0) -> tuple[bool, str]:
    """Prueba TCP contra un mundo/servidor; devuelve ``(ok, mensaje)``."""
    host = (host or "").strip()
    if not host:
        return False, "Escribe la IP del otro equipo."
    try:
        port = int(port)
    except (TypeError, ValueError):
        return False, "El puerto no es un número válido."
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, f"Conexión correcta con {host}:{port}."
    except socket.timeout:
        return False, (
            "Tiempo de espera agotado: el firewall del otro equipo o el router "
            "está bloqueando, o el mundo no está abierto al LAN."
        )
    except ConnectionRefusedError:
        return False, (
            "Conexión rechazada: la IP responde pero ese puerto no está abierto "
            "(puerto equivocado o el mundo está cerrado)."
        )
    except socket.gaierror:
        return False, "La IP no es válida."
    except OSError as exc:
        return False, f"No se pudo conectar: {exc}"

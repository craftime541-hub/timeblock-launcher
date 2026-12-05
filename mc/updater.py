"""Descarga y aplica actualizaciones del launcher (Windows, modo carpeta).

Flujo:
1. Descarga el ZIP a un archivo temporal.
2. Verifica SHA-256.
3. Extrae a una carpeta temporal.
4. Genera un script .cmd que espera a que el proceso salga, copia los archivos
   nuevos sobre la carpeta de la app y relanza el ejecutable.

Solo soporta instalaciones empaquetadas (PyInstaller onedir). En modo código
fuente se debe actualizar con git/pip.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Callable

from .net import USER_AGENT

Log = Callable[[str], None]
Progress = Callable[[int, int], None]


class UpdateInstallError(RuntimeError):
    pass


def _noop_log(_: str) -> None:
    pass


def _noop_progress(_done: int, _total: int) -> None:
    pass


def is_frozen_app() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_install_dir() -> Path:
    if not is_frozen_app():
        raise UpdateInstallError(
            "La autoactualización solo funciona en la versión instalada (.exe)."
        )
    return Path(sys.executable).resolve().parent


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_update(
    url: str,
    *,
    expected_sha256: str = "",
    log: Log | None = None,
    on_progress: Progress | None = None,
) -> Path:
    """Descarga el ZIP de actualización y verifica su hash."""
    log = log or _noop_log
    on_progress = on_progress or _noop_progress

    if not (url or "").startswith(("https://", "http://")):
        raise UpdateInstallError("La URL de actualización no es válida.")

    expected = (expected_sha256 or "").strip().lower()
    if len(expected) != 64:
        raise UpdateInstallError(
            "La actualización no trae SHA-256. Por seguridad, descárgala manualmente."
        )

    temp_dir = Path(tempfile.mkdtemp(prefix="timeblock-update-"))
    target = temp_dir / "update.zip"
    part = target.with_suffix(".zip.part")

    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    log(f"Descargando actualización: {url}")
    with urllib.request.urlopen(request, timeout=60) as response:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        on_progress(done, total)
        with part.open("wb") as handle:
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                on_progress(done, total)
    part.replace(target)

    log("Verificando SHA-256...")
    actual = _sha256(target)
    if actual.lower() != expected:
        try:
            target.unlink()
        except OSError:
            pass
        raise UpdateInstallError(
            "El archivo descargado no coincide con el SHA-256 esperado. "
            "No se instaló por seguridad."
        )
    log("Verificación correcta.")
    return target


def _safe_extract(zip_path: Path, dest: Path) -> None:
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if not name or name.endswith("/"):
                continue
            target = (dest / name).resolve()
            if target != dest and dest not in target.parents:
                raise UpdateInstallError(
                    f"El ZIP contiene una ruta no segura: {info.filename!r}"
                )
        archive.extractall(dest)


def stage_update(zip_path: Path, *, log: Log | None = None) -> Path:
    """Extrae el ZIP y devuelve la carpeta con los archivos nuevos."""
    log = log or _noop_log
    zip_path = Path(zip_path)
    staging = zip_path.parent / "staged"
    if staging.exists():
        import shutil

        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    log("Extrayendo actualización...")
    _safe_extract(zip_path, staging)

    # El zip puede traer los archivos en la raíz o dentro de una sola carpeta.
    entries = [p for p in staging.iterdir()]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return staging


def launch_updater(staged_dir: Path, *, log: Log | None = None) -> None:
    """Lanza un script que reemplaza la app instalada y la reinicia."""
    log = log or _noop_log
    install_dir = app_install_dir()
    exe_name = Path(sys.executable).name
    staged_dir = Path(staged_dir).resolve()
    install_dir = install_dir.resolve()

    if not staged_dir.is_dir():
        raise UpdateInstallError("No se encontró la carpeta preparada de la actualización.")
    if not (staged_dir / exe_name).exists():
        # Busca cualquier .exe como fallback.
        exes = list(staged_dir.glob("*.exe"))
        if exes:
            exe_name = exes[0].name
        else:
            raise UpdateInstallError(
                "La actualización no contiene el ejecutable del launcher."
            )

    pid = os.getpid()
    script = staged_dir.parent / "apply_update.cmd"
    # Robocopy: /E copia subcarpetas, /R:2 /W:1 reintentos cortos.
    # Código de salida < 8 es éxito en robocopy.
    script_content = "\r\n".join(
        [
            "@echo off",
            "setlocal enableextensions",
            f"set \"PID={pid}\"",
            f"set \"SRC={staged_dir}\"",
            f"set \"DST={install_dir}\"",
            f"set \"EXE={exe_name}\"",
            "echo Actualizando TimeBlock Launcher...",
            ":waitloop",
            "tasklist /FI \"PID eq %PID%\" | findstr /I \"%PID%\" >nul",
            "if not errorlevel 1 (",
            "  timeout /t 1 /nobreak >nul",
            "  goto waitloop",
            ")",
            "timeout /t 1 /nobreak >nul",
            "robocopy \"%SRC%\" \"%DST%\" /E /R:2 /W:1 /NFL /NDL /NJH /NJS /NP >nul",
            "if %ERRORLEVEL% GEQ 8 (",
            "  echo No se pudo copiar la actualizacion.",
            "  pause",
            "  exit /b 1",
            ")",
            "start \"\" \"%DST%\\%EXE%\"",
            "start \"\" /b cmd /c \"timeout /t 2 /nobreak >nul & rd /s /q \"%SRC%\\..\"\"",
            "exit /b 0",
            "",
        ]
    )
    script.write_text(script_content, encoding="utf-8")
    log("Aplicando actualización y reiniciando...")
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
    subprocess.Popen(
        ["cmd.exe", "/c", str(script)],
        cwd=str(script.parent),
        creationflags=creationflags,
        close_fds=True,
    )

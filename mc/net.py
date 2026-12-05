"""Descargas HTTP con verificación SHA-1 y reintentos."""

from __future__ import annotations

import hashlib
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .branding import APP_NAME, APP_VERSION

USER_AGENT = f"{APP_NAME}/{APP_VERSION} (launcher educativo)"


def http_get(url: str, timeout: int = 60) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def sha1_file(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(
    url: str,
    dest: Path,
    sha1: str | None = None,
    size: int | None = None,
    retries: int = 3,
) -> bool:
    """Descarga ``url`` en ``dest``. Devuelve True si descargó, False si ya existía."""
    dest = Path(dest)

    if dest.exists():
        if sha1:
            if sha1_file(dest) == sha1:
                return False
        elif size:
            if dest.stat().st_size == size:
                return False
        else:
            return False

    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + ".part")
    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=60) as response, temp.open(
                "wb"
            ) as out:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)

            if sha1 and sha1_file(temp) != sha1:
                raise ValueError("SHA-1 no coincide")
            if size and temp.stat().st_size != size:
                raise ValueError("tamaño no coincide")

            os.replace(temp, dest)
            return True
        except Exception as exc:  # noqa: BLE001 - queremos reintentar cualquier fallo
            last_error = exc
            temp.unlink(missing_ok=True)
            if attempt < retries:
                time.sleep(min(2**attempt, 10))

    raise RuntimeError(f"No se pudo descargar {url}: {last_error}")


def download_many(tasks, workers: int = 16, label: str = "", on_progress=None) -> None:
    """Descarga en paralelo una lista de ``(url, dest, sha1, size)``.

    Deduplica por destino para evitar que dos hilos escriban el mismo archivo.
    ``on_progress(done, total)`` permite conectar una barra de progreso.
    """
    unique: dict[str, tuple[str, Path, str | None, int | None]] = {}
    for url, dest, sha1, size in tasks:
        dest = Path(dest)
        key = os.path.normcase(str(dest.resolve()))
        unique[key] = (url, dest, sha1, size)

    pending = list(unique.values())
    if not pending:
        return

    total = len(pending)
    done = 0
    failures: list[tuple[tuple[str, Path], Exception]] = []

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(download, url, dest, sha1, size): (url, dest)
            for url, dest, sha1, size in pending
        }
        for future in as_completed(futures):
            done += 1
            try:
                future.result()
            except Exception as exc:  # noqa: BLE001
                failures.append((futures[future], exc))
            if on_progress:
                on_progress(done, total)
            elif label and (done % 250 == 0 or done == total):
                print(f"  {label}: {done}/{total}")

    if failures:
        for (url, _dest), exc in failures[:5]:
            print(f"  ! {url}: {exc}", file=sys.stderr)
        raise RuntimeError(f"{len(failures)} descarga(s) fallaron")

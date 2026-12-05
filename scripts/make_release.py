#!/usr/bin/env python3
r"""Genera el paquete de release y el ``latest.json`` de TimeBlock Launcher.

Uso:
    .\.venv\Scripts\python scripts\make_release.py --repo tu-usuario/timeblock-launcher

Requiere haber compilado antes con ``build.bat`` o PyInstaller.
El ZIP se crea en ``dist/`` y el manifiesto queda en ``dist/latest.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mc.branding import APP_NAME, APP_VERSION  # noqa: E402

DIST = ROOT / "dist"
APP_DIR = DIST / "TimeBlockLauncher"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_zip() -> Path:
    if not APP_DIR.is_dir():
        raise SystemExit(
            f"No existe {APP_DIR}. Compila primero con build.bat o PyInstaller."
        )
    target = DIST / f"TimeBlockLauncher-{APP_VERSION}-win64.zip"
    if target.exists():
        target.unlink()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(APP_DIR.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(APP_DIR))
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        required=True,
        help="Repositorio GitHub con formato usuario/repositorio",
    )
    parser.add_argument(
        "--notes",
        default="Primera versión estable de TimeBlock Launcher.",
        help="Notas de la release",
    )
    parser.add_argument(
        "--mandatory",
        action="store_true",
        help="Marcar la actualización como obligatoria",
    )
    args = parser.parse_args()

    repo = args.repo.strip().strip("/")
    if "/" not in repo:
        raise SystemExit("--repo debe ser usuario/repositorio")

    zip_path = build_zip()
    digest = _sha256(zip_path)
    tag = f"v{APP_VERSION}"
    url = (
        f"https://github.com/{repo}/releases/download/{tag}/"
        f"{zip_path.name}"
    )
    manifest = {
        "version": APP_VERSION,
        "url": url,
        "notes": args.notes,
        "sha256": digest,
        "mandatory": bool(args.mandatory),
    }

    manifest_path = DIST / "latest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    notes_path = ROOT / "RELEASE_NOTES.md"
    if notes_path.exists():
        notes = notes_path.read_text(encoding="utf-8")
        if "PENDIENTE" in notes:
            notes_path.write_text(
                notes.replace("PENDIENTE", digest),
                encoding="utf-8",
            )

    print(f"{APP_NAME} {APP_VERSION}")
    print(f"ZIP:      {zip_path} ({zip_path.stat().st_size / 1024 / 1024:.1f} MB)")
    print(f"SHA256:   {digest}")
    print(f"Manifest: {manifest_path}")
    print()
    print("Siguiente paso (con GitHub CLI autenticado):")
    print(f'  gh release create {tag} "{zip_path}" --title "{APP_NAME} {APP_VERSION}" --notes-file RELEASE_NOTES.md')
    print("Sube también dist/latest.json o configura UPDATE_MANIFEST_URL.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Cliente de la API de Modrinth para buscar e instalar mods.

Usa ``https://api.modrinth.com/v2`` con una user agent identificable. Las
operaciones de descarga escriben el jar en la carpeta ``mods`` de la
instancia.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

MODRACK_API = "https://api.modrinth.com/v2"
USER_AGENT = "TimeBlockLauncher/1.0.0 (+https://github.com/)"
TIMEOUT = 30

# Dependencias que no son mods descargables de Modrinth.
_SYSTEM_DEPS = {
    "minecraft",
    "java",
    "forge",
    "neoforge",
    "fabricloader",
    "quiltloader",
    "optifine",
    "rift",
    "liteloader",
}


class ModrinthError(RuntimeError):
    """Error de red o respuesta inesperada de la API de Modrinth."""


@dataclass
class ModProject:
    id: str
    slug: str
    title: str
    description: str = ""
    author: str = ""
    downloads: int = 0
    icon_url: str = ""
    versions_count: int = 0
    loaders: list[str] = field(default_factory=list)
    game_versions: list[str] = field(default_factory=list)


@dataclass
class ModVersion:
    version_id: str
    project_id: str
    slug: str
    version_number: str
    game_versions: list[str] = field(default_factory=list)
    loaders: list[str] = field(default_factory=list)
    files: list[dict] = field(default_factory=list)
    title: str = ""
    icon_url: str = ""
    description: str = ""

    @property
    def file(self) -> dict | None:
        return self.files[0] if self.files else None

    def compatible_with(self, game_version: str, loader: str) -> bool:
        # Coincidencia exacta: "1.21.1" no debe matchear "1.21.11".
        target = game_version.strip().lower()
        if target not in {version.strip().lower() for version in self.game_versions}:
            return False
        accepted = set(_accepted_loaders(loader))
        return bool(accepted & {name.lower() for name in self.loaders})


def _get(path: str, params: dict | None = None) -> dict:
    query = urllib.parse.urlencode(params or {})
    url = f"{MODRACK_API}{path}?{query}" if query else f"{MODRACK_API}{path}"
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ModrinthError(f"No se pudo contactar con Modrinth: {exc}") from exc


def _sort_key(version: ModVersion) -> tuple:
    numbers: list[int] = []
    for part in re.split(r"[.-]", version.version_number):
        numbers.append(int(part) if part.isdigit() else 0)
    return (tuple(numbers), version.version_id)


def _project_from_hit(hit: dict) -> ModProject | None:
    project = hit.get("project") or hit
    if not project.get("id"):
        return None
    authors = hit.get("authors") or [project.get("author") or {}]
    return ModProject(
        id=project["id"],
        slug=project.get("slug") or "",
        title=project.get("title") or "",
        description=project.get("description") or "",
        author=(authors[0] or {}).get("username") or project.get("author") or "",
        downloads=int(project.get("downloads") or hit.get("downloads") or 0),
        icon_url=project.get("icon_url") or "",
        versions_count=len(project.get("versions") or []),
        loaders=list(project.get("loaders") or []),
        game_versions=list(project.get("game_versions") or []),
    )


def _accepted_loaders(loader: str) -> list[str]:
    """Loaders aceptados para una instancia.

    Quilt puede ejecutar la mayoría de mods de Fabric, así que en búsquedas de
    Quilt también aceptamos versiones publicadas como ``fabric``.
    """
    name = (loader or "").strip().lower()
    if name == "quilt":
        return ["quilt", "fabric"]
    return [name] if name else []


def _pick_best_version(
    versions: list[ModVersion], game_version: str, loader: str
) -> ModVersion | None:
    """Elige la versión más reciente compatible con el juego/loader."""
    compatible = [
        version
        for version in versions
        if version.file and version.compatible_with(game_version, loader)
    ]
    if not compatible:
        return None
    return sorted(compatible, key=_sort_key, reverse=True)[0]


def _hit_version(hit: dict) -> ModVersion | None:
    version_id = hit.get("latest_version")
    if not version_id:
        return None
    version = _get(f"/version/{version_id}")
    if not version.get("id") or not version.get("project_id"):
        return None
    files = version.get("files") or []
    if not files:
        return None
    return ModVersion(
        version_id=version["id"],
        project_id=version["project_id"],
        slug=version.get("slug") or hit.get("slug") or "",
        version_number=version.get("version_number") or "",
        game_versions=list(version.get("game_versions") or []),
        loaders=list(version.get("loaders") or []),
        files=list(files),
        title=hit.get("title") or hit.get("slug") or "",
        icon_url=hit.get("icon_url") or "",
        description=hit.get("description") or "",
    )


def _version_from_hit(
    hit: dict, game_version: str, loader: str
) -> ModVersion | None:
    """Resuelve una versión instalable compatible con el juego/loader.

    No se usa ``latest_version`` del hit porque puede apuntar a otra
    combinación de Minecraft/loader (p. ej. la build de Fabric más nueva
    cuando el usuario busca para Forge 1.20.1). En su lugar se pide al API la
    lista de versiones ya filtrada por juego y loader.
    """
    project_id = str(
        hit.get("project_id") or hit.get("id") or hit.get("slug") or ""
    ).strip()
    if not project_id:
        return None
    try:
        versions = get_project_versions(
            project_id,
            loaders=_accepted_loaders(loader),
            game_versions=[game_version],
        )
    except ModrinthError:
        return None
    version = _pick_best_version(versions, game_version, loader)
    if version is None:
        return None
    version.title = hit.get("title") or hit.get("slug") or version.title
    version.icon_url = hit.get("icon_url") or version.icon_url
    version.description = hit.get("description") or version.description
    if not version.slug:
        version.slug = str(hit.get("slug") or project_id)
    return version


def search_mods(
    query: str, game_version: str, loader: str, limit: int = 20
) -> list[ModVersion]:
    """Busca mods compatibles con la versión y loader indicados."""
    loaders = _accepted_loaders(loader)
    facets = [
        ["project_type:mod"],
        [f"versions:{game_version}"],
        [f"categories:{name}" for name in loaders] or [f"categories:{loader}"],
    ]
    data = _get(
        "/search",
        {"query": query, "limit": str(limit), "facets": json.dumps(facets)},
    )
    results: list[ModVersion] = []
    seen: set[str] = set()
    for hit in data.get("hits") or []:
        version = _version_from_hit(hit, game_version, loader)
        if version is None:
            continue
        if version.project_id in seen:
            continue
        seen.add(version.project_id)
        results.append(version)
    return results


def get_mod(slug: str) -> ModProject | None:
    try:
        data = _get(f"/project/{slug}")
    except ModrinthError:
        return None
    if not data.get("id"):
        return None
    authors = data.get("authors") or [{}]
    return ModProject(
        id=data["id"],
        slug=data.get("slug") or slug,
        title=data.get("title") or slug,
        description=data.get("description") or "",
        author=(authors[0] or {}).get("username") or "",
        downloads=int(data.get("downloads") or 0),
        icon_url=data.get("icon_url") or "",
        versions_count=len(data.get("versions") or []),
        loaders=list(data.get("loaders") or []),
        game_versions=list(data.get("game_versions") or []),
    )


def get_project_versions(
    project_id: str,
    *,
    loaders: list[str] | None = None,
    game_versions: list[str] | None = None,
) -> list[ModVersion]:
    """Versiones publicadas de un proyecto de Modrinth (con filtros opcionales)."""
    params = {}
    if loaders:
        params["loaders"] = json.dumps(loaders)
    if game_versions:
        params["game_versions"] = json.dumps(game_versions)

    if params:
        data = _get(f"/project/{project_id}/version", params)
        versions_raw = data if isinstance(data, list) else []
        slug = project_id
    else:
        project = _get(f"/project/{project_id}")
        versions_raw = []
        for version_id in list(project.get("versions") or []):
            try:
                versions_raw.append(_get(f"/version/{version_id}"))
            except ModrinthError:
                continue
        slug = project.get("slug") or project_id

    versions: list[ModVersion] = []
    for version in versions_raw:
        if not isinstance(version, dict):
            continue
        files = version.get("files") or []
        versions.append(
            ModVersion(
                version_id=version.get("id") or "",
                project_id=project_id,
                slug=version.get("slug") or slug,
                version_number=version.get("version_number") or "",
                game_versions=list(version.get("game_versions") or []),
                loaders=list(version.get("loaders") or []),
                files=list(files),
            )
        )
    return versions


def _fetch_url(url: str, destination: Path) -> None:
    """Descarga ``url`` a ``destination``."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=180) as response:
        destination.write_bytes(response.read())


def _safe_rel(raw) -> str | None:
    """Ruta relativa segura dentro de la instancia (sin ``..`` ni absoluta)."""
    rel = str(raw or "").replace("\\", "/").strip()
    if not rel or rel.startswith("/") or rel.endswith("/"):
        return None
    parts = [part for part in rel.split("/") if part not in ("", ".")]
    if not parts or ".." in parts or ":" in parts[0]:
        return None
    return "/".join(parts)


def _install_mrpack(
    version: ModVersion, mods_dir: Path, log=None
) -> Path | None:
    """Instala un ``.mrpack`` de Modrinth dentro de la instancia.

    OptiFine (y otros packs) se publican como paquete: se descargan los
    archivos que lista ``modrinth.index.json`` (solo los de cliente) dentro de
    la instancia y se aplican los ``overrides/`` encima. Devuelve el primer
    jar instalado o ``None``.
    """
    import tempfile
    import zipfile

    game_dir = mods_dir.parent
    url = str((version.file or {}).get("url") or "")
    if not url:
        return None

    installed: Path | None = None
    with tempfile.TemporaryDirectory(prefix="mrpack-") as tmp:
        pack_path = Path(tmp) / "pack.mrpack"
        _fetch_url(url, pack_path)
        with zipfile.ZipFile(pack_path) as pack:
            try:
                index = json.loads(
                    pack.read("modrinth.index.json").decode("utf-8")
                )
            except (KeyError, UnicodeDecodeError, ValueError) as exc:
                raise ModrinthError(
                    "El paquete .mrpack no trae un modrinth.index.json válido."
                ) from exc

            entries = [
                entry
                for entry in index.get("files") or []
                if isinstance(entry, dict)
                and (entry.get("env") or {}).get("client") != "unsupported"
            ]
            if log:
                log(
                    f"Descargando el paquete OptiFine "
                    f"({len(entries)} archivos)…"
                )
            for entry in entries:
                rel = _safe_rel(entry.get("path"))
                if rel is None:
                    continue
                links = [
                    str(link)
                    for link in entry.get("downloads") or []
                    if str(link).startswith("http")
                ]
                if not links:
                    continue
                dest = game_dir / rel
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    _fetch_url(links[0], dest)
                except Exception as exc:  # noqa: BLE001
                    raise ModrinthError(
                        f"No se pudo descargar {rel}: {exc}"
                    ) from exc
                expected = (entry.get("hashes") or {}).get("sha1")
                if expected:
                    digest = hashlib.sha1(dest.read_bytes()).hexdigest()
                    if digest != str(expected).lower():
                        raise ModrinthError(
                            f"El archivo {rel} llegó dañado (hash distinto)."
                        )
                if (
                    installed is None
                    and rel.startswith("mods/")
                    and rel.endswith(".jar")
                ):
                    installed = dest

            for name in pack.namelist():
                if not name.startswith("overrides/"):
                    continue
                rel = _safe_rel(name[len("overrides/") :])
                if rel is None:
                    continue
                dest = game_dir / rel
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with pack.open(name) as src, dest.open("wb") as out:
                        shutil.copyfileobj(src, out)
                except OSError:
                    continue

    if installed is None:
        raise ModrinthError(
            "El paquete de OptiFine no incluye mods para esta instancia."
        )
    return installed


def install_optifine(
    loader: str, game_version: str, mods_dir: Path, log=None
) -> tuple[str, Path] | None:
    """Instala OptiFine para el loader indicado dentro de la instancia.

    En Modrinth, OptiFine para Fabric/NeoForge se publica como paquete
    ``.mrpack`` (no como jar suelto): si la versión trae un jar se instala
    ese; si trae un paquete se instala el paquete. Devuelve
    ``(slug, ruta)`` o ``None`` si no hay una versión compatible.
    """
    slug = f"optifine-for-{loader}"
    project = get_mod(slug)
    if project is None:
        return None
    versions = [
        version
        for version in get_project_versions(
            project.id,
            loaders=[loader],
            game_versions=[game_version],
        )
        if version.compatible_with(game_version, loader)
    ]
    if not versions:
        return None
    ordered = sorted(versions, key=_sort_key, reverse=True)

    # 1) Preferir un jar suelto (comportamiento clásico).
    for version in ordered:
        jars = [
            item
            for item in version.files
            if str(item.get("filename") or "").lower().endswith(".jar")
        ]
        if not jars:
            continue
        version.files = jars
        return (project.slug, install_version(version, mods_dir))

    # 2) Paquete .mrpack (así se publica OptiFine en Modrinth).
    last_error: Exception | None = None
    for version in ordered:
        mrpacks = [
            item
            for item in version.files
            if str(item.get("filename") or "").lower().endswith(".mrpack")
        ]
        if not mrpacks:
            continue
        version.files = mrpacks
        try:
            path = _install_mrpack(version, mods_dir, log=log)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
        if path is not None:
            return (project.slug, path)
    if last_error is not None:
        raise ModrinthError(str(last_error))
    return None


def download_file(version_id: str, project_id: str, destination: Path) -> Path:
    version = _get(f"/version/{version_id}")
    files = version.get("files") or []
    if not files:
        raise ModrinthError("La versión no tiene archivos")
    chosen = files[0]
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        chosen.get("url") or "", headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        destination.write_bytes(response.read())
    return destination


def install_version(version: ModVersion, mods_dir: Path) -> Path:
    """Descarga la versión seleccionada y la copia en ``mods_dir``."""
    if not version.file:
        raise ModrinthError("No se encontró el archivo de la versión")
    filename = version.file.get("filename") or f"{version.slug}-{version.version_number}.jar"
    destination = mods_dir / filename
    path = download_file(version.version_id, version.project_id, destination)
    if not path.exists():
        raise ModrinthError(f"No se descargó el mod {version.slug}")
    return path


def jar_conflicts_with_minecraft(jar_path: Path) -> bool:
    """True si el jar terminará con clases dentro de paquetes ``net.minecraft.*``.

    Forge/NeoForge cargan los mods como módulos JPMS junto al módulo
    ``minecraft``: si un mod también exporta un paquete de Minecraft el juego
    muere antes de arrancar con
    ``ResolutionException: Modules minecraft and <mod> export package ...``
    (por ejemplo CustomSkinLoader 15.x en Minecraft 1.20.1). Fabric/Quilt no
    usan módulos JPMS, así que ahí no aplica.

    Se comprueban tres orígenes posibles:

    1. clases ``net/minecraft/*`` dentro del propio jar,
    2. lo mismo en los jars anidados (jar-jar),
    3. ``mapping.xml``: cuando una clase propia del mod se remapea a una ruta
       de Minecraft, el mod la libera en esa ruta al instalarse (así aparece
       ``net/minecraft/client/renderer/IImageBuffer.class`` en CustomSkinLoader).
    """
    import io
    import xml.etree.ElementTree as ET
    import zipfile

    def has_vanilla_class(names) -> bool:
        return any(
            name.startswith("net/minecraft/") and name.endswith(".class")
            for name in names
        )

    def mapping_moves_to_vanilla(data: bytes, class_paths: set[str]) -> bool:
        try:
            root = ET.fromstring(data.decode("utf-8", "replace"))
        except ET.ParseError:
            return False
        for entry in root.findall("class"):
            name = (entry.get("name") or "").strip()
            if not name or name.startswith("net/minecraft/"):
                continue
            if f"{name}.class" not in class_paths:
                continue
            for mapped in entry.findall("name"):
                target = (mapped.text or "").strip()
                if target.startswith("net/minecraft/"):
                    return True
        return False

    try:
        with zipfile.ZipFile(jar_path) as archive:
            names = archive.namelist()
            if has_vanilla_class(names):
                return True
            class_paths = {n for n in names if n.endswith(".class")}
            xmls: list[bytes] = [
                archive.read(n)
                for n in names
                if n.endswith(".xml") and "mapping" in n
            ]
            nested_archives = []
            for name in names:
                if not (
                    name.startswith("META-INF/jar-jar/") and name.endswith(".jar")
                ):
                    continue
                try:
                    nested_archives.append(
                        zipfile.ZipFile(io.BytesIO(archive.read(name)))
                    )
                except Exception:  # noqa: BLE001
                    continue
            for nested in nested_archives:
                with nested:
                    nested_names = nested.namelist()
                    if has_vanilla_class(nested_names):
                        return True
                    class_paths.update(
                        n for n in nested_names if n.endswith(".class")
                    )
                    xmls.extend(
                        nested.read(n)
                        for n in nested_names
                        if n.endswith(".xml") and "mapping" in n
                    )
            for data in xmls:
                if mapping_moves_to_vanilla(data, class_paths):
                    return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _load_mod_metadata(jar_path: Path) -> dict | None:
    """Lee fabric.mod.json / mods.toml dentro de un jar."""
    import zipfile

    try:
        with zipfile.ZipFile(jar_path) as archive:
            for name in ("fabric.mod.json", "META-INF/mods.toml", "mcmod.info"):
                if name in archive.namelist():
                    with archive.open(name) as fh:
                        data = json.loads(fh.read().decode("utf-8"))
                    return data
    except Exception:  # noqa: BLE001
        return None
    return None


def _dependency_ids_from_metadata(meta: dict) -> set[str]:
    deps: set[str] = set()

    def add(value) -> None:
        if value:
            deps.add(str(value).lower())

    # fabric.mod.json: "depends": {"fabric-api": "*"} (dict) o lista de dicts
    depends = meta.get("depends")
    if isinstance(depends, dict):
        for dep_id in depends:
            add(dep_id)
    elif isinstance(depends, list):
        for dep in depends:
            add(dep.get("id") if isinstance(dep, dict) else dep)

    # Forge mods.toml: [[dependencies]] modId=...
    # mcmod.info antiguo: "dependencies": ["modid", ...]
    for dep in meta.get("dependencies") or []:
        if isinstance(dep, dict):
            add(dep.get("modId") or dep.get("modid") or dep.get("id"))
        else:
            add(dep)

    # mcmod.info antiguo: "dependencies": ["modid", ...]
    return deps


def scan_installed_mods(mods_dir: Path) -> list[dict]:
    """Escanea los mods instalados y devuelve sus metadatos básicos."""
    installed: list[dict] = []
    if not mods_dir.exists():
        return installed
    for jar in mods_dir.glob("*.jar"):
        meta = _load_mod_metadata(jar)
        if not meta:
            continue
        mod_id = (meta.get("id") or meta.get("modId") or jar.stem).lower()
        name = meta.get("name") or jar.stem
        deps = _dependency_ids_from_metadata(meta)
        installed.append({"id": mod_id, "name": name, "path": jar, "deps": deps})
    return installed


def find_missing_dependencies(mods_dir: Path) -> list[dict]:
    """Devuelve las dependencias requeridas que no están instaladas."""
    installed = scan_installed_mods(mods_dir)
    present = {m["id"] for m in installed}
    missing: set[str] = set()
    for mod in installed:
        for dep in mod["deps"]:
            if dep in present or dep in _SYSTEM_DEPS:
                continue
            missing.add(dep)
    return sorted(missing)


def install_missing_dependencies(
    mods_dir: Path, missing: list[str], game_version: str, loader: str
) -> tuple[list[Path], list[str]]:
    """Instala dependencias faltantes desde Modrinth.

    Devuelve ``(descargadas, no_encontradas)``.
    """
    installed_paths: list[Path] = []
    not_found: list[str] = []
    installed = {m["id"] for m in scan_installed_mods(mods_dir)}
    for dep_id in missing:
        if dep_id in installed:
            continue
        try:
            project = get_mod(dep_id)
            if project is None:
                not_found.append(dep_id)
                continue
            versions = [
                v
                for v in get_project_versions(project.id)
                if v.compatible_with(game_version, loader)
            ]
            if not versions:
                not_found.append(dep_id)
                continue
            version = sorted(versions, key=_sort_key, reverse=True)[0]
            jars = [f for f in version.files if str(f.get("filename") or "").lower().endswith(".jar")]
            if not jars:
                not_found.append(dep_id)
                continue
            version.files = jars
            path = install_version(version, mods_dir)
            installed_paths.append(path)
            installed.add(dep_id)
        except Exception:  # noqa: BLE001
            not_found.append(dep_id)
    return installed_paths, not_found

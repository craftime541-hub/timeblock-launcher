"""Construcción del comando Java y arranque del juego."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

from .branding import APP_NAME, APP_VERSION
from .rules import allowed

LAUNCHER_NAME = APP_NAME
LAUNCHER_VERSION = APP_VERSION

DEFAULT_JVM_ARGS = [
    "-Djava.library.path=${natives_directory}",
    "-Dminecraft.launcher.brand=${launcher_name}",
    "-Dminecraft.launcher.version=${launcher_version}",
    "-cp",
    "${classpath}",
]

PLACEHOLDER_RE = re.compile(r"\$\{([^}]+)\}")


def flatten_arguments(items: list, features: dict[str, bool]) -> list[str]:
    """Expande la lista mixta de cadenas y objetos con ``rules``."""
    result: list[str] = []
    for item in items:
        if isinstance(item, str):
            result.append(item)
        elif isinstance(item, dict):
            if allowed(item.get("rules"), features):
                value = item.get("value")
                if isinstance(value, str):
                    result.append(value)
                elif isinstance(value, list):
                    result.extend(value)
    return result


def make_classpath(
    client_jar: Path | None, library_files: list[Path]
) -> str:
    """Une librerías y, si hace falta, el jar base del cliente.

    ``client_jar`` puede ser ``None`` cuando el propio loader ya aporta un
    cliente parcheado. El jar base de Mojang se llama ``26.3.jar`` y no puede
    convertirse en módulo Java (``Invalid module name``), así que Forge y
    NeoForge fallan si se cuela en su classpath modular.
    """
    separator = ";" if os.name == "nt" else ":"
    seen: set[str] = set()
    entries: list[str] = []

    paths = [*library_files]
    if client_jar is not None:
        paths.append(client_jar)

    for path in paths:
        path = Path(path)
        key = os.path.normcase(str(path))
        if key in seen:
            continue
        seen.add(key)
        entries.append(str(path))

    return separator.join(entries)


def _java_executable(directory: Path) -> Path:
    return directory / ("java.exe" if os.name == "nt" else "java")


def _java_executables() -> list[Path]:
    """Busca JDKs instalados en los sitios habituales del sistema."""
    found: list[Path] = []
    seen: set[str] = set()

    def add(path: Path) -> None:
        try:
            if not path.exists():
                return
            key = str(path).lower()
            if key in seen:
                return
            seen.add(key)
            found.append(path)
        except OSError:
            pass

    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        add(_java_executable(Path(java_home) / "bin"))
    which = shutil.which("java")
    if which:
        add(Path(which))

    user_root = Path(os.path.expandvars("~/AppData/Local/Programs/Eclipse Adoptium"))
    roots = [
        Path("C:/Program Files/Eclipse Adoptium"),
        Path("C:/Program Files/Java"),
        Path("C:/Program Files (x86)/Java"),
        Path("/opt/java"),
        Path("/usr/lib/jvm"),
        user_root,
    ]
    for root in roots:
        try:
            if not root.is_dir():
                continue
            for child in sorted(root.iterdir()):
                if child.is_dir() and child.name.lower().startswith("jdk"):
                    add(_java_executable(child / "bin"))
        except OSError:
            continue
    return found


def list_java_installations() -> list[dict]:
    """Devuelve Javas detectados con versión mayor y ruta."""
    items: list[dict] = []
    for path in _java_executables():
        major = java_major(str(path))
        label = f"Java {major}" if major else "Java (versión desconocida)"
        items.append({"path": str(path), "major": major, "label": label})
    return items


def recommended_java_major(mc_version: str) -> int | None:
    """Heurística rápida para la versión de Java recomendada por MC."""
    # MC 1.20.5+ (y 26.x snapshots/new scheme) -> Java 21
    # MC 1.17-1.20.4 -> Java 17
    # MC 1.16.x y anteriores -> Java 8
    try:
        parts = mc_version.split(".")
        if len(parts) >= 2 and parts[0] == "1":
            minor = int(parts[1])
            patch = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
            if minor >= 21:
                return 21
            if minor == 20 and patch >= 5:
                return 21
            if minor >= 17:
                return 17
            return 8
        # New versioning like 26.3 => Java 25+ (Mojang runtime provides it); prefer 25
        year = int(parts[0])
        if year >= 26:
            return 25
    except Exception:
        return None
    return None


def resolve_java(
    spec: str | None,
    required: int | None = None,
    *,
    component: str | None = None,
    app=None,
    log: Callable[[str], None] | None = None,
    on_progress=None,
) -> str:
    """Resuelve el ejecutable de Java para el juego.

    Prioridad: ruta explícita > JDK local con major exacto > runtime de Mojang
    (descargado automáticamente) > JDK local compatible más cercano > cualquier
    Java disponible.
    """
    if spec:
        path = Path(spec).expanduser()
        if path.is_dir():
            candidate = _java_executable(path / "bin")
            path = candidate if candidate.exists() else _java_executable(path)
        if not path.exists():
            raise SystemExit(f"No se encontró Java en: {path}")
        return str(path)

    candidates = _java_executables()

    if required is None:
        java_home = os.environ.get("JAVA_HOME")
        if java_home:
            candidate = _java_executable(Path(java_home) / "bin")
            if candidate.exists():
                return str(candidate)
        found = shutil.which("java")
        if found:
            return found
        # Sin required pero sin Java local: intentar runtime por defecto no aplica.
        if component and app is not None:
            try:
                from .java_runtime import ensure_java_runtime

                return str(ensure_java_runtime(app, component, log=log, on_progress=on_progress))
            except Exception:
                pass
        raise SystemExit(
            "No se encontró 'java' en PATH. Instala un JDK o usa --java <ruta>."
        )

    # 1) Exact major local
    for candidate in candidates:
        major = java_major(str(candidate))
        if major == required:
            return str(candidate)

    # 2) Runtime Mojang automático (mejor compatibilidad para versiones viejas)
    if component and app is not None:
        try:
            from .java_runtime import ensure_java_runtime

            return str(ensure_java_runtime(app, component, log=log, on_progress=on_progress))
        except Exception as exc:  # noqa: BLE001
            if log:
                log(f"No se pudo descargar el runtime Java '{component}': {exc}")

    # 3) Local compatible más cercano >= required
    suitable: list[tuple[int, str, Path]] = []
    for candidate in candidates:
        major = java_major(str(candidate))
        if major is not None and major >= required:
            suitable.append((major, str(candidate), candidate))
    if suitable:
        suitable.sort(key=lambda item: (item[0], item[1]))
        return str(suitable[0][2])

    # 4) Cualquier Java local
    if candidates:
        return str(candidates[0])

    raise SystemExit(
        f"No se encontró un JDK compatible con Java {required}+. "
        "Instala un JDK adecuado o usa --java <ruta>."
    )


_JAVA_MAJOR_CACHE: dict[str, int | None] = {}


def cached_java_major(java: str) -> int | None:
    """Versión ya detectada (sin lanzar un proceso) o ``None``."""
    return _JAVA_MAJOR_CACHE.get(str(java))


def java_major(java: str) -> int | None:
    key = str(java)
    if key in _JAVA_MAJOR_CACHE:
        return _JAVA_MAJOR_CACHE[key]
    try:
        result = subprocess.run(
            [java, "-version"], capture_output=True, text=True, timeout=5
        )
    except Exception:  # noqa: BLE001
        _JAVA_MAJOR_CACHE[key] = None
        return None

    output = (result.stderr or "") + (result.stdout or "")
    match = re.search(r'version "(\d+)(?:\.(\d+))?', output)
    if not match:
        _JAVA_MAJOR_CACHE[key] = None
        return None

    major = int(match.group(1))
    if major == 1 and match.group(2):
        major = int(match.group(2))
    _JAVA_MAJOR_CACHE[key] = major
    return major


def check_java(java: str, required: int | None) -> None:
    major = java_major(java)
    if major is None:
        print("  aviso: no se pudo detectar la versión de Java", file=sys.stderr)
        return
    if required and major < required:
        raise SystemExit(
            f"Esta versión requiere Java {required}+ y el Java detectado es {major}."
        )
    if required and major > required:
        print(
            f"  aviso: esta versión pide Java {required}, pero se usará Java {major}; "
            "si falla, instala un JDK {0} y configúralo en la instancia.".format(required),
            file=sys.stderr,
        )


def build_command(
    *,
    java: str,
    version: dict,
    version_id: str,
    paths,
    game_dir: Path,
    username: str,
    player_uuid: str,
    access_token: str,
    memory: str,
    classpath: str,
    assets_root: Path,
    asset_index: str,
    logging_config: Path | None,
    features: dict[str, bool],
    user_type: str = "legacy",
    xuid: str = "0",
) -> tuple[list[str], set[str]]:
    arguments = version.get("arguments")
    if arguments:
        jvm_args = flatten_arguments(arguments.get("jvm", []), features)
        game_args = flatten_arguments(arguments.get("game", []), features)
    else:
        jvm_args = list(DEFAULT_JVM_ARGS)
        game_args = version.get("minecraftArguments", "").split()

    if logging_config:
        client_logging = (version.get("logging") or {}).get("client") or {}
        argument = client_logging.get(
            "argument", "-Dlog4j.configurationFile=${path}"
        )
        jvm_args.append(argument.replace("${path}", str(logging_config)))

    separator = ";" if os.name == "nt" else ":"
    values = {
        "natives_directory": str(paths.natives),
        "launcher_name": LAUNCHER_NAME,
        "launcher_version": LAUNCHER_VERSION,
        "classpath": classpath,
        "classpath_separator": separator,
        "library_directory": str(paths.libraries),
        "auth_player_name": username,
        "version_name": version_id,
        "game_directory": str(game_dir),
        "assets_root": str(assets_root),
        "game_assets": str(assets_root),
        "assets_index_name": asset_index,
        "auth_uuid": player_uuid,
        "auth_access_token": access_token,
        "auth_session": f"token:{access_token}:{player_uuid}",
        "clientid": "0",
        "auth_xuid": xuid,
        "user_type": user_type,
        "version_type": version.get("type", "release"),
        "user_properties": "{}",
        "resolution_width": "854",
        "resolution_height": "480",
    }

    missing: set[str] = set()

    def substitute(argument: str) -> str:
        def replace(match: re.Match) -> str:
            key = match.group(1)
            if key in values:
                return values[key]
            missing.add(key)
            return match.group(0)

        return PLACEHOLDER_RE.sub(replace, argument)

    jvm_args = [substitute(argument) for argument in jvm_args]
    game_args = [substitute(argument) for argument in game_args]

    command = [
        java,
        f"-Xmx{memory}",
        *jvm_args,
        version["mainClass"],
        *game_args,
    ]
    return command, missing

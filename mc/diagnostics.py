"""Diagnóstico básico de cierres y crashes de Minecraft.

Lee ``logs/latest.log`` y el reporte de crash más reciente para dar pistas
comprensibles al jugador en lugar de solo un código de salida.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MAX_READ = 500_000


@dataclass
class Finding:
    title: str
    detail: str
    fix: str = ""


def _tail(path: Path, limit: int = MAX_READ) -> str:
    try:
        size = path.stat().st_size
        with path.open("rb") as handle:
            if size > limit:
                handle.seek(size - limit)
            return handle.read().decode("utf-8", "replace")
    except OSError:
        return ""


def latest_crash_report(game_dir: Path) -> Path | None:
    reports = game_dir / "crash-reports"
    if not reports.is_dir():
        return None
    candidates = [p for p in reports.glob("*.txt") if p.is_file()]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _gather(instance) -> tuple[str, list[Path]]:
    sources: list[Path] = []
    chunks: list[str] = []
    latest = instance.logs_dir / "latest.log"
    if latest.exists():
        sources.append(latest)
        chunks.append(_tail(latest))
    # Salida cruda del proceso (stdout+stderr) capturada por el launcher:
    # muchos fallos de arranque (p. ej. módulos JPMS) solo van a stderr.
    raw = getattr(instance, "base_dir", None)
    if raw is not None:
        game_output = Path(raw) / "last-game.log"
        if game_output.exists():
            sources.append(game_output)
            chunks.append(_tail(game_output))
    crash = latest_crash_report(instance.game_dir)
    if crash is not None:
        sources.append(crash)
        chunks.append(_tail(crash))
    return "\n".join(chunks), sources


def analyze(instance) -> tuple[list[Finding], list[Path]]:
    """Devuelve hallazgos y los archivos revisados."""
    text, sources = _gather(instance)
    if not text.strip():
        return [], sources

    findings: list[Finding] = []
    seen: set[str] = set()

    def add(title: str, detail: str, fix: str = "") -> None:
        if title in seen:
            return
        seen.add(title)
        findings.append(Finding(title, detail, fix))

    if re.search(
        r"ResolutionException|export package .* to module|Modules minecraft and",
        text,
    ):
        add(
            "Mod con clases de Minecraft (conflicto de módulos)",
            "Un mod incluye clases de Minecraft y Forge/NeoForge cargan los "
            "mods como módulos JPMS: el juego muere antes de arrancar.",
            "TimeBlock Launcher reemplaza solo las versiones que rompen el "
            "arranque (p. ej. CustomSkinLoader). Si sigue pasando, actualiza "
            "o quita el último mod instalado desde Gestión de mods.",
        )

    if re.search(r"UnsupportedClassVersionError|class file version \d+", text):
        add(
            "Versión de Java incorrecta",
            "Minecraft o un mod se compiló para una versión de Java más nueva "
            "que la que está usando el launcher.",
            "Instala el Java recomendado para esta versión de Minecraft "
            "(Ajustes → Java → Detectar) o deja el Java automático.",
        )

    if re.search(r"OutOfMemoryError|Java heap space", text):
        add(
            "Memoria insuficiente",
            "La JVM se quedó sin memoria mientras cargaba el juego o los mods.",
            "Sube la memoria de la instancia (por ejemplo 4G u 8G) y evita "
            "mods muy pesados a la vez.",
        )

    if re.search(
        r"Missing or unsupported mandatory dependencies|"
        r"requires .* which is missing|Incompatible mod set",
        text,
        re.IGNORECASE,
    ):
        add(
            "Faltan dependencias de mods",
            "Algún mod necesita otro mod (o una versión distinta) que no está "
            "instalado.",
            "Abre Gestión de mods y deja que TimeBlock Launcher instale las "
            "dependencias faltantes, o desactiva el mod que las pide.",
        )

    if re.search(r"Duplicate mods|duplicate mod|already installed", text, re.IGNORECASE):
        add(
            "Mods duplicados",
            "Hay dos archivos del mismo mod en la carpeta mods.",
            "Elimina la versión duplicada desde Gestión de mods y vuelve a "
            "intentarlo.",
        )

    if re.search(r"java\.lang\.NoSuchMethodError|NoClassDefFoundError", text):
        add(
            "Mods incompatibles",
            "Un mod llama a código que no existe en esta versión de Minecraft "
            "o del loader.",
            "Revisa que todos los mods sean para la misma versión de Minecraft "
            "y del loader; quita el mod que aparece en el error.",
        )

    if re.search(r"Mixin apply failed|MixinTransformerError|mixin.*failed", text, re.IGNORECASE):
        add(
            "Conflicto de Mixins",
            "Dos mods están modificando la misma parte del juego.",
            "Prueba quitando el último mod instalado o revisa el nombre del "
            "mod que aparece junto al error de Mixin.",
        )

    if re.search(
        r"GLFW error|Pixel format not accelerated|Failed to create window|"
        r"OpenGL.*not supported|LWJGL.*(error|failed)",
        text,
        re.IGNORECASE,
    ):
        add(
            "Problema de gráficos",
            "El juego no pudo crear la ventana o inicializar OpenGL.",
            "Actualiza los drivers de tu tarjeta gráfica y evita forzar "
            "OpenGL por software. En equipos con gráficos integrados, prueba "
            "bajar los ajustes gráficos.",
        )

    if re.search(r"The game crashed whilst|Description: ", text):
        match = re.search(r"Description: ([^\n\r]+)", text)
        detail = (
            match.group(1).strip()
            if match
            else "Minecraft generó un reporte de crash."
        )
        add(
            "Crash reportado por Minecraft",
            detail,
            "Revisa el detalle del reporte y el mod mencionado; también "
            "puedes abrir la carpeta de logs para compartirlo.",
        )

    if not findings and re.search(r"Exception|Error", text):
        add(
            "Error en el registro",
            "El juego terminó con un error; revisa el detalle del log para "
            "encontrar el mod o componente que falló.",
            "Abre la carpeta de logs y busca la primera línea con "
            "«Exception» o «Error».",
        )

    return findings, sources


def summarize(findings: list[Finding]) -> str:
    parts: list[str] = []
    for finding in findings:
        block = f"• {finding.title}\n  {finding.detail}"
        if finding.fix:
            block += f"\n  Solución: {finding.fix}"
        parts.append(block)
    return "\n\n".join(parts)

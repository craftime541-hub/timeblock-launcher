"""Identidad del launcher en un solo lugar.

Cambiar ``APP_NAME`` aquí actualiza la ventana, la barra lateral, los diálogos,
el ``User-Agent`` y el comando de Minecraft. El nombre de la carpeta de datos se
mantiene aparte (``APP_DATA_DIR``) para no perder instancias al renombrar.
"""

from __future__ import annotations

APP_NAME = "TimeBlock Launcher"
APP_SLUG = "timeblock"
APP_VERSION = "1.0.11"
APP_TAGLINE = "Launcher de Minecraft Java"
APP_DESCRIPTION = "Launcher de Minecraft Java · instancias, mods y cuentas"

# Carpeta dentro de %APPDATA% (o el valor de TIMEBLOCK_HOME).
APP_DATA_DIR = "TimeBlockLauncher"

# Carpetas de versiones anteriores que se migran solas la primera vez.
LEGACY_APP_DATA_DIRS = ("PyLaunch",)

# Publicación / actualizaciones.
# - GITHUB_REPO: "usuario/repositorio" para usar la última release de GitHub.
# - UPDATE_MANIFEST_URL: URL de un latest.json propio (tiene prioridad).
GITHUB_REPO = "craftime541-hub/timeblock-launcher"
UPDATE_MANIFEST_URL = ""

# Enlace genérico para la página de descargas si la API no lo trae.
RELEASES_URL = "https://github.com/craftime541-hub/timeblock-launcher/releases"
ISSUES_URL = "https://github.com/craftime541-hub/timeblock-launcher/issues"
NEW_ISSUE_URL = "https://github.com/craftime541-hub/timeblock-launcher/issues/new"

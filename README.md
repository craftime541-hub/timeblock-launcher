# TimeBlock Launcher

Launcher de **Minecraft Java Edition** en Python, con interfaz de escritorio,
instancias, versiones compartidas, Fabric, Forge, NeoForge y modo offline. Nació
como proyecto educativo y ahora se prepara para su primera publicación.

Estado actual: **v1.0 - GUI renovada + empaquetado + Fabric/Forge/NeoForge +
offline + login Microsoft + gestor de mods Modrinth + modpacks `.mrpack` +
exportar/importar instancias + OptiFine**.

## Lo que ya funciona

- Interfaz de escritorio moderna con **PySide6**: tema oscuro, barra lateral con
  búsqueda, tarjetas de instancia, panel de detalles, estadísticas y consola.
- **Instancias** independientes: nombre, versión, loader, usuario, RAM y Java.
- Tienda compartida de librerías, assets y versiones (no se duplican cientos de
  MB por instancia).
- Loaders:
  - **Vanilla**
  - **Fabric** (Fabric Meta, loader automático o manual).
  - **Forge** (instalador oficial en modo headless).
  - **NeoForge** (instalador oficial en modo headless).
- Gestor de mods con **Modrinth**: búsqueda, instalación, actualización y
  eliminación desde la GUI (o la carpeta `minecraft/mods`).
- **OptiFine**: instalación para instancias de Fabric, Forge y NeoForge desde
  la GUI.
- Resolución de `inheritsFrom`: se fusionan librerías, argumentos y descargas
  del loader con la versión vanilla base.
- Lanzamiento **offline** con UUID determinista.
- **Cuenta Microsoft** con device code (Xbox Live, XSTS, Minecraft Services).
  El refresh token se guarda cifrado con **DPAPI** en Windows, ligado al usuario
  y al equipo.
- Carpeta de mods por instancia (`minecraft/mods`), logs en vivo y consola.
- CLI equivalente para automatizar o depurar.
- Descargas paralelas con verificación **SHA-1**, reintentos e instalación de
  nativos.
- Artefactos parcheados por los instaladores (por ejemplo el cliente de Forge)
  se conservan y se validan antes de lanzar.
- **Paquete `.exe`** listo para distribuir con PyInstaller.
- El manifiesto de Mojang se guarda en **caché**: si no hay conexión, la app
  sigue mostrando las versiones conocidas.

## Interfaz

La ventana principal se divide en dos zonas:

- **Barra lateral**: logo, buscador de instancias, lista de tarjetas y botón
  **+ Nueva instancia**. Cada tarjeta muestra nombre, versión, loader y última
  sesión. El menú contextual permite jugar, editar, abrir carpetas, duplicar,
  reparar o eliminar.
- **Panel de instancia**: título y badges de versión/loader, botones
  **Jugar / Detener / Carpeta / Editar**, menú `⋯`, tarjetas de cuenta, memoria,
  Java y última sesión, además del registro con **Copiar** y **Limpiar**.

Detalles útiles:

- Las builds de Fabric/Forge/NeoForge se cargan **en segundo plano** y se
  guardan en caché: el diálogo no se congela.
- La geometría de la ventana, el tamaño máximo y los valores por defecto se
  guardan en `settings.json`.
- Los textos largos (nombre y ruta) se recortan con puntos suspensivos.
- Atajos: `Ctrl+N` nueva instancia, `Ctrl+Enter` jugar, `Ctrl+F` buscar,
  `F2` editar, `Ctrl+D` duplicar, `F5` recargar el manifiesto.
- El registro se puede **copiar**, **guardar en un `.txt`** o limpiar.
- La tarjeta **Java** muestra si se usará `JAVA_HOME`, el `PATH` o una ruta
  personalizada, con la ruta completa en el tooltip.
- El menú contextual incluye **Copiar ruta**, abrir `mods`, `saves`, `logs`,
  duplicar, reparar y eliminar.
- **Duplicar** copia `mods`, `config`, `resourcepacks` y `shaderpacks`, pero no
  los mundos.
- **Reparar / reinstalar** vuelve a verificar la versión, librerías y loader sin
  borrar mundos ni mods.

- **Gestor de mods**: botón **Mods** y diálogo con búsqueda en Modrinth,
  instalación, actualización y eliminación. Los mods se guardan en
  `minecraft/mods` de cada instancia.

## Requisitos

- Python 3.10+
- Java acorde a la versión de Minecraft. Por ejemplo, 26.3 pide Java 25; 1.20.5+
  pide Java 21; versiones antiguas funcionan con Java 8/17.
- Conexión a internet la primera vez (assets: varios cientos de MB).
- Windows, Linux o macOS (la GUI se ha probado en Windows).

Los instaladores de Forge/NeoForge necesitan además un Java compatible con esa
versión de Minecraft. El launcher usa `JAVA_HOME` si está definido y, si no,
el `java` del `PATH`. También puedes fijar un Java por instancia con **Editar**.

## Instalación

```powershell
cd timeblock-launcher
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

## Abrir la app

```powershell
# Opción 1: doble clic
TimeBlockLauncher.bat

# Opción 2: desde consola
.\.venv\Scripts\python app.py

# Opción 3: ejecutable empaquetado
.\dist\TimeBlockLauncher\TimeBlockLauncher.exe
```

Flujo normal:

1. Pulsa **+ Nueva instancia**.
2. Elige nombre, versión de Minecraft y loader (Vanilla, Fabric, Forge o
   NeoForge).
3. Se cargan las builds disponibles del loader y se preselecciona la
   recomendada/estable.
4. Pulsa **Crear**: descarga cliente, librerías, assets y, si hace falta,
   ejecuta el instalador oficial del loader con barra de progreso.
5. Cuando termine, pulsa **Jugar**.

La app guarda todo en `%APPDATA%\TimeBlockLauncher` (o en `TIMEBLOCK_HOME` si
defines esa variable; `PYLAUNCH_HOME` sigue funcionando como alias). La primera
vez que arranca, si existe `%APPDATA%\PyLaunch`, la carpeta se renombra sola
para conservar instancias y ajustes. Para una instalación portable hay dos
opciones:

```powershell
# Opción A: variable de entorno
$env:TIMEBLOCK_HOME = "D:\TimeBlockData"
.\dist\TimeBlockLauncher\TimeBlockLauncher.exe

# Opción B: modo portable automático
# Crea un archivo vacío portable.txt junto a TimeBlockLauncher.exe.
# Los datos se guardarán en la carpeta "data" de al lado.
```

El ejecutable empaquetado **no incluye** el juego: solo el launcher. Las
versiones, assets y mods se descargan o se guardan en la carpeta de datos.

## Compilar el `.exe`

El proyecto incluye `TimeBlock.spec` y `build.bat`. El modo usado es **carpeta**
(`dist\TimeBlockLauncher\`), que arranca más rápido que un único archivo y
facilita actualizar el launcher.

```powershell
.\.venv\Scripts\python -m pip install -r requirements-build.txt
.\build.bat
```

Resultado:

```
dist\TimeBlockLauncher\TimeBlockLauncher.exe
dist\TimeBlockLauncher\_internal\...
```

Para distribuir, comprime la carpeta `dist\TimeBlockLauncher` completa. El icono
está en `assets\timeblock.ico` (y el PNG base en `assets\timeblock.png`).

## Publicar una versión

El script `scripts\make_release.py` comprime el ejecutable, calcula el SHA-256 y
genera `dist\latest.json` con la URL de descarga:

```powershell
.\build.bat
.\.venv\Scripts\python scripts\make_release.py --repo craftime541-hub/timeblock-launcher
```

Después, con GitHub CLI autenticado:

```powershell
gh release create v1.0.0 "dist\TimeBlockLauncher-1.0.0-win64.zip" `
  --title "TimeBlock Launcher 1.0.0" --notes-file RELEASE_NOTES.md
```

Para que el launcher avise de versiones nuevas, define el repositorio en
`mc/branding.py`:

```python
GITHUB_REPO = "craftime541-hub/timeblock-launcher"
```

El aviso solo abre la página de descarga; no descarga ni ejecuta binarios. La
firma Authenticode y la auto-actualización firmada quedan pendientes.

## CLI

El CLI se llama `timeblock-cli.bat`; `pylaunch-cli.bat` se conserva como alias:

```powershell
# Listar instancias
timeblock-cli.bat instances

# Crear una instancia Fabric (elige la última build estable)
timeblock-cli.bat create "Mi mundo" --mc 26.3 --loader fabric

# Crear una instancia Forge (elige la versión recomendada)
timeblock-cli.bat create "Mi Forge" --mc 26.3 --loader forge

# Crear una instancia NeoForge
timeblock-cli.bat create "Mi NeoForge" --mc 26.3 --loader neoforge

# Crear vanilla sin descargar assets todavía
timeblock-cli.bat create "Vanilla" --mc 1.21.4 --no-assets

# Ver builds disponibles de cada loader
timeblock-cli.bat fabric-versions --mc 26.3
timeblock-cli.bat forge-versions --mc 26.3
timeblock-cli.bat neoforge-versions --mc 26.3

# Reintentar/verificar una instalación
timeblock-cli.bat install "Mi mundo"

# Ver el comando Java sin lanzar
timeblock-cli.bat launch "Mi mundo" --dry-run

# Lanzar
timeblock-cli.bat launch "Mi mundo"

# Borrar
timeblock-cli.bat delete "Mi mundo"
```

Comandos disponibles: `instances`, `create`, `install`, `launch`, `delete`,
`versions`, `fabric-versions`, `forge-versions`, `neoforge-versions`.

## Cómo funciona

```
manifiesto de Mojang
        │
        ├─ versión vanilla ──> JSON + client.jar + librerías + assets
        │
        ├─ perfil Fabric (inheritsFrom)
        │
        ├─ instalador Forge ──> versión + librerías + cliente parcheado
        │
        └─ instalador NeoForge ──> versión + librerías + cliente parcheado

instancia/
├─ instance.json
└─ minecraft/
   ├─ mods/          ← aquí van los mods
   ├─ resourcepacks/
   ├─ shaderpacks/
   ├─ saves/
   └─ logs/

datos compartidos/
├─ libraries/
├─ assets/
├─ versions/
├─ installers/       ← instaladores oficiales en caché
├─ version_manifest_v2.json  ← manifiesto de Mojang en caché
└─ settings.json     ← preferencias de la GUI
```

Módulos principales:

| Archivo | Responsabilidad |
| --- | --- |
| `app.py` | GUI PySide6, workers de instalación, lanzamiento y proceso del juego |
| `cli.py` | Comandos de consola |
| `mc/storage.py` | Rutas de la app y del almacén compartido |
| `mc/settings.py` | Preferencias persistentes de la GUI |
| `mc/version.py` | Instalación, herencia, Fabric Meta y Forge/NeoForge |
| `mc/instance.py` | Modelo y persistencia de instancias |
| `mc/runner.py` | Construcción del comando de lanzamiento |
| `mc/manifest.py` | Manifiesto oficial de Mojang |
| `mc/libraries.py` | Maven, classpath y nativos |
| `mc/assets.py` | Índice y descarga de assets |
| `mc/launch.py` | Argumentos, placeholders y Java |
| `mc/net.py` | HTTP, SHA-1, reintentos y paralelismo |
| `mc/auth.py` | UUID offline (base para el login futuro) |
| `launcher.py` | Lanzador mínimo original, se conserva como referencia |

### Nota sobre Forge y NeoForge

El launcher no reimplementa los *processors*: descarga el instalador oficial y
lo ejecuta con `--installClient` sobre la carpeta compartida. Ese instalador
genera el JSON de versión y los artefactos parcheados que no están publicados en
Maven. Por eso, si borras la carpeta `libraries` o alguno de esos artefactos,
`install` vuelve a ejecutar el instalador automáticamente.

## Personalización y actualizaciones

La identidad del launcher vive en `mc/branding.py`:

```python
APP_NAME = "TimeBlock Launcher"
APP_VERSION = "1.0.0"
APP_DATA_DIR = "TimeBlockLauncher"   # %APPDATA%\<APP_DATA_DIR>
```

Cambiar `APP_NAME` actualiza la ventana, la barra lateral, los diálogos y el
`User-Agent`. `APP_DATA_DIR` se mantiene aparte para no perder las instancias al
renombrar. La primera vez se migra automáticamente `%APPDATA%\PyLaunch` a
`%APPDATA%\TimeBlockLauncher`; si Windows no deja renombrarla, se sigue usando la
carpeta antigua para no arrancar vacío.

Para activar el aviso de versión nueva, define en `mc/branding.py` una de estas
dos opciones:

```python
GITHUB_REPO = "craftime541-hub/timeblock-launcher"   # usa la última release de GitHub
# o
UPDATE_MANIFEST_URL = "https://.../latest.json"
```

Formato mínimo de `latest.json`:

```json
{
  "version": "1.0.1",
  "url": "https://github.com/craftime541-hub/timeblock-launcher/releases/download/v1.0.1/TimeBlockLauncher.zip",
  "notes": "Correcciones y mejoras",
  "sha256": "...",
  "mandatory": false
}
```

El launcher consulta en segundo plano al iniciar (se puede desactivar en
Ajustes), muestra un aviso con **Ver novedades** y **Omitir**, y el botón
**Actualizar** de la barra lateral permite comprobarlo a mano. Por ahora solo
abre la página de descarga; no ejecuta binarios automáticamente.

## Reportar problemas

Si algo falla, dentro del launcher usa el bot?n **Reportar** (barra lateral) o el
bot?n **Reportar problema** cuando aparece un error/crash. El formulario permite:

- escribir qu? pas? y c?mo reproducirlo,
- adjuntar capturas,
- generar un ZIP con capturas y logs para subir a GitHub.

Issues: https://github.com/craftime541-hub/timeblock-launcher/issues

## Roadmap

1. **Login Microsoft**: implementado con device code (Xbox Live, XSTS,
   Minecraft Services y refresh token). Los tokens se cifran con **DPAPI** en
   Windows. Requiere registrar una app en Azure (gratis) para obtener el
   `client_id`.
2. **Java automático**: implementado (detección de JDKs instalados, versión
   recomendada por Minecraft y descarga del runtime oficial de Mojang).
3. **Instancias avanzadas**: exportar/importar instancias en `.zip`
   implementado. Pendiente: perfiles de cuenta múltiples.
4. **Empaquetado avanzado**: updater firmado y asociación de archivos.
5. **Pulido**: diagnóstico de crashes (implementado), exportación de logs y
   soporte para Quilt.

## Seguridad

- El `client_id` de Azure es público por diseño; **nunca** subas un client
  secret, tokens ni contraseñas al repositorio.
- En Windows, el refresh token de Microsoft se guarda con **DPAPI** dentro de
  `settings.json`; solo la misma cuenta de usuario puede descifrarlo.
- PyInstaller **no es protección**: ofusca el empaquetado, pero no impide
  extraer el código. La barrera real son el cifrado de tokens, la firma
  Authenticode y un updater que verifique hashes/firmas.

## Legal

- El launcher **no redistribuye** el jar, las librerías ni los assets: los
  descarga de los servidores oficiales de Mojang/Forge/NeoForge.
- Respeta el EULA de Minecraft.
- El modo offline es para uso local y servidores `online-mode=false`.
- No implementes bypass de autenticación ni subas tokens a repositorios.

## Licencia

MIT. Consulta `LICENSE` para el texto completo.

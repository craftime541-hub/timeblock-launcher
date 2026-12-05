# TimeBlock Launcher 1.0.0

Primera versión estable de **TimeBlock Launcher**, un launcher de Minecraft Java
con instancias independientes, Fabric/Forge/NeoForge, modo offline y cuenta
Microsoft.

## Novedades

- Nombre e icono nuevos: **TimeBlock Launcher**.
- Migración automática de `%APPDATA%\PyLaunch` a `%APPDATA%\TimeBlockLauncher`
  (conserva instancias y ajustes).
- Cuenta Microsoft con device code (Xbox Live, XSTS, Minecraft Services).
- El refresh token de Microsoft se guarda cifrado con **DPAPI** en Windows.
- Exportar/importar instancias en `.zip`.
- Diagnóstico de errores al cerrar el juego.
- Aviso de actualizaciones con **Ver novedades** / **Omitir**.

## Instalación

1. Descarga y descomprime `TimeBlockLauncher-1.0.0-win64.zip`.
2. Ejecuta `TimeBlockLauncher.exe`.
3. Opcional: crea `portable.txt` junto al `.exe` para guardar los datos en la
   carpeta `data`.

## Requisitos

- Windows 10/11 de 64 bits.
- Conexión a Internet para descargar versiones, assets y mods la primera vez.
- Java se puede detectar o descargar desde el propio launcher.

## Verificación

SHA-256 del ZIP:

```
1269ebc37664b27e2035983123446b2d344432c42e8d1fe93edbc038abaff4a0
```

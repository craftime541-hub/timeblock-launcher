# TimeBlock Launcher 1.0.0

Primera versiÃ³n estable de **TimeBlock Launcher**, un launcher de Minecraft Java
con instancias independientes, Fabric/Forge/NeoForge, modo offline y cuenta
Microsoft.

## Novedades

- Nombre e icono nuevos: **TimeBlock Launcher**.
- MigraciÃ³n automÃ¡tica de `%APPDATA%\PyLaunch` a `%APPDATA%\TimeBlockLauncher`
  (conserva instancias y ajustes).
- Cuenta Microsoft con device code (Xbox Live, XSTS, Minecraft Services).
- El refresh token de Microsoft se guarda cifrado con **DPAPI** en Windows.
- Exportar/importar instancias en `.zip`.
- DiagnÃ³stico de errores al cerrar el juego.
- Aviso de actualizaciones con **Ver novedades** / **Omitir**.

## InstalaciÃ³n

1. Descarga y descomprime `TimeBlockLauncher-1.0.0-win64.zip`.
2. Ejecuta `TimeBlockLauncher.exe`.
3. Opcional: crea `portable.txt` junto al `.exe` para guardar los datos en la
   carpeta `data`.

## Requisitos

- Windows 10/11 de 64 bits.
- ConexiÃ³n a Internet para descargar versiones, assets y mods la primera vez.
- Java se puede detectar o descargar desde el propio launcher.

## VerificaciÃ³n

SHA-256 del ZIP:

```
f7fbcc966f4ad276e03c02381b189ce05de864f04d71f6cdf6873e114f66cbb4
```

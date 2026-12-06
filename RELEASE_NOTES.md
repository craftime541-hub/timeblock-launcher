# TimeBlock Launcher 1.0.6

Corrección de errores reportados.

## Correcciones

- **Forge/NeoForge sin Java instalado:** si no hay Java en PATH, el launcher descarga automáticamente un runtime de Mojang para instalar y ejecutar el juego.
- **OptiFine se quedaba “descargando”:** se corrigió el worker (nunca iniciaba) y se optimizó la búsqueda de versiones en Modrinth.
- **Skin personalizada no se veía en el juego:** al iniciar una instancia con skin, el launcher instala automáticamente **CustomSkinLoader** (Fabric/Forge/NeoForge) y aplica la skin local.

## Notas

- La skin local en modo offline requiere instancia **Fabric, Forge o NeoForge** (no vanilla puro).
- Si vienes de 1.0.2/1.0.3, actualiza manualmente una vez por el bug de SHA-256.

## Instalación

1. Descarga y descomprime `TimeBlockLauncher-1.0.6-win64.zip`.
2. Ejecuta `TimeBlockLauncher.exe`.

SHA-256 del ZIP:

```
fb6b8973d49097b837fe3a9a8b3bbd66b4e2f8de91c86fffe94492fcb5c9f866
```

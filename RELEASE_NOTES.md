# TimeBlock Launcher 1.0.8

OptiFine ahora sí se instala y las instancias nuevas traen CustomSkinLoader listo.

## Novedades

- **OptiFine instalable desde el launcher:** en Modrinth, OptiFine para Fabric/NeoForge se publica como paquete (`.mrpack`), no como jar suelto; el launcher ahora entiende ese formato: descarga todos los mods del paquete, aplica sus configuraciones y deja la instancia lista (probado en Fabric 1.20.1, Fabric 1.21.1 y NeoForge 1.21.1).
- **CustomSkinLoader automático al crear una instancia:** al terminar de instalar una instancia Fabric/Forge/NeoForge, el launcher descarga solo la versión de CustomSkinLoader compatible con esa versión de Minecraft y loader (en Forge/NeoForge prioriza los builds que no rompen el arranque). La skin local funcionará sin configurar nada más.

## Correcciones

- **OptiFine en Forge:** Modrinth no publica OptiFine para Forge; el mensaje ahora lo explica y ofrece abrir optifine.net para descargarlo y arrastrar el `.jar` a la instancia.
- Mensajes más claros cuando no existe una versión compatible.

## Notas

- La skin local sigue necesitando **Fabric, Forge o NeoForge** + CustomSkinLoader; ahora el mod se instala solo al crear la instancia y se repara solo al iniciar.
- Si vienes de 1.0.2/1.0.3, actualiza manualmente una vez por el bug de SHA-256.

## Instalación

1. Descarga y descomprime `TimeBlockLauncher-1.0.8-win64.zip`.
2. Ejecuta `TimeBlockLauncher.exe`.

SHA-256 del ZIP:

```
f1331dc4d30a58006b106e7c332c841ae27bdf0216504ae8e980170a1d4d7055
```

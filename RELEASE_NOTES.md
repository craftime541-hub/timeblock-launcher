# TimeBlock Launcher 1.0.10

Corrección del buscador de mods (Modrinth).

## Correcciones

- **El buscador ya encuentra mods compatibles que antes no aparecían:** antes se usaba la “última versión” global del mod, que a veces corresponde a otro loader (por ejemplo una build de Fabric) aunque existiera una versión compatible con tu instancia. Eso hacía que mods como JEI o AppleSkin no salieran al buscar en Minecraft 1.20.1 + Forge. Ahora se selecciona la versión correcta filtrada por tu versión de Minecraft y tu loader.
- **Quilt:** las instancias Quilt ahora también encuentran mods publicados como compatibles con Fabric.

## Notas

- Si vienes de 1.0.2/1.0.3, actualiza manualmente una vez por el bug de SHA-256.

## Instalación

1. Descarga y descomprime `TimeBlockLauncher-1.0.10-win64.zip`.
2. Ejecuta `TimeBlockLauncher.exe`.

SHA-256 del ZIP:

```
d4bb7429a1734c165b8de05fe8b5a09c41516123ca95fe01c484933b2efc5ec7
```

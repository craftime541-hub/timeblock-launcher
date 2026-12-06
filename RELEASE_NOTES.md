# TimeBlock Launcher 1.0.7

Corrección de un cierre inmediato al jugar con Forge 1.20.1.

## Correcciones

- **Forge/NeoForge cerraba con código 1 al iniciar:** CustomSkinLoader 15.x libera una clase dentro de `net.minecraft.client.renderer`, lo que choca con los módulos JPMS de Minecraft (`ResolutionException: Modules minecraft and customskinloader export package ...`) y el juego muere antes de arrancar. El launcher ahora:
  - detecta esos mods (revisa el jar, los jars anidados y su `mapping.xml`),
  - reemplaza solo la versión incompatible por una compatible (p. ej. `14.28-ForgeV2`) al iniciar,
  - descarta en **Actualizar todo** cualquier versión que rompa el arranque.
- **Salida del juego guardada:** stdout+stderr queda en `last-game.log` dentro de la instancia y el diagnóstico lo revisa; antes los errores de arranque solo se veían en pantalla y se perdían.
- **Actualización de mods:** al actualizar un mod se elimina la versión anterior (evita mods duplicados que hacen fallar a Forge/NeoForge).

## Notas

- La skin local sigue necesitando **Fabric, Forge o NeoForge** + CustomSkinLoader; el mod se instala y se repara solo al iniciar la instancia.
- Las instancias Fabric/Quilt no se ven afectadas por este cambio.
- Si vienes de 1.0.2/1.0.3, actualiza manualmente una vez por el bug de SHA-256.

## Instalación

1. Descarga y descomprime `TimeBlockLauncher-1.0.7-win64.zip`.
2. Ejecuta `TimeBlockLauncher.exe`.

SHA-256 del ZIP:

```
39dbbf01d090d09eacc3ba42bc80febcd499f6f79619053f47f42c09e4d6920b
```

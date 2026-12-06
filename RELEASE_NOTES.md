# TimeBlock Launcher 1.0.9

Nuevo asistente de multijugador LAN dentro del launcher.

## Novedades

- **Botón «LAN»** en la instancia: abre un asistente que resuelve lo que más rompe el multijugador entre dos PCs:
  - **IP y puerto exactos:** muestra tu IP local y detecta el puerto que usa el mundo abierto al LAN (se actualiza con un botón y se copia con un clic), para que el otro equipo use la dirección correcta.
  - **Firewall con un clic:** comprueba el permiso de entrada del `java.exe` real del juego y, si falta o hay una regla que lo bloquea, lo arregla pidiendo permiso de administrador (UAC) una sola vez.
  - **Red de Windows:** detecta si la red está marcada como «Pública» (Windows bloquea la red local) y la cambia a privada con un clic.
  - **Probar conexión:** escribes `IP:puerto` del otro equipo y te dice si conecta y, si no, por qué (firewall/tiempo agotado, puerto equivocado o mundo cerrado).
- **Aviso automático al lanzar el juego:** si el firewall o la red pueden impedir el multijugador, aparece en el registro con el atajo al botón «LAN».
- Detección instantánea del firewall leyendo las reglas del registro de Windows (sin esperas).

## Notas

- Si el router usa **red de invitados** o **aislamiento de clientes (AP isolation)**, ningún launcher puede conectar los equipos: hay que desactivarlo en el router o usar la red principal.
- Con una VPN activa en cualquiera de los dos equipos, la red local suele quedar inaccesible; apágala para jugar en LAN.
- Ambos equipos deben tener esta versión (o superior) para usar el botón «LAN».
- Si vienes de 1.0.2/1.0.3, actualiza manualmente una vez por el bug de SHA-256.

## Instalación

1. Descarga y descomprime `TimeBlockLauncher-1.0.9-win64.zip`.
2. Ejecuta `TimeBlockLauncher.exe`.

SHA-256 del ZIP:

```
602be5cef07dce8528dfef76651d49b37505bab757b6c21a4f89e56a4d19a2ff
```

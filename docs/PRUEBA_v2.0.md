# Probar la v2.0

**Antes de empezar:** probá primero la versión anterior (la v1.3) y aprobala. Cada versión de esta serie
incluye todo lo de la anterior, así que si algo falla sabés en cuál se introdujo.
La estable sigue siendo la v1.0.1 hasta que vos decidas lo contrario.

## 1. Rama y versión de prueba (PowerShell, desde la carpeta de tu repositorio)

```powershell
git checkout v1.3
git pull
git checkout -b v2.0
Expand-Archive "$HOME\Downloads\glucosa-widget-v2.0.zip" -DestinationPath "$HOME\Downloads\gw20" -Force
Copy-Item "$HOME\Downloads\gw20\glucosa-widget-v2.0\*" . -Recurse -Force
git add -A
git commit -m "v2.0"
git push -u origin v2.0
git tag v2.0.0-rc1
git push origin v2.0.0-rc1
```

GitHub corre los tests, compila y publica `v2.0.0-rc1` como **Pre-release**. Descargá
`GlucosaWidget-Setup-2.0.0-rc1.exe` desde ese Release e instalalo (reemplaza a la versión que tengas).

Si preferís probarlo sin GitHub: en la carpeta extraída, `pip install -r requirements-dev.txt`, `python -m pytest -q` y `python glucosa_widget.py`.

## 2. Qué mirar

**Siempre, lo primero:** el número y la flecha coinciden con la app LibreLinkUp, varias veces en el día.

- **Servidor para OBS:** menú → OBS y Discord → Servidor local. Pide confirmación. *Abrir el overlay en el navegador* debe mostrar el mismo valor que el widget y actualizarse solo. En OBS: Fuente → Navegador → pegar la dirección copiada (400 x 200).
- Verificá que no se puede abrir desde otro dispositivo: desde el celular (en tu WiFi), `http://IP-de-tu-PC:8765/` **no** debe responder.
- **Archivo de texto:** activalo y revisá `%APPDATA%\GlucosaWidget\glucosa_obs.txt`; debe decir por ejemplo `112 ↗` y cambiar solo.
- **Discord:** creá un webhook en un canal **privado** tuyo (Ajustes del canal → Integraciones → Webhooks). Menú → OBS y Discord → Discord... → pegá la dirección → *Probar*. Debe llegar un mensaje de prueba. Guardá con "Activar el envío". Activá Alertas y usá "Probar un aviso" (los avisos de prueba NO se envían a Discord a propósito).
- *Enviar a Discord* (menú → OBS y Discord) debe prender y apagar el envío sin borrar la dirección; la primera vez pide confirmación.
- *Borrar y desactivar* debe quitar la dirección guardada.
- Cerrá el widget: el servidor debe dejar de responder.

## 3. Volver atrás

Instalá el `.exe` de la versión anterior desde su Release (reemplaza a la actual). Las credenciales y el
`config.json` son compatibles hacia atrás (las opciones que la versión vieja no conoce se ignoran).
Para volver a la estable: `GlucosaWidget-Setup-1.0.1.exe`.

## 4. Aprobar

Cuando estés conforme, fusionás la rama y ponés el tag sin `-rc`:

```powershell
git checkout main
git merge v2.0
git push
git tag v2.0.0
git push origin v2.0.0
```

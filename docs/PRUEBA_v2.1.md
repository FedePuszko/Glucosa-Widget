# Probar la v2.1

**Antes de empezar:** probá primero la versión anterior (la v2.0) y aprobala. Cada versión de esta serie
incluye todo lo de la anterior, así que si algo falla sabés en cuál se introdujo.
La estable sigue siendo la v1.0.1 hasta que vos decidas lo contrario.

## 1. Rama y versión de prueba (PowerShell, desde la carpeta de tu repositorio)

```powershell
git checkout v2.0
git pull
git checkout -b v2.1
Expand-Archive "$HOME\Downloads\glucosa-widget-v2.1.zip" -DestinationPath "$HOME\Downloads\gw21" -Force
Copy-Item "$HOME\Downloads\gw21\glucosa-widget-v2.1\*" . -Recurse -Force
git add -A
git commit -m "v2.1"
git push -u origin v2.1
git tag v2.1.0-rc1
git push origin v2.1.0-rc1
```

GitHub corre los tests, compila y publica `v2.1.0-rc1` como **Pre-release**. Descargá
`GlucosaWidget-Setup-2.1.0-rc1.exe` desde ese Release e instalalo (reemplaza a la versión que tengas).

Si preferís probarlo sin GitHub: en la carpeta extraída, `pip install -r requirements-dev.txt`, `python -m pytest -q` y `python glucosa_widget.py`.

## 2. Qué mirar

**Siempre, lo primero:** el número y la flecha coinciden con la app LibreLinkUp, varias veces en el día.
Estas funciones son solo visuales: el número no debe cambiar por activarlas.

- **Panel al hacer clic:** un clic corto sobre el widget abre el panel (otro clic lo cierra). Arrastrar el widget NO debe abrirlo. Probá los botones 3/6/12/24 h y que el gráfico y los números del panel tengan sentido (el valor de arriba es igual al del widget). Se apaga en el menú → *Abrir el panel al hacer clic*.
- **Anillo de rangos:** forma Redonda + menú → *Anillo de rangos*. El punto blanco debe estar en el color que corresponde a tu valor (verde si está en 70-180). Mirá los bordes del círculo: si ves un contorno "dentado" o un halo, avisame con una captura (el borde de las formas es de transparencia binaria en Windows).
- **Aviso visual:** menú → *Aviso visual*. Con la glucemia en rango no debe verse nada distinto. Para probarlo sin esperar a una baja real, con el widget cerrado poné en `%APPDATA%\GlucosaWidget\config.json` `"alert_low": 120` (ver el manual de pruebas), abrilo: debe aparecer el borde y la franja "Baja". Después devolvé `alert_low` a 70.
- **Modo juego:** menú → Forma → *Modo juego*. Pide confirmación. Debe verse solo el número con contorno y los clics deben atravesarlo (podés hacer clic en el juego que está detrás). Para salir: ícono de la bandeja → Forma → otra forma.
- **Todo lo anterior sigue igual:** servidor para OBS, Discord, alertas, estadísticas, mmol/L, gráfico chico.

## 3. Volver atrás

Instalá el `.exe` de la versión anterior desde su Release (reemplaza a la actual). Las credenciales y el
`config.json` son compatibles hacia atrás (las opciones que la versión vieja no conoce se ignoran).
Para volver a la estable: `GlucosaWidget-Setup-1.0.1.exe`.

## 4. Aprobar

Cuando estés conforme, fusionás la rama y ponés el tag sin `-rc`:

```powershell
git checkout main
git merge v2.1
git push
git tag v2.1.0
git push origin v2.1.0
```

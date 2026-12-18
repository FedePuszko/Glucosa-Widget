# Manual: mostrar la glucemia en OBS

El widget puede mostrar tu glucemia en una transmisión o grabación de **OBS Studio**, de dos maneras. Ambas son **opcionales y están apagadas por defecto**.

| | Qué es | Conviene si... |
|---|---|---|
| **A. Overlay (fuente Navegador)** | Una página con el número, la flecha y los minutos, con fondo transparente | Querés que se vea prolijo y que cambie de color según el rango |
| **B. Archivo de texto** | Un archivo `glucosa_obs.txt` con el texto, por ejemplo `112 ↗` | Querés una fuente de texto simple, con tu propia tipografía |

> **Privacidad:** mientras el servidor local esté activado, **cualquier programa de tu computadora puede leer tu glucemia**. No es accesible desde otras computadoras ni desde el celular (escucha solo en `127.0.0.1`). Si transmitís en vivo, recordá que el número lo ve toda tu audiencia. Es informativo, **no una alarma médica**.

Se necesita la v2.0 o posterior.

---

## A. Overlay con fuente Navegador

### 1. Activar el servidor en el widget

1. Clic derecho en el ícono del widget en la bandeja → **OBS y Discord** → **Servidor local para OBS (solo esta PC)**. La primera vez pide confirmación.
2. Probalo: **OBS y Discord** → **Abrir el overlay en el navegador**. Tiene que verse el mismo valor que en el widget, y actualizarse solo.

![Overlay en el navegador](img/obs-overlay.png)

### 2. Agregar la fuente en OBS

1. En el widget: **OBS y Discord** → **Copiar dirección del overlay para OBS**.
2. En OBS, en el cuadro **Fuentes**, tocá **+** → **Navegador**. Ponele un nombre (por ejemplo "Glucemia") y aceptá.
3. En **URL** pegá la dirección copiada (es algo como `http://127.0.0.1:8765/?theme=transparent&size=96`).
4. Poné **Ancho 400** y **Alto 200** (ajustalo al tamaño que quieras).
5. Dejá **desmarcado** *Apagar fuente cuando no está visible* si querés que siga actualizándose. Aceptá.

![Fuente Navegador en OBS](img/obs-fuente-navegador.png)

El fondo es transparente: el número aparece directamente sobre tu escena.

### 3. Personalizar la dirección

Se cambia con parámetros al final de la URL:

| Parámetro | Valores | Ejemplo |
|---|---|---|
| `theme` | `transparent` (por defecto), `dark`, `light` | `?theme=dark` |
| `size` | tamaño del número en píxeles, de 20 a 400 (por defecto 96) | `&size=140` |
| `unit` | `mg/dL` o `mmol/L` | `&unit=mmol/L` |

Ejemplo completo: `http://127.0.0.1:8765/?theme=transparent&size=140&unit=mg/dL`

### Datos en formato JSON (avanzado)

Para usar con otros programas, el servidor ofrece (solo lectura):

- `http://127.0.0.1:8765/api/current`: valor, flecha, antigüedad
- `http://127.0.0.1:8765/api/history?hours=3`: lecturas de las últimas horas
- `http://127.0.0.1:8765/api/stats?days=7`: estadísticas del período
- `http://127.0.0.1:8765/health`: comprobación de que el servidor responde

---

## B. Archivo de texto

1. Clic derecho en el ícono → **OBS y Discord** → **Archivo de texto para OBS** (activalo).
2. El widget escribe el archivo `%APPDATA%\GlucosaWidget\glucosa_obs.txt`. Podés abrirlo con el Bloc de notas para ver que dice, por ejemplo, `112 ↗` y cambia solo.
3. En OBS: **+** → **Texto (GDI+)** → marcá **Leer desde archivo** → **Examinar** y elegí `glucosa_obs.txt`. (Para llegar rápido a la carpeta: en el explorador de archivos escribí `%APPDATA%\GlucosaWidget` en la barra de direcciones.)
4. Elegí la fuente, el tamaño y el color en las propiedades del texto.

![Texto en OBS](img/obs-texto.png)

**Si el dato tiene más de 10 minutos, el archivo muestra `--`** en vez de un número viejo.

### Cambiar el texto

La plantilla se define en `%APPDATA%\GlucosaWidget\config.json`, en `"obs_template"` (con el widget cerrado). Variables disponibles:

| Variable | Qué pone |
|---|---|
| `$value` | el valor (según la unidad elegida) |
| `$arrow` | la flecha de tendencia |
| `$unit` | la unidad (mg/dL o mmol/L) |
| `$age` | minutos desde la lectura |
| `$delta` | diferencia con la lectura anterior |

Ejemplos: `"$value $arrow"` (por defecto), `"$value $unit $arrow"`, `"$value $arrow ($delta)"`.

---

## Problemas frecuentes

| Qué pasa | Qué hacer |
|---|---|
| En OBS no se ve nada | Confirmá que el **servidor local** está tildado en el menú y que el widget está abierto. Probá la URL en el navegador con *Abrir el overlay en el navegador*. |
| Dice que el puerto está ocupado | Otro programa usa el puerto 8765. Con el widget cerrado, cambiá `"server_port"` en `config.json` por otro número (por ejemplo 8777) y volvé a copiar la dirección para OBS. Si lo apagaste y prendiste muy rápido, esperá unos segundos y reintentá. |
| Se ve `--` | El dato tiene más de 10 minutos o no hay conexión con LibreLinkUp. Mirá el mensaje del widget. |
| El número se ve con fondo negro o blanco | La dirección tiene `theme=dark` o `theme=light`. Para fondo transparente, usá `theme=transparent`. |
| Quiero que no se pueda leer más | Destildá **Servidor local para OBS** y **Archivo de texto para OBS** en el menú. Al cerrar el widget el servidor deja de responder. |

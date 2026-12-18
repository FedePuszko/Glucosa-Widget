# Glucosa-Widget

Widget para el escritorio de Windows que muestra la glucemia en tiempo real a partir de **LibreLinkUp** (FreeStyle Libre 2). Incluye un ícono en la bandeja del sistema con el valor actual.

> **Aviso:** es una herramienta informativa y personal. Usa la API **no oficial** de LibreLinkUp, tiene un retraso de aproximadamente 1 minuto y puede dejar de funcionar si Abbott cambia algo. **No usar para decidir dosis de insulina ni como alarma.**

## Qué hace

- Ventana pequeña, sin bordes y siempre visible, que se puede arrastrar.
- Muestra el valor, la flecha de tendencia y hace cuántos minutos es la lectura, con la diferencia respecto de la lectura anterior.
- El color cambia según el rango (muy bajo, bajo, en rango, alto, muy alto) y se pone gris si el dato tiene más de 10 minutos.
- Si hay un problema (sin internet, cuenta bloqueada, límite de Abbott), lo explica en castellano debajo del valor. La última lectura sigue visible con su antigüedad.
- Descarta lecturas imposibles (fuera de 20 a 600 mg/dL): en ese caso conserva la última lectura válida en lugar de mostrar un número erróneo.
- Ícono en la bandeja junto a la hora, con el número y el mismo color.
- Pide el email y la contraseña la primera vez y los guarda en el Administrador de credenciales de Windows.
- Recuerda la posición, la forma, el tema y las opciones entre usos. Se adapta a pantallas con escala de Windows de 125 %, 150 %, etc. Solo permite una copia abierta a la vez.

![Flechas de tendencia](docs/ejemplo_flechas.png)
![Colores según el rango](docs/ejemplo_rangos.png)

> **Principio de diseño:** todo lo que se agregó desde la v1.0 es **solo visual o complementario**. Ninguna función modifica el valor que se lee de LibreLinkUp ni su cálculo. Cada versión se publica por separado en [Releases](https://github.com/FedePuszko/Glucosa-Widget/releases), así que siempre se puede volver a una anterior.

## Novedades desde la v1.0

| Versión | Tema | Qué trae |
|---|---|---|
| **1.1** | Confiable | Menos fallas y mejor recuperación ante errores de red, de cuenta o de Abbott; ajustes guardados entre usos; tests automáticos antes de cada publicación |
| **1.2** | Se ve mejor | Forma píldora, formas con suavizado, gráfico de tendencia de 3 h |
| **1.3** | Útil | mmol/L, historial local, estadísticas, alertas |
| **2.0** | Conectado | Overlay para OBS, archivo de texto para OBS, avisos a Discord |
| **2.1** | Más información | Panel con clic, anillo de rangos, aviso visual, modo juego |

La lista completa está en el [CHANGELOG](CHANGELOG.md).

*Las imágenes de esta página se generaron con el mismo código de dibujo del widget y datos de ejemplo; los esquemas de OBS, Discord y Windows son ilustraciones.*

### Formas y apariencia

Hay cuatro formas (menú → *Forma*) y dos temas (claro y oscuro).

| Cuadrado | Redondo | Píldora |
|:---:|:---:|:---:|
| ![Cuadrado](docs/img/widget-cuadrado.png) | ![Redondo](docs/img/widget-redondo.png) | ![Píldora](docs/img/widget-pildora.png) |

- **Gráfico de tendencia** (opcional, forma cuadrada): las últimas 3 horas, con la banda del rango 70-180 y el último punto del color actual. Si hay un hueco de más de 20 minutos sin datos, la línea se corta: no se inventa nada entre medio.

  ![Gráfico](docs/img/widget-grafico.png)

- **Mostrar cambio en 5 minutos**: la diferencia respecto de hace 5 minutos (opcional).
- **Unidad:** mg/dL o mmol/L (menú → *Unidad*). Solo cambia lo que se muestra; el cálculo interno sigue en mg/dL.

### Panel al hacer clic

Un clic corto sobre el widget (sin arrastrar) abre un panel con el valor actual, el gráfico de **3, 6, 12 o 24 horas** y las estadísticas de ese período: tiempo en rango, promedio, GMI estimado y variabilidad. Se cierra con otro clic y se apaga en el menú (*Abrir el panel al hacer clic*).

![Panel](docs/img/panel-detalle.png)

### Anillo de rangos y aviso visual

- **Anillo de rangos** (forma redonda, menú → *Anillo de rangos*): un aro con las zonas de color (muy bajo, bajo, en rango, alto, muy alto) y un punto que marca dónde está la glucemia ahora.

  ![Anillo](docs/img/widget-anillo.png)

- **Aviso visual** (menú → *Aviso visual*): cuando la glucemia está baja, muy baja o muy alta, el widget cambia el borde de color y, en la forma cuadrada, muestra una franja con texto (por ejemplo "Baja y bajando rápido"). Usa los mismos umbrales que las alertas y no se muestra con datos viejos. Apagado por defecto.

  ![Aviso visual](docs/img/widget-aviso-visual.png)

### Carátulas

Menú → *Carátula*: 24 diseños para elegir (más la *Clásica*, que es la de siempre). Todos muestran el valor, la flecha de tendencia y la antigüedad de la lectura, y, si lo activás (menú → *Mostrar cambio 5 min*, opcional), el **cambio a 5 minutos** (`▲ +8 / 5 min`). Debajo siempre se lee el cambio de la última lectura y su antigüedad (`+4 · hace 1 min`); y con datos viejos se ven en gris. Cada carátula trae su propia forma, así que las opciones de forma, anillo, aviso visual y gráfico aplican solo a la Clásica.

![Carátulas](docs/img/caratulas.png)

Las carátulas solo dibujan lo que el widget ya calculó: no tocan la lectura. Si alguna fallara al dibujar, el widget vuelve solo a la Clásica. Usan fuentes libres incluidas en la carpeta `fonts` (licencia SIL OFL).

### Modo juego

Menú → *Forma* → *Modo juego*: solo el número con contorno, sobre lo que tengas abierto, y **los clics atraviesan el widget**, así que no estorba. Como no se puede tocar con el mouse, para cambiar de forma o salir del modo usá el menú del ícono de la bandeja (junto al reloj) → *Forma*.

![Modo juego](docs/img/widget-modo-juego.png)

### Historial y estadísticas

- **Historial local:** guarda una lectura cada 5 minutos como máximo, durante 90 días, en `%APPDATA%\GlucosaWidget\history.jsonl`. Es solo local: no se envía a ningún lado. Se puede apagar (*Guardar historial local*) y borrar (*Borrar historial...*).
- **Estadísticas** (menú → *Estadísticas...*): 24 h, 7, 14, 30 y 90 días. Promedio, desvío, variabilidad (CV), GMI estimado, mínimo y máximo, y tiempo en cada rango (muy bajo < 54, bajo 54-69, en rango 70-180, alto 181-250, muy alto > 250). Los promedios y porcentajes se ponderan por tiempo y un hueco de más de 15 minutos no cuenta como si hubiera datos. Es informativo: no reemplaza los reportes de tu equipo de salud.

![Estadísticas](docs/img/estadisticas.png)

### Alertas

Apagadas por defecto (menú → *Alertas* → *Activar alertas*; la primera vez pide confirmación). Aviso de Windows y sonido para glucemia *muy baja* (< 54), *baja* (< 70), *alta* (> 250) y *sin datos* (más de 20 minutos sin lectura). Los avisos se repiten mientras la condición sigue (muy baja cada 5 min, baja cada 15, alta cada 60, sin datos cada 30) y se rearman al recuperarse. Se pueden silenciar 30 min, 1 h o 2 h, pero **la alerta de muy baja nunca se silencia**. Un aviso urgente trae el widget de vuelta si estaba oculto. *Probar un aviso* sirve para ver cómo se ve y suena. Los umbrales se cambian en `config.json` (`alert_urgent_low`, `alert_low`, `alert_high`, `alert_stale_minutes`, en mg/dL).

![Alerta](docs/img/alerta-windows.png)

> **Las alertas son un complemento, no un dispositivo médico.** No reemplazan las alarmas del sensor ni de la app oficial. Dependen de tu PC encendida, de internet y de que LibreLinkUp entregue datos a tiempo.

### OBS y Discord (opcionales, apagados por defecto)

Estas funciones están en el menú → *OBS y Discord* y **no se activan solas**.

- **Overlay para OBS:** una página local que muestra tu glucemia, pensada para una fuente *Navegador* de OBS con fondo transparente. Escucha **solo en tu PC** (127.0.0.1) y solo responde a lecturas. También hay un **archivo de texto** para quien prefiera una fuente de texto. 👉 **[Manual de OBS](docs/MANUAL_OBS.md)**

  ![Overlay en OBS](docs/img/obs-overlay.png)

- **Discord:** envía a un canal, mediante un *webhook*, las alertas y/o un mensaje de estado cada 15 min a 2 h. Se prende y se apaga cuando quieras sin perder la configuración. 👉 **[Manual de Discord](docs/MANUAL_DISCORD.md)** ([versión en PDF](docs/MANUAL_DISCORD.pdf))

  ![Mensaje en Discord](docs/img/discord-mensaje.png)

### Menú

Click derecho sobre el widget o sobre el ícono de la bandeja. El click izquierdo en el ícono muestra u oculta el widget.

![Menú](docs/img/menu-bandeja.png)

## Requisitos

- Windows
- Una cuenta de **seguidor de LibreLinkUp** con la invitación aceptada (conviene usar una cuenta distinta a la de otras apps que lean los mismos datos, para evitar conflictos de sesión)
- Python 3.9 o superior, **solo** si lo ejecutás desde el código (con el instalador no hace falta)

## Instalación

### Opción 1: instalador (recomendada)

1. Entrá a la página de [Releases](https://github.com/FedePuszko/Glucosa-Widget/releases/latest) y descargá `GlucosaWidget-Setup-X.Y.Z.exe`.
2. Ejecutalo y seguí los pasos. No pide permisos de administrador y no hace falta tener Python.
3. En el asistente podés elegir si el widget **arranca con Windows** y si querés un acceso directo en el escritorio.
4. Al terminar, abrilo. La primera vez te pide el email y la contraseña de LibreLinkUp (ver [Configuración](#configuración)).

Como el instalador **no está firmado digitalmente**, Windows puede mostrar el aviso *"Windows protegió su PC"*. Es esperable en programas pequeños sin firma. Si confiás en el origen, elegí **Más información → Ejecutar de todos modos**. Para comprobar que el archivo no fue alterado, compará su huella con la del archivo `SHA256SUMS.txt` del mismo Release:

```
Get-FileHash .\GlucosaWidget-Setup-X.Y.Z.exe -Algorithm SHA256
```

Para desinstalarlo: **Configuración de Windows → Aplicaciones → Glucosa Widget**. El desinstalador no borra las credenciales guardadas. Para eliminarlas, antes de desinstalar usá **Cambiar credenciales** en el menú del ícono y cerrá la ventana sin ingresar datos.

También podés bajar `glucosa_widget.exe` suelto del Release, sin instalación: se ejecuta con doble click.

### Opción 2: desde el código

```
git clone https://github.com/FedePuszko/Glucosa-Widget.git
cd Glucosa-Widget
pip install -r requirements.txt
```

Para correr los tests: `pip install -r requirements-dev.txt` y después `python -m pytest`.

## Configuración

No hace falta editar ningún archivo. La primera vez que abrís el widget:

1. Aparece una ventana que pide el email y la contraseña de LibreLinkUp.
2. El widget comprueba que funcionen.
3. Si son correctos, los guarda en Windows y no los vuelve a pedir.

![Ventana de ingreso de credenciales](docs/ejemplo_login.png)

Si Windows no puede guardarlos, el widget avisa y los usa solo hasta que lo cierres.

### Dónde se guardan las credenciales

Se guardan cifradas en el **Administrador de credenciales de Windows**, mediante la librería `keyring`. El widget no las escribe en ningún archivo del proyecto.

Para verlas: **Panel de control → Administrador de credenciales → Credenciales de Windows → Credenciales genéricas**. Las entradas llevan el nombre `WidgetGlucemiaLibreLinkUp`.

Otros usuarios comunes de la PC no pueden leerlas, pero los programas que se ejecuten con tu usuario de Windows sí podrían.

### Cambiar o borrar las credenciales

Hacé click derecho en el ícono de la bandeja y elegí **Cambiar credenciales**. El widget borra las guardadas y vuelve a mostrar la ventana de ingreso. Si solo querés borrarlas, cerrá esa ventana sin ingresar datos.

### Si usabas una versión anterior

El widget ya no lee las variables de entorno `LLU_EMAIL` y `LLU_PASSWORD` ni un `config.json` con la contraseña. Si tenés un `config.json` viejo con tu contraseña en el directorio del proyecto, borralo: está en texto plano. (El `config.json` actual es otro archivo, está en `%APPDATA%\GlucosaWidget` y no guarda credenciales.)

### Región

En la ventana de ingreso podés elegir la región de tu cuenta. **Automática** empieza en Latinoamérica y sigue la redirección que indique Abbott si tu cuenta está en otra región. Si ves "Email o contraseña incorrectos" y estás seguro de los datos, probá elegir la región de tu país.

### Ajustes, datos y registro (log)

Los ajustes (posición, forma, tema, región, opciones) se guardan en `%APPDATA%\GlucosaWidget\config.json`. No contiene credenciales. Si el archivo se daña, el widget lo aparta como `config.json.bad` y arranca con los valores por defecto.

El registro está en `%APPDATA%\GlucosaWidget\glucosa.log` (rotativo, 4 archivos de hasta 256 KB). Guarda arranques, errores y reconexiones. **Nunca** guarda tu email ni tu contraseña. Las lecturas de glucosa solo se registran si activás *Guardar lecturas en el log (diagnóstico)* en el menú de la bandeja. Se abre con *Abrir carpeta de datos y log*.

## Uso

```
python glucosa_widget.py
```

Para ejecutarlo sin ventana de consola:

```
pythonw glucosa_widget.py
```

- Arrastrar con click izquierdo para mover la ventana.
- Click derecho sobre el widget para ver el menú (ocultar, forma, tema, salir...).
- Click derecho sobre el ícono de la bandeja para ver el mismo menú. Click izquierdo en el ícono: mostrar u ocultar.

## Generar el ejecutable (.exe)

```
pip install pyinstaller
pyinstaller --onefile --noconsole --hidden-import pystray._win32 --hidden-import keyring.backends.Windows glucosa_widget.py
```

El resultado queda en `dist\glucosa_widget.exe`. Podés copiarlo solo a donde quieras usarlo. La primera vez que lo abras en otra PC o con otro usuario de Windows, te va a pedir las credenciales.

Para que arranque con Windows, creá un acceso directo al `.exe` en la carpeta que se abre con `Win + R` y el comando `shell:startup`.

Si querés forzar una compilación desde cero, agregá `--clean` al comando.

## Personalización

Al principio de `glucosa_widget.py` están los valores que se pueden ajustar:

| Variable | Qué controla |
|---|---|
| `POLL_SECONDS` | Cada cuántos segundos se consulta la API (por defecto 60) |
| `STALE_MINUTES` | Minutos a partir de los cuales el dato se considera viejo |
| `VERY_LOW`, `LOW`, `HIGH`, `VERY_HIGH` | Umbrales de los colores, en mg/dL |
| `COLORS` y `THEMES` | Colores del valor y de los temas |

## Problemas frecuentes

- **`Cuenta bloqueada` o `Límite de Abbott`:** Abbott limitó temporalmente los intentos de login. El widget espera varios minutos entre intentos y no insiste. No hace falta hacer nada; si querés acelerarlo, cerrá el widget y esperá 15 o 20 minutos antes de abrirlo.
- **`Sin conexión`:** no hay internet o el servicio de Abbott no responde. El widget reintenta solo, con esperas cada vez más largas (1, 2, 5 y 10 minutos), y mientras tanto muestra la última lectura con su antigüedad.
- **`Email o contraseña incorrectos` o `Credenciales inválidas`:** revisá el email y la clave de LibreLinkUp, y la región. Probá iniciar sesión en la app LibreLinkUp con las mismas credenciales. Si cambiaste la contraseña, usá **Cambiar credenciales** en el menú del ícono.
- **Error 430:** Abbott puede estar limitando los intentos de login. Cerrá el widget, esperá un rato y probá de nuevo una sola vez. Evitá abrir y cerrar la aplicación muchas veces seguidas.
- **El widget muestra `--` y un error:** el mensaje aparece en la línea de abajo de la ventana y el detalle en el tooltip del ícono de la bandeja y en el log (*Abrir carpeta de datos y log*).
- **Volver a una versión anterior:** en la página de [Releases](https://github.com/FedePuszko/Glucosa-Widget/releases) están todas las versiones. Descargá el instalador de la que quieras y ejecutalo: reemplaza a la instalada. Las credenciales guardadas son compatibles entre versiones.
- **Windows marca el `.exe` o el instalador como sospechoso (SmartScreen o antivirus):** es un falso positivo habitual en ejecutables generados con PyInstaller y sin firma digital. Podés verificar la huella con `SHA256SUMS.txt`, o compilarlo vos mismo desde el código.

## Publicar una versión (para quien mantiene el proyecto)

El instalador se compila en GitHub con el flujo `.github/workflows/release.yml`. Para publicar una versión nueva, con los cambios ya subidos a `main`:

```
git tag v1.0.0
git push origin v1.0.0
```

Antes de compilar, GitHub corre los tests; si alguno falla, no se publica nada. Después compila el `.exe`, genera el instalador con `installer/glucosa_widget.iss` y publica un Release con `GlucosaWidget-Setup-1.0.0.exe`, `glucosa_widget.exe` y `SHA256SUMS.txt`. Se puede seguir el avance en la pestaña **Actions**.

Una etiqueta con guion (por ejemplo `v1.1.0-rc1`) se publica como **pre-release**: sirve para probar y no reemplaza al último Release estable (`/releases/latest` sigue apuntando a la última versión sin guion).

Para probar la compilación sin publicar nada, ejecutá el flujo a mano desde **Actions → Release → Run workflow**: los archivos quedan como *artifacts* de esa ejecución.

## Verificación y privacidad

El instalador **no está firmado digitalmente**. Para comprobar que es el original, compará su huella con `SHA256SUMS.txt` del Release; los binarios se compilan automáticamente en GitHub Actions a partir de este código.

### Política de privacidad

- El programa se conecta **solo** a los servidores de Abbott (LibreLinkUp, región LA) para leer tu glucemia, usando tu email y contraseña de LibreLinkUp. No envía datos a ningún otro servidor.
- Tu email y contraseña se guardan **localmente** en el Administrador de credenciales de Windows. No se transmiten a terceros ni se incluyen en archivos del programa.
- El proyecto no incluye telemetría, analítica ni registro de uso.
- Podés borrar tus credenciales desde el menú de la bandeja (*Cambiar credenciales*) o desinstalando la aplicación.
- El historial de lecturas (v1.3 en adelante) se guarda solo en tu PC, en `%APPDATA%\GlucosaWidget\history.jsonl`. Se puede desactivar y borrar desde el menú.
- El servidor local, el archivo de texto para OBS y el envío a Discord están apagados por defecto. Cuando los activás, tus datos de glucemia quedan disponibles para los programas de tu PC (servidor y archivo) o para quienes lean el canal de Discord elegido. La dirección del webhook se guarda en el Administrador de credenciales de Windows.

> Este es un proyecto personal no oficial; no está afiliado a Abbott. No usar para decisiones médicas.

## Dependencias

- [pylibrelinkup](https://pypi.org/project/pylibrelinkup/): cliente no oficial de LibreLinkUp
- [pystray](https://pypi.org/project/pystray/): ícono en la bandeja del sistema
- [Pillow](https://pypi.org/project/pillow/): generación del ícono y de las formas y carátulas
- Fuentes libres (SIL OFL) en `fonts/`: Poppins, Anton, Archivo Black, Crimson Text, Anonymous Pro y Comic Relief
- [keyring](https://pypi.org/project/keyring/): guarda las credenciales en Windows
- tkinter, incluido con Python en Windows

Las versiones están fijadas en `requirements.txt`; Dependabot propone las actualizaciones.

Este proyecto no está afiliado a Abbott.

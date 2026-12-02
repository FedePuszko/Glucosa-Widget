# Glucosa-Widget

Widget para el escritorio de Windows que muestra la glucemia en tiempo real a partir de **LibreLinkUp** (FreeStyle Libre 2). Incluye un ícono en la bandeja del sistema con el valor actual.

> **Aviso:** es una herramienta informativa y personal. Usa la API **no oficial** de LibreLinkUp, tiene un retraso de aproximadamente 1 minuto y puede dejar de funcionar si Abbott cambia algo. **No usar para decidir dosis de insulina ni como alarma.**

## Qué hace

- Ventana pequeña, sin bordes y siempre visible, que se puede arrastrar.
- Muestra el valor en mg/dL, la flecha de tendencia y hace cuántos minutos es la lectura.
- El color cambia según el rango (muy bajo, bajo, en rango, alto, muy alto) y se pone gris si el dato tiene más de 10 minutos.
- Ícono en la bandeja junto a la hora, con el número y el mismo color.
- Pide el email y la contraseña la primera vez y los guarda en el Administrador de credenciales de Windows.
- Menú del ícono (click derecho):
  - Mostrar / ocultar el widget
  - Mostrar cambio en 5 minutos (opcional, apagado al iniciar)
  - Forma: cuadrado o redondo
  - Tema claro / oscuro
  - Cambiar credenciales
  - Salir
- Click derecho sobre el widget lo oculta a la bandeja.

## Ejemplos

![Flechas de tendencia](docs/ejemplo_flechas.png)
![Colores según el rango](docs/ejemplo_rangos.png)

## Requisitos

- Windows
- Python 3.9 o superior
- Una cuenta de **seguidor de LibreLinkUp** con la invitación aceptada (conviene usar una cuenta distinta a la de otras apps que lean los mismos datos, para evitar conflictos de sesión)

## Instalación

```
git clone https://github.com/FedePuszko/Glucosa-Widget.git
cd Glucosa-Widget
pip install -r requirements.txt
```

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

El widget ya no lee `config.json` ni las variables de entorno `LLU_EMAIL` y `LLU_PASSWORD`. Si tenés un `config.json` con tu contraseña, borralo: está en texto plano.

### Región

El script usa la región de Latinoamérica (`APIUrl.LA`). Si tu cuenta está en otra región, cambiá esa línea en `glucosa_widget.py` por la que corresponda (por ejemplo `APIUrl.EU` o `APIUrl.US`).

## Uso

```
python glucosa_widget.py
```

Para ejecutarlo sin ventana de consola:

```
pythonw glucosa_widget.py
```

- Arrastrar con click izquierdo para mover la ventana.
- Click derecho sobre el widget para ocultarlo.
- Click derecho sobre el ícono de la bandeja para ver el menú y cerrar la aplicación.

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

- **`Email o contraseña incorrectos` o `Credenciales inválidas`:** revisá el email y la clave de LibreLinkUp, y la región. Probá iniciar sesión en la app LibreLinkUp con las mismas credenciales. Si cambiaste la contraseña, usá **Cambiar credenciales** en el menú del ícono.
- **Error 430:** Abbott puede estar limitando los intentos de login. Cerrá el widget, esperá un rato y probá de nuevo una sola vez. Evitá abrir y cerrar la aplicación muchas veces seguidas.
- **El widget muestra `--` y un error:** el mensaje aparece en la línea de abajo de la ventana. Ejecutá `python glucosa_widget.py` desde una consola para ver el detalle.
- **Windows marca el `.exe` como sospechoso:** es un falso positivo habitual en ejecutables generados con PyInstaller. Si lo compilás vos mismo, sabés qué contiene.

## Dependencias

- [pylibrelinkup](https://pypi.org/project/pylibrelinkup/): cliente no oficial de LibreLinkUp
- [pystray](https://pypi.org/project/pystray/): ícono en la bandeja del sistema
- [Pillow](https://pypi.org/project/pillow/): generación del ícono
- [keyring](https://pypi.org/project/keyring/): guarda las credenciales en Windows
- tkinter, incluido con Python en Windows

Este proyecto no está afiliado a Abbott.

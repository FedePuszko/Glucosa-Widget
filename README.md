# Glucosa-Widget

Widget para el escritorio de Windows que muestra la glucemia en tiempo real a partir de **LibreLinkUp** (FreeStyle Libre 2). Incluye un ícono en la bandeja del sistema con el valor actual.

> **Aviso:** es una herramienta informativa y personal. Usa la API **no oficial** de LibreLinkUp, tiene un retraso de aproximadamente 1 minuto y puede dejar de funcionar si Abbott cambia algo. **No usar para decidir dosis de insulina ni como alarma.**

## Qué hace

- Ventana pequeña, sin bordes y siempre visible, que se puede arrastrar.
- Muestra el valor en mg/dL, la flecha de tendencia y hace cuántos minutos es la lectura.
- El color cambia según el rango (muy bajo, bajo, en rango, alto, muy alto) y se pone gris si el dato tiene más de 10 minutos.
- Ícono en la bandeja junto a la hora, con el número y el mismo color.
- Menú del ícono (click derecho):
  - Mostrar / ocultar el widget
  - Mostrar cambio en 5 minutos (opcional, apagado al iniciar)
  - Forma: cuadrado o redondo
  - Tema claro / oscuro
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

1. Copiá `config.example.json` como `config.json` en la misma carpeta.
2. Editalo con las credenciales de LibreLinkUp:

```json
{"email": "tu@mail.com", "password": "tu_clave"}
```

El archivo `config.json` está en el `.gitignore` para que **no se suba nunca al repositorio**. La clave queda en texto plano, así que no lo compartas.

También podés usar las variables de entorno `LLU_EMAIL` y `LLU_PASSWORD` en lugar del archivo.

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
pyinstaller --onefile --noconsole --hidden-import pystray._win32 glucosa_widget.py
```

El resultado queda en `dist\glucosa_widget.exe`. El ejecutable busca `config.json` **en su misma carpeta**, así que copiá los dos archivos juntos a donde quieras usarlo.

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

- **`Invalid login credentials`:** revisá el email y la clave de LibreLinkUp, y la región. Probá iniciar sesión en la app LibreLinkUp con las mismas credenciales.
- **Error 430:** Abbott puede estar limitando los intentos de login. Cerrá el widget, esperá un rato y probá de nuevo una sola vez. Evitá abrir y cerrar la aplicación muchas veces seguidas.
- **El widget muestra `--` y un error:** el mensaje aparece en la línea de abajo de la ventana. Ejecutá `python glucosa_widget.py` desde una consola para ver el detalle.
- **Windows marca el `.exe` como sospechoso:** es un falso positivo habitual en ejecutables generados con PyInstaller. Si lo compilás vos mismo, sabés qué contiene.

## Dependencias

- [pylibrelinkup](https://pypi.org/project/pylibrelinkup/): cliente no oficial de LibreLinkUp
- [pystray](https://pypi.org/project/pystray/): ícono en la bandeja del sistema
- [Pillow](https://pypi.org/project/pillow/): generación del ícono
- tkinter, incluido con Python en Windows

Este proyecto no está afiliado a Abbott.

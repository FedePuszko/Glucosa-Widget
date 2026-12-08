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
- **Windows marca el `.exe` o el instalador como sospechoso (SmartScreen o antivirus):** es un falso positivo habitual en ejecutables generados con PyInstaller y sin firma digital. Podés verificar la huella con `SHA256SUMS.txt`, o compilarlo vos mismo desde el código.

## Publicar una versión (para quien mantiene el proyecto)

El instalador se compila en GitHub con el flujo `.github/workflows/release.yml`. Para publicar una versión nueva, con los cambios ya subidos a `main`:

```
git tag v1.0.0
git push origin v1.0.0
```

GitHub compila el `.exe`, genera el instalador con `installer/glucosa_widget.iss` y publica un Release con `GlucosaWidget-Setup-1.0.0.exe`, `glucosa_widget.exe` y `SHA256SUMS.txt`. Se puede seguir el avance en la pestaña **Actions**.

Para probar la compilación sin publicar nada, ejecutá el flujo a mano desde **Actions → Release → Run workflow**: los archivos quedan como *artifacts* de esa ejecución.

## Política de firma de código (Code signing policy)

Los ejecutables publicados en [Releases](https://github.com/FedePuszko/Glucosa-Widget/releases) se firman digitalmente.

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- **Qué se firma:** `glucosa_widget.exe` y el instalador `GlucosaWidget-Setup-<versión>.exe`. Solo se firman binarios compilados por GitHub Actions a partir del código de este repositorio; nunca archivos subidos a mano.
- **Roles:** autor, revisor y aprobador: [Federico Puszko](https://github.com/FedePuszko) (único mantenedor). Cada firma se aprueba manualmente.
- **Cuenta con autenticación multifactor** en GitHub y en SignPath.

## Política de privacidad

- El programa se conecta **solo** a los servidores de Abbott (LibreLinkUp, región LA) para leer tu glucemia, usando tu email y contraseña de LibreLinkUp. No envía datos a ningún otro servidor.
- Tu email y contraseña se guardan **localmente** en el Administrador de credenciales de Windows. No se transmiten a terceros ni se incluyen en archivos del programa.
- El proyecto no incluye telemetría, analítica ni registro de uso.
- Podés borrar tus credenciales desde el menú de la bandeja (*Cambiar credenciales*) o desinstalando la aplicación.

> Este es un proyecto personal no oficial; no está afiliado a Abbott. No usar para decisiones médicas.

## Dependencias

- [pylibrelinkup](https://pypi.org/project/pylibrelinkup/): cliente no oficial de LibreLinkUp
- [pystray](https://pypi.org/project/pystray/): ícono en la bandeja del sistema
- [Pillow](https://pypi.org/project/pillow/): generación del ícono
- [keyring](https://pypi.org/project/keyring/): guarda las credenciales en Windows
- tkinter, incluido con Python en Windows

Este proyecto no está afiliado a Abbott.

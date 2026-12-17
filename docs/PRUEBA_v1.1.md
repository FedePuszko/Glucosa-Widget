# Probar la v1.1 sin riesgo

La v1.0.1 sigue siendo la versión estable y "última" en GitHub hasta que vos aprobés la v1.1.

## 1. Subir la v1.1 en una rama aparte (PowerShell)

Desde la carpeta de tu repositorio (reemplazá la ruta del zip por la tuya):

```powershell
git checkout main
git pull
git checkout -b v1.1
Expand-Archive "$HOME\Downloads\glucosa-widget-v1.1.zip" -DestinationPath "$HOME\Downloads\gw11" -Force
Copy-Item "$HOME\Downloads\gw11\glucosa-widget-v1.1\*" . -Recurse -Force
git status
git add -A
git commit -m "v1.1: sesion reutilizada, esperas crecientes, ajustes guardados, DPI, tests"
git push -u origin v1.1
```

En GitHub, pestaña **Actions**, tiene que aparecer un flujo corriendo los tests (si abrís un Pull Request de `v1.1` hacia `main`, también). No se publica nada todavía.

## 2. Publicar la versión de prueba (pre-release)

```powershell
git tag v1.1.0-rc1
git push origin v1.1.0-rc1
```

GitHub corre los tests, compila y publica un Release marcado **Pre-release**. El link `releases/latest` sigue apuntando a la v1.0.1.

## 3. Instalarla y probarla

Descargá `GlucosaWidget-Setup-1.1.0-rc1.exe` desde ese Release e instalalo (reemplaza a la 1.0.1; no pide ingresar de nuevo las credenciales).

Qué mirar, en este orden:

1. **El valor es el correcto** (lo más importante). Compará el número y la flecha del widget con la app LibreLinkUp o con el lector, varias veces durante el día. Para dejar evidencia, en el menú de la bandeja activá *Guardar lecturas en el log (diagnóstico)*.
2. **La antigüedad** ("hace N min") coincide con la hora de la lectura en la app.
3. **El delta** `(+2)` / `(-3)` no queda en `(=)` entre lecturas nuevas.
4. **Sin internet:** desconectá el WiFi 2 minutos. Debe seguir mostrando el último valor con "Sin conexión · N min" y ponerse gris a los 10 min. Al volver internet, se recupera solo, sin pedir login.
5. **Ajustes:** mover el widget, cambiar forma/tema, cerrar y abrir: debe quedar como lo dejaste.
6. **Click derecho** sobre el widget: menú completo.
7. **Pantalla con escala 125 % o 150 %:** el tamaño y el texto se ven bien.
8. **Abrir dos veces** el programa: la segunda avisa que ya está abierto.
9. En el menú, **Abrir carpeta de datos y log**: revisá que el log no contenga tu email ni tu contraseña.

Si algo falla, copiá las últimas líneas de `glucosa.log` y pasámelas.

## 4. Volver a la v1.0.1 (si algo no te convence)

Descargá `GlucosaWidget-Setup-1.0.1.exe` desde el Release v1.0.1 y ejecutalo: reemplaza a la versión nueva. Las credenciales guardadas se conservan. El `config.json` nuevo queda sin usar y se puede borrar (`%APPDATA%\GlucosaWidget`).

## 5. Aprobarla (solo cuando estés conforme)

```powershell
git checkout main
git merge v1.1
git push
git tag v1.1.0
git push origin v1.1.0
```

Recién ahí `releases/latest` pasa a ser la v1.1.0. Podés borrar el pre-release `v1.1.0-rc1` desde GitHub.

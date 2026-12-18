# Cambios

## 2.2.1 (en prueba)
- Forma cuadrada de la Clásica más baja (82 px, 98 con el cambio a 5 min; antes 100 y 120): número de 28 pt y márgenes más ajustados.
- Mantener apretado el widget ya no abre el panel; un temblor de la mano cuenta como clic.
- El menú del clic derecho toma el foco y aplica la opción después de cerrarse (sin cuadrado blanco ni segundo clic).

## 2.2.0 (en prueba)
- **24 carátulas** nuevas para elegir (menú → *Carátula*): Terminal de fósforo, Post-it, Synthwave, Solo número, Velocímetro, LCD de glucómetro, Semáforo, Vidrio, Vida 8-bit, Termómetro, Líquido, Flecha gigante, Aeropuerto, HUD, Plano técnico, Amanecer, Alto contraste, Tinta, Neumórfico, Ticker, AMOLED, Carita, VU-metro y ECG. La *Clásica* (la de siempre) sigue siendo la predeterminada.
- Cada carátula trae su propia forma y su propio aviso de baja/alta. Las opciones de forma, anillo, aviso visual y gráfico siguen valiendo solo para la Clásica.
- **Lectura más clara en todas (Clásica incluida):** primero el cambio y después el tiempo. `▲ +8 / 5 min` (cambio en 5 minutos, con el triángulo dibujado como vector) y debajo `+4 · hace 1 min` (cambio de la última lectura y su antigüedad). Con dato viejo, en gris y solo `hace 14 min`.
- **El cambio a 5 min es opcional en cualquier carátula:** se prende y apaga con *Mostrar cambio 5 min* del menú (apagado por defecto). La línea de antigüedad se ve siempre.
- El panel al hacer clic y el arrastre funcionan igual en todas.
- Se incluyen **fuentes libres** (Poppins, Anton, Archivo Black, Crimson Text, Anonymous Pro y Comic Relief, licencia SIL OFL) dentro del instalador (+1,8 MB). Licencias en la carpeta `fonts`.
- Seguridad: una carátula solo **dibuja** el valor, la flecha y los colores que ya calculó el widget; no calcula ni modifica la glucemia. Si una carátula falla al dibujar, el widget vuelve solo a la Clásica y el número sigue visible.
- Límite: la transparencia de Windows con tkinter es de todo o nada, así que Vidrio y HUD son aproximaciones sólidas.

## 2.1.0 (en prueba)
- **Anillo de rangos** (forma redonda, opcional): un aro con las zonas de color (muy baja, baja, en rango, alta, muy alta) y un punto blanco que marca dónde está la glucemia actual.
- **Aviso visual** (forma cuadrada y redonda/píldora, opcional): borde de color y, en la forma cuadrada, una franja con texto ("Baja y bajando rápido", "MUY BAJA", "Muy alta y subiendo rápido"). Usa los mismos umbrales que las alertas y no se muestra con datos viejos.
- **Panel al hacer clic** (activado por defecto, se puede apagar): gráfico de 3, 6, 12 o 24 h con la banda del rango objetivo, y tiempo en rango, promedio, GMI y variabilidad del período. Arrastrar el widget no lo abre.
- **Modo juego** (nueva forma, opcional): solo el número con contorno, y los clics atraviesan el widget. Se sale desde el menú del ícono de la bandeja → Forma.
- Los cuatro son solo visuales: no tocan la lectura mostrada ni el cálculo de la glucemia.

## 2.0.0 (en prueba)
- Servidor local de solo lectura (127.0.0.1) con overlay para OBS y API JSON. Apagado por defecto.
- Archivo de texto para OBS.
- Aviso opcional a Discord por webhook (alertas y estado periódico), con la dirección guardada en el Administrador de credenciales.
- Interruptor "Enviar a Discord" en el menú para prender y apagar el envío sin perder la configuración.
- Todo es opcional y está apagado por defecto; ninguna de estas funciones puede modificar la lectura mostrada.

## 1.3.0 (en prueba)
- mmol/L (solo visual).
- Historial local (90 días, una lectura cada 5 minutos) y ventana de estadísticas: promedio, desvío, CV, GMI, mínimo/máximo y tiempo en rango, ponderados por tiempo.
- Alertas (apagadas por defecto): muy baja, baja, alta y sin datos, con repetición, pausa y rearmado; la muy baja nunca se silencia.
- Menú reorganizado: Unidad, Alertas, Estadísticas.
- Las tareas nuevas corren en un hilo aparte y solo leen el estado: no pueden modificar la lectura mostrada.

## 1.2.0 (en prueba)
- Nueva forma *píldora* y formas redonda/píldora dibujadas con suavizado (Pillow).
- Gráfico de tendencia opcional de las últimas 3 horas (forma cuadrada), completado al iniciar con el historial reciente de LibreLinkUp.
- El valor, la flecha, la hora y los deltas se calculan igual que en la 1.1: el historial solo alimenta el gráfico y el delta de 5 minutos.
- Límite: el borde exterior de las formas sigue siendo "todo o nada" (la transparencia de Windows con tkinter no admite grados intermedios).
- No incluye escala por monitor: el tamaño se ajusta a la escala del monitor principal al iniciar (como en la 1.1).

## 1.1.0 (en prueba)

**Prioridad de esta versión: que el valor mostrado sea siempre el correcto, y que cuando no se pueda saber, lo diga.**

### Confiabilidad de la lectura
- La sesión con LibreLinkUp se reutiliza. Antes, cualquier error (hasta un corte de internet de un segundo) obligaba a iniciar sesión de nuevo cada minuto, que es justo lo que Abbott limita (errores 430 y cuenta bloqueada).
- Esperas crecientes tras errores seguidos (1, 2, 5 y 10 minutos). Con cuenta bloqueada o límite de Abbott espera 5 a 15 minutos.
- La diferencia con la lectura anterior `(+2)`, `(-3)` ya no se pisa con `(=)` cuando Abbott repite la misma lectura; solo cambia cuando llega una lectura nueva.
- Se descartan valores imposibles (menores a 20 o mayores a 600 mg/dL): se conserva la última lectura válida y se avisa.
- Tiempo máximo de espera en las consultas de red (antes podía quedarse esperando para siempre).
- Mensajes de error en castellano y distinguiendo: credenciales, cuenta bloqueada, límite de Abbott, sin conexión, servicio caído, acción pendiente en la app LibreLinkUp.
- Selector de región en el ingreso, con seguimiento de la redirección de Abbott.

### Uso
- Se recuerdan posición, forma, tema y opciones (`%APPDATA%\GlucosaWidget\config.json`). Si la posición queda fuera de pantalla, se corrige.
- Click derecho sobre el widget: menú completo (antes solo lo ocultaba). El menú de la bandeja muestra tildes en forma y tema.
- Se adapta a la escala de pantalla de Windows (125 %, 150 %...).
- Una sola copia abierta a la vez.
- Muestra la versión en el menú de la bandeja.

### Diagnóstico y calidad
- Registro rotativo en `%APPDATA%\GlucosaWidget\glucosa.log`, sin credenciales ni lecturas (las lecturas solo si se activa).
- 70+ tests automáticos de la lógica (colores, flechas, deltas, clasificación de errores, esperas, reintentos, ajustes, región).
- Las compilaciones corren los tests primero.
- Dependencias con versión fija y Dependabot.
- Las versiones con guion (`v1.1.0-rc1`) se publican como pre-release.
- Código dividido en módulos; se eliminó código muerto.

### Compatibilidad
- Las credenciales guardadas son las mismas que usa la 1.0.1: se puede ir y volver entre versiones sin volver a ingresarlas.
- La 1.0.1 ignora el `config.json` nuevo.

## 1.0.1
Primera versión con instalador, credenciales en el Administrador de credenciales de Windows y metadatos de versión.

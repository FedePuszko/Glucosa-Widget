# Manual: avisos de glucemia en Discord

Esta función es **opcional y está apagada por defecto**. El widget puede mandar a un canal de Discord:

- las **alertas** (muy baja, baja, alta, sin datos), y/o
- un **mensaje de estado** cada 15 minutos a 2 horas, con tu glucemia actual.

Sirve, por ejemplo, para que alguien de confianza vea cómo estás, o para tener un registro de avisos en el celular.

> **Antes de empezar, dos cosas importantes**
> 1. **Lo que se envía lo puede leer cualquier persona con acceso al canal, y queda guardado en Discord.** Usá un canal **privado**, solo con quien quieras que lo vea.
> 2. Es un complemento, **no una alarma médica**. Depende de tu PC encendida, de internet y de que LibreLinkUp entregue datos. No reemplaza las alarmas del sensor ni de la app oficial.

Para la función se necesita la v2.0 o posterior (instalada desde [Releases](https://github.com/FedePuszko/Glucosa-Widget/releases)).

---

## Parte 1: crear el canal y el webhook en Discord

Un *webhook* es una dirección (URL) que permite a un programa escribir en un canal. Se crea en Discord, no en el widget.

1. En Discord (computadora), creá un **servidor propio** (botón **+** en la barra izquierda → *Crear el mío* → *Para mí y mis amigos*) o usá uno tuyo. Lo mejor es un servidor donde estés solo o con las personas que quieras.
2. Creá un canal de texto **privado**, por ejemplo `#glucosa`: *clic en +* junto a "Canales de texto" → activá **Canal privado**.
3. Con el botón derecho en el canal → **Editar canal** → **Integraciones** → **Webhooks** → **Nuevo webhook**.
4. Poné el nombre que quieras (por ejemplo "Glucosa") y tocá **Copiar URL del webhook**.

![Crear el webhook](img/discord-webhook-crear.png)

> **La URL del webhook es como una contraseña para escribir en tu canal.** No la compartas ni la pegues en capturas, chats o redes. Si se filtra, borrá ese webhook en Discord y creá otro.

## Parte 2: conectar el widget

1. Clic derecho en el ícono del widget en la bandeja (junto al reloj) → **OBS y Discord** → **Configurar Discord...**
2. Pegá la URL en **Dirección del webhook**. (La dirección es válida solo si empieza con `https://discord.com/api/webhooks/` o `https://discordapp.com/api/webhooks/`.)
3. Opcional: escribí un **Nombre a mostrar** (hasta 32 caracteres), por ejemplo tu nombre, para que el mensaje diga de quién es.
4. Tocá **Probar**. Tiene que llegar un mensaje de prueba al canal.

![Ventana de Discord](img/discord-ventana.png)

5. Marcá las opciones que quieras:
   - **Activar el envío a Discord**
   - **Enviar las alertas** (para que lleguen hay que tener también las **Alertas** activadas en el menú)
   - **Incluir el valor de glucemia en el mensaje** (si lo desmarcás, el mensaje avisa el tipo de alerta pero no el número)
6. En **Mensaje de estado periódico** elegí cada cuánto quieras un resumen (de 15 minutos a 2 horas) o dejalo en *No enviar*.
7. Tocá **Guardar**. La primera vez que activás el envío, el widget te pide confirmación.

La URL se guarda en el **Administrador de credenciales de Windows**, no en `config.json` ni en el registro (log).

## Parte 3: prender y apagar sin perder nada

Menú → **OBS y Discord** → **Enviar a Discord** enciende y apaga el envío cuando quieras. La dirección y las opciones quedan guardadas.

Para dejar todo **apagado y borrado**: *Configurar Discord...* → **Borrar y desactivar**. Eso elimina la URL guardada.

## Parte 4: probar con un aviso real

- **Probar un aviso** (menú → Alertas) muestra el aviso de Windows, pero **a propósito no se envía a Discord**: los avisos de prueba no deben confundirse con alertas reales.
- Para ver llegar una alerta real sin esperar una baja de verdad, con el widget **cerrado** abrí `%APPDATA%\GlucosaWidget\config.json` y cambiá `"alert_low": 70` por `"alert_low": 120` (o `"alert_high"` a 120 si tu glucemia está por encima). Abrí el widget con las alertas y el envío activados: en pocos minutos llega el mensaje. **Después devolvé el valor a 70** (o 250 en `alert_high`).

![Mensaje en Discord](img/discord-mensaje.png)

## Límites y privacidad

- Entre un mensaje y el siguiente pasan **al menos 30 segundos**.
- Si un envío falla (sin internet, webhook borrado), el widget **pausa 5 minutos** y reintenta. Un fallo de Discord **nunca** afecta al widget ni a la lectura que se muestra.
- Los mensajes **no mencionan a nadie** (ni `@everyone` ni usuarios).
- El widget se conecta solo a Discord para esta función, y solo cuando está activada.

## Problemas frecuentes

| Qué pasa | Qué hacer |
|---|---|
| Al pegar la URL dice que no es válida | Tiene que ser la URL completa copiada de Discord, que empieza con `https://discord.com/api/webhooks/`. Copiala de nuevo. |
| *Probar* no llega | Revisá que el webhook siga existiendo en Discord (Editar canal → Integraciones) y que tengas internet. |
| Llegó la prueba pero no las alertas | Verificá que estén activadas las **Alertas** del menú y la opción **Enviar las alertas**, y que **Enviar a Discord** esté tildado. |
| Llega la alerta pero sin número | Está desmarcado **Incluir el valor de glucemia en el mensaje**. |
| Dejó de llegar todo | Puede haberse pausado 5 minutos tras un fallo. Si borraste el webhook en Discord, creá uno nuevo y pegalo de nuevo. |
| Quiero dejar de usarlo | *Configurar Discord...* → **Borrar y desactivar**, y borrá también el webhook en Discord. |

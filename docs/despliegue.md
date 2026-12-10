# Publicar VIGÍA en internet, gratis

Guía para Jessica y Eduardo. Escrita el **7 de diciembre de 2026**; los planes gratuitos cambian seguido, así que
si algo no coincide con lo que ves en pantalla, mira primero la sección [Fuentes](#fuentes).

## En un minuto

- **Dónde:** [Railway](https://railway.com), plan **Free**. No pide tarjeta, da una dirección con HTTPS, deja un
  disco pequeño que no se borra (ahí vive `vigia.db`) y la web y el bot corren juntos.
- **Límite real:** 5 dólares de uso al mes, que no se cobran: cuando se acaban, el servicio **se apaga** hasta el
  mes siguiente. Con el bot encendido el servicio no se duerme y gasta todo el día; el cálculo da entre 2 y 3
  dólares al mes, pero es un cálculo, no una medición (ver [Cuidar los 5 dólares](#cuidar-los-5-dólares)).
- **Plan B:** [Render](https://render.com), plan Free. Sirve para tener la web publicada, pero **se duerme** a los
  15 minutos sin visitas y **borra la base** cada vez que se reinicia.
- **Lo que nadie da gratis y sin tarjeta:** un servidor encendido siempre y sin ningún tope. Si Railway no
  alcanza, la salida honesta está en [Si el bot no puede vivir en el servidor](#si-el-bot-no-puede-vivir-en-el-servidor).

## Qué ya está hecho y qué te toca

| Ya está en el proyecto | Para qué |
|---|---|
| `Dockerfile` y `.dockerignore` | La receta con la que el hosting arma el servidor. No lleva `.env`, ni `.venv`, ni bases, ni pruebas. |
| `scripts/arrancar_servidor.py` | Enciende la web y el bot juntos y los vigila: si uno se cae, apaga el otro para que el hosting reinicie todo. |
| `scripts/ee_sesion.py` | Deja que Earth Engine entre con una "cuenta de servicio" en el servidor. En las PCs todo sigue igual. |

| Te toca a ti (nadie más puede: son tus cuentas y tus claves) | Tiempo |
|---|---|
| 1. Crear la cuenta de servicio de Earth Engine y su clave (**hecho y probado el 9 dic**; la clave la tiene Eduardo) | 10 min |
| 2. Crear la cuenta en Railway, conectar el repo y poner las variables (**hecho el 9 dic** con la cuenta de Eduardo: <https://slay-hack-vigia-production.up.railway.app>) | 20 min |
| 3. Crear el identificador de Google para "Iniciar sesión con Google" (**hecho el 9 dic**, Eduardo, en el proyecto `vigia-chosica`; la app quedó "En producción") | 10 min |
| 4. Comprobar que todo quedó bien | 10 min |

Antes de empezar, los archivos de arriba tienen que estar subidos a GitHub (`git push`): Railway arma el servidor
con lo que hay en GitHub, no con lo que hay en tu PC.

Para ver en tu PC cómo arranca el servidor publicado (solo la web, sin encender el bot):

```powershell
uv run python scripts/arrancar_servidor.py --sin-bot
```

y abre <http://localhost:8000>. Se apaga con Ctrl+C. Para el trabajo de todos los días se sigue usando
`uv run uvicorn app.main:app --reload`.

## Por qué Railway y no otro

Lo que VIGÍA necesita: web + bot que escucha todo el día + una base que no se borre + HTTPS + poder salir a
Gemini, Telegram, Earth Engine y el SENAMHI. Esto dicen las páginas oficiales de cada servicio (leídas el 7 dic 2026):

| Servicio | ¿Gratis sin tarjeta? | ¿Se duerme? | ¿Se borra la base? | Veredicto |
|---|---|---|---|---|
| **Railway** Free | Sí. 5 USD de uso al mes | Solo si el servicio deja de enviar tráfico 5-10 min. Un bot que consulta a Telegram lo mantiene despierto | No: 1 disco de 0,5 GB | **Recomendado** |
| **Render** Free | La página no menciona tarjeta (no confirmado) | Sí, a los 15 min sin visitas; tarda ~1 min en despertar | Sí, en cada reinicio o siesta. No hay discos gratis | **Plan B** |
| Koyeb | No: pide tarjeta y retiene 29 USD para verificarla | Sí, a la hora | Sí (sin discos en el plan gratis) | Descartado |
| Hugging Face Spaces | No: los Spaces con Docker ahora piden plan PRO (9 USD/mes) | — | — | Descartado |
| Fly.io | Sin tarjeta solo da 1 USD que vence en 7 días. Con tarjeta, 5 USD al mes | No | No | Descartado sin tarjeta |
| PythonAnywhere | Sí | No, pero hay que renovar la web a mano cada mes | No | Descartado: sin tareas siempre encendidas (el bot) y solo deja salir a una lista de sitios donde no está el SENAMHI |
| Google Cloud (Cloud Run o la máquina e2-micro) | No: exige cuenta de facturación con tarjeta | — | — | Descartado (decidimos no activar facturación) |
| Oracle Cloud "Always Free" | No: pide tarjeta para verificar identidad (no cobra) | No | No | Es la mejor máquina gratuita, pero pide tarjeta y hay que administrar un Linux a mano |

Comprobado al publicar (9 dic, cuenta de Eduardo): Railway dejó salir al servidor a Telegram, Gemini y Earth
Engine, y el servidor del SENAMHI sí responde a un servidor que está fuera del Perú.

---

## Paso 1 · Cuenta de servicio de Earth Engine

El pronóstico de lluvia sale de Earth Engine. En tu PC entras con tu cuenta de Google; el servidor no puede
abrir un navegador, así que necesita un "usuario robot" del proyecto `vigia-chosica`. Es gratis y no pide
activar facturación (el proyecto sigue en el nivel no comercial "Community": 150 horas de cómputo al mes, que
ahora comparten las PCs y el servidor).

1. Entra a <https://console.cloud.google.com> con tu cuenta y elige el proyecto **vigia-chosica** (arriba a la izquierda).
2. Menú ☰ → **IAM y administración** → **Cuentas de servicio** → **+ Crear cuenta de servicio**.
3. Nombre: `vigia-servidor`. Clic en **Crear y continuar**.
4. En "Otorgar acceso", agrega estos dos roles (escribe el nombre en el buscador de roles):
   - **Earth Engine Resource Viewer** (en español: Visualizador de recursos de Earth Engine)
   - **Service Usage Consumer** (Consumidor de Service Usage)
5. **Listo**. En la lista, haz clic en la cuenta nueva → pestaña **Claves** → **Agregar clave** → **Crear clave
   nueva** → **JSON** → **Crear**. Se descarga un archivo `.json`: **esa es la clave**.

Cuidados con ese archivo: no lo guardes dentro de la carpeta `vigia`, no lo subas a GitHub y no lo mandes por
chats de grupo. Si se pierde o se filtra, en esa misma pestaña se borra y se crea otra.

**Pruébala en tu PC antes de subirla** (PowerShell, en la carpeta del proyecto; cambia la ruta por la de tu archivo):

```powershell
$env:EE_SERVICE_ACCOUNT_JSON = Get-Content -Raw "C:\Users\TU_USUARIO\Downloads\vigia-chosica-xxxx.json"
uv run python scripts/ee_pronostico.py
Remove-Item Env:EE_SERVICE_ACCOUNT_JSON
```

Si termina con `✔ data/pronostico.json (44 sectores)`, la cuenta de servicio funciona. Si dice
`Earth Engine no aceptó la cuenta de servicio...`, lee el motivo: casi siempre falta uno de los dos roles
(espera un par de minutos después de agregarlos).

Si Google no te deja crear la clave ("la política de la organización lo impide"): pasa en cuentas de empresa o
de universidad, no en un Gmail personal. En ese caso avísanos: la alternativa es que una PC genere el
pronóstico y lo suba a git, como se hacía antes del 6 de diciembre.

## Paso 2 · Railway

> **Aviso.** Railway revisa sola tu cuenta de GitHub (antigüedad y actividad). Si no la da por verificada, la
> prueba queda "limitada" y el servidor **no puede salir libremente a internet**: no llegaría a Telegram ni a
> Gemini. No se puede pedir la verificación a mano. Si te pasa, usa el Plan B.

Los nombres de los botones pueden variar un poco: no pude abrir el panel porque hace falta una cuenta.

1. Entra a <https://railway.com> → **Login** → **GitHub**. Autoriza el acceso.
2. **New Project** → **Deploy from GitHub repo** → elige `SLAY-HACK-VIGIA`. Railway detecta el `Dockerfile` y
   empieza a construir (en el registro sale "Using detected Dockerfile!"). La primera vez tarda unos minutos.
   Mientras no pongas las variables, la web arranca sin bot y el chat no responde: es normal.
3. Haz clic en el servicio → pestaña **Variables** → agrega estas (los valores son los de tu `.env`; aquí no se
   escribe ninguno de verdad):

   | Variable | Qué va |
   |---|---|
   | `GEMINI_API_KEY` | La misma de tu `.env` |
   | `GEMINI_MODEL` | El mismo de tu `.env` |
   | `EE_PROJECT` | `vigia-chosica` |
   | `EE_SERVICE_ACCOUNT_JSON` | **Todo** el contenido del archivo `.json` del paso 1, de la primera llave `{` a la última `}` |
   | `TELEGRAM_BOT_TOKEN` | El token del bot oficial (lee el paso 5 antes) |
   | `TELEGRAM_BOT` | Opcional: el usuario del bot sin arroba |
   | `GOOGLE_CLIENT_ID` | Lo obtienes en el paso 3 |
   | `PORT` | `8000` |
   | `RAILWAY_RUN_UID` | `0` (hace falta para que la app pueda escribir en el disco de Railway) |

   Si el panel no deja pegar el JSON de varias líneas, pégalo en base64. Este comando lo deja en el
   portapapeles sin mostrarlo en pantalla:

   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\Users\TU_USUARIO\Downloads\vigia-chosica-xxxx.json")) | Set-Clipboard
   ```

4. **Disco para la base.** En el lienzo del proyecto: **+ Create** (o clic derecho) → **Volume** → conéctalo al
   servicio → **Mount path:** `/data`. La app ya está preparada para guardar la base en `/data/vigia.db`.
5. **Dirección pública.** En el servicio → **Settings** → **Networking** → **Generate Domain**. Si pregunta
   el puerto, escribe `8000`. Te da algo como `https://algo.up.railway.app`: esa es la dirección de VIGÍA.
   **Ojo (nos pasó el 9 dic):** si la dirección responde `502 Application failed to respond` aunque el registro
   diga que la web está en marcha, la dirección apunta a otro puerto (a nosotros nos puso `8080`). Se cambia
   ahí mismo, en **Networking**, con el lápiz al lado de la dirección: `8000`. No hace falta volver a desplegar.
6. Opcional: **Settings** → **Deploy** → **Healthcheck Path:** `/api/salud`.
7. Después de cambiar variables o agregar el disco, Railway vuelve a desplegar solo. Si no, botón **Deploy**.

Desde ese momento, **cada `git push` a `main` vuelve a desplegar** (el servidor se reinicia y el bot pierde
las conversaciones que tenía en memoria; las suscripciones no, porque están en el disco).

**En nuestro caso NO se despliega solo.** El repo es de la cuenta de GitHub de Jessica y Railway entró con la
de Eduardo: en **Settings → Source** sale "Could not load branches" y "Auto deploy unavailable". Después de cada
`git push` hay que entrar ahí y usar **Check for updates**. Lo que creemos que lo arregla (sin comprobar): que
Jessica instale la app de Railway en su GitHub y le dé acceso a ese repo.

**Apunta esta fecha:** las cuentas nuevas empiezan con una prueba de 30 días. Cuando termina, los servicios se
detienen: hay que entrar a **Plans**, pasar al plan **Free** y volver a desplegar. La nuestra empezó el 9 dic
(el panel decía "30 days or $4.99 left"): termina hacia el **8 de enero de 2027**, o antes si se gastan los 5 dólares.

## Paso 3 · Identificador de Google (para "Iniciar sesión con Google")

Es gratis y no pide facturación. Lo que se crea es un identificador **público** (se ve en la página); no es
una clave. Google también muestra un "secreto del cliente": VIGÍA no lo usa, no lo copies a ningún lado.

1. <https://console.cloud.google.com> → proyecto **vigia-chosica** → menú ☰ → **APIs y servicios** →
   **Pantalla de consentimiento de OAuth** (ahora se llama *Google Auth Platform*). Si te pide configurarla:
   nombre de la app `VIGÍA`, tu correo como contacto, público **Externo**.
2. En **Clientes** (o **Credenciales** → **Crear credenciales** → **ID de cliente de OAuth**) → tipo
   **Aplicación web**.
3. En **Orígenes autorizados de JavaScript** agrega, sin barra al final:
   - `https://algo.up.railway.app` (tu dirección pública del paso 2)
   - `http://localhost:8000`
   - `http://localhost` (Google pide los dos de localhost para probar en la PC)
4. **Crear**. Copia el **ID de cliente** (termina en `.apps.googleusercontent.com`) y ponlo en la variable
   `GOOGLE_CLIENT_ID` de Railway **y** en tu `.env`.
5. Para que pueda entrar cualquier persona (el jurado) y no solo tú: en **Público** → **Publicar la app**.
   Mientras diga "En pruebas" solo entran los correos que agregues a mano. Según la documentación de Google,
   una app que solo pide nombre y correo no necesita revisión.
   **Así fue el 9 dic:** el botón "Publicar app" sale apagado hasta llenar, en **Información de la marca**, la
   página principal (`https://algo.up.railway.app`) y la política de privacidad
   (`https://algo.up.railway.app/how-it-works#privacidad`). El logotipo se deja vacío: subir uno obliga a
   enviar la app a verificación. Con eso se publicó sin pedir revisión y quedó "En producción".

En tu PC, para probar el botón de Google abre la web con **`http://localhost:8000`** y no con
`http://127.0.0.1:8000`: Google solo acepta la dirección tal como la escribiste en el punto 3.

## Paso 4 · Comprobar que quedó bien

Cambia `algo.up.railway.app` por tu dirección.

**Estado al 9 dic** en `slay-hack-vigia-production.up.railway.app`: los puntos 1 a 5 están comprobados. Faltan
el 6 y el 7 (el bot que corre ahí es el de pruebas de Eduardo, `vigia_dev_edu_bot`) y el 8: el botón "Sign in
with Google" ya aparece en la ventana "Reportar", pero nadie ha iniciado sesión ni enviado una foto todavía.

1. `https://algo.up.railway.app/api/salud` → debe salir `{"ok":true,"capas":[...]}`.
2. `https://algo.up.railway.app/` → carga el mapa con los 44 sectores.
3. `https://algo.up.railway.app/api/datos` → espera un minuto y recarga: `horas_de_antiguedad` debe tener un
   número pequeño en los dos datos y `pendientes` debe quedar vacío (`[]`). Si "pronóstico de lluvia" se
   queda en `null`, falló Earth Engine (mira "Si algo falla").
4. En Railway → **Deployments** → **View logs** deben verse estas líneas: `[arranque] web: en marcha en el
   puerto 8000`, `[arranque] bot: en marcha` y `Bot corriendo`.
5. Hazle una pregunta al chat de la web (gasta 2 o 3 pedidos de Gemini): responde con fuentes y hora.
6. En Telegram: `/start` y luego `/suscribir Pedregal`.
7. **La prueba del disco:** en Railway reinicia el servicio (**Restart**) y manda `/riesgo` al bot. Si
   responde con tu zona sin preguntarte cuál, la base sobrevivió al reinicio. Si te pide la zona, el disco no
   quedó conectado (revisa el punto 4 del paso 2).
8. En la web publicada, entra a reportar con foto e inicia sesión con Google.

## Paso 5 · El bot en un solo sitio

Un token de Telegram solo puede **escuchar** desde un lugar. Cuando el bot oficial corra en Railway:

- No corran `uv run python bot/bot.py` con ese mismo token en ninguna PC (los dos se pelean por los mensajes y
  ninguno responde bien).
- En las PCs usen el token de un bot de pruebas en su `.env`, como dice `.env.example`.
- Si quieres publicar **solo la web** y dejar el bot en tu PC, agrega en Railway la variable `VIGIA_SIN_BOT`
  con valor `1`.

## Cuidar los 5 dólares

Railway cobra del crédito por minuto: memoria a 10 USD por GB al mes y procesador a 20 USD por núcleo al mes.
Medido en la PC, la web y el bot recién encendidos ocupan unos 170 MB entre los dos (184 MB dentro del
contenedor de Docker, medido el 9 dic en la PC de Eduardo; la web sola, 87 MB); si en el servidor se
mantienen por debajo de 300 MB, son entre 2 y 3 USD al mes más un poco de procesador. **No está medido en
Railway.** Los primeros días mira la página **Usage**:

- Si a mitad de mes llevas menos de 2,5 USD, vas bien.
- Si vas a pasarte: pon `VIGIA_SIN_BOT=1`. Según Railway, la web sola sí se duerme cuando nadie la visita y
  dormida no gasta; el bot pasa a tu PC.
- Si el crédito se acaba, la web y el bot se apagan hasta el siguiente ciclo. La base no se pierde.
- No corras en el servidor nada pesado (el modelo, las imágenes de satélite): eso es para las PCs.

## Si algo falla

| Lo que ves | Qué pasa | Qué hacer |
|---|---|---|
| En el registro: `bot terminó solo (código 1): se apaga todo`, una y otra vez | El bot no arranca (token mal copiado) y por diseño se lleva la web con él | Corrige `TELEGRAM_BOT_TOKEN`, o pon `VIGIA_SIN_BOT=1` para dejar la web arriba mientras tanto |
| En el registro: `Conflict: terminated by other getUpdates request` | El mismo token está escuchando en otra parte | Apaga el bot en la PC (paso 5) |
| `unable to open database file` o `Permission denied: '/data/vigia.db'` | La app no puede escribir en el disco | Falta la variable `RAILWAY_RUN_UID` = `0`, o el disco no está montado en `/data` |
| `/api/datos` deja "pronóstico de lluvia" en `null`; en el registro: `Earth Engine no aceptó la cuenta de servicio` | Clave borrada, falta un rol o `EE_PROJECT` no es el proyecto | Repite la prueba en tu PC del paso 1 |
| En el registro: `EE_SERVICE_ACCOUNT_JSON no trae la clave completa` | Se pegó solo un trozo del archivo | Pégalo entero, o usa el comando de base64 |
| "aviso del SENAMHI" falla siempre con `ConnectTimeout` | El servidor del SENAMHI a veces no contesta. Si no contesta **nunca** desde Railway, puede que no atienda a servidores de fuera del Perú (no lo pude comprobar) | Avísanos. La web lo marca como "desactualizado" a las 24 h y no inventa nada |
| La primera visita del día tarda o da error 502 | El servicio estaba dormido y está despertando | Recarga a los 10 segundos |
| El botón de Google dice que el origen no está permitido | La dirección no coincide con las del paso 3 | Cópiala exacta (con `https://`, sin barra final) y espera unos minutos |
| El chat dice "demasiadas preguntas" a todos a la vez | El servidor no está viendo la dirección real de cada visita | Avísanos: hay que revisar `FORWARDED_ALLOW_IPS` |
| Todo se apagó de golpe | Se acabó el crédito del mes o terminó la prueba de 30 días | Mira **Usage** y **Plans** |

Para volver a una versión anterior: en **Deployments**, los tres puntos del despliegue que funcionaba → **Redeploy**.

## Plan B · Render

Sirve el mismo `Dockerfile`. Úsalo si Railway no verifica tu cuenta o el crédito no alcanza.

1. <https://render.com> → entra con GitHub → **New** → **Web Service** → elige el repo.
2. **Language:** Docker. **Instance type:** **Free**.
3. **Environment variables:** las mismas del paso 2, **sin** `RAILWAY_RUN_UID` y sin `PORT` (Render pone el suyo).
4. **Health Check Path:** `/api/salud`. → **Create Web Service**. La dirección será `https://algo.onrender.com`
   (agrégala también a los orígenes de Google del paso 3).

Límites que hay que aceptar, tal como los dice Render:

- **Se duerme** a los 15 minutos sin visitas y tarda cerca de un minuto en despertar. Mientras duerme, **el bot
  no escucha ni manda avisos**.
- **La base se borra** cada vez que el servicio se duerme, se reinicia o se vuelve a desplegar: las
  suscripciones y los reportes se pierden. No hay discos en el plan gratis.
- Render puede reiniciar un servicio gratuito en cualquier momento. Hay 750 horas gratis al mes (alcanzan
  para un servicio encendido todo el mes).

Se puede evitar la siesta con un servicio gratuito de monitoreo que visite `/api/salud` cada 10 minutos (por
ejemplo UptimeRobot o cron-job.org; no los probé). Con eso el bot queda despierto, pero la base se sigue
borrando en cada reinicio. Para un jurado que solo abre la web, Render alcanza; para "la quebrada avisa" de
verdad, no.

## Si el bot no puede vivir en el servidor

La salida honesta, sin pagar nada:

- **Web publicada** (Railway o Render, con `VIGIA_SIN_BOT=1`): el jurado abre el mapa, el chat y la página
  del modelo cuando quiera.
- **Bot en la PC de la demo** (`uv run python bot/bot.py`), encendido mientras se graba y en las horas en que
  el jurado pueda probarlo.

Lo que se pierde, dicho claro: el bot solo responde con esa PC prendida, y la web publicada y el bot tendrían
**dos bases distintas**, así que un reporte hecho en la web publicada no avisaría a los suscriptores de
Telegram ni se vería en ella lo reportado por Telegram. Para el video eso no importa: se graba con la web y
el bot corriendo juntos en la PC, como hasta ahora. En Devpost hay que decirlo tal cual.

Otra opción que **no** está hecha: que el bot reciba los mensajes por "webhook" dentro de la misma web. Un
mensaje despertaría al servidor dormido, pero los avisos automáticos de cada 30 minutos no saldrían mientras
duerme, y obliga a cambiar `bot/bot.py` y `app/main.py` a días del cierre. No lo recomiendo ahora.

## Fuentes

Páginas oficiales, leídas el 7 de diciembre de 2026:

- Railway, plan Free (5 USD al mes, sin tarjeta, cuándo se duerme, prueba de 30 días y verificación de la
  cuenta): <https://docs.railway.com/pricing/free-plan>
- Railway, recursos por plan y tarifas (0,5 GB de memoria, disco de 0,5 GB, precios por GB y por núcleo):
  <https://docs.railway.com/pricing/plans>
- Railway, cómo decide que un servicio está inactivo: <https://docs.railway.com/deployments/serverless>
- Railway, discos (`RAILWAY_RUN_UID=0` para imágenes que no corren como administrador):
  <https://docs.railway.com/volumes/reference>
- Railway, Dockerfile: <https://docs.railway.com/builds/dockerfiles>
- Render, plan gratuito (siesta a los 15 min, disco que se borra, 750 horas): <https://render.com/docs/free>
- Koyeb, tarjeta obligatoria y límites de la instancia gratis: <https://www.koyeb.com/docs/faqs/pricing> y
  <https://www.koyeb.com/docs/reference/instances>
- Hugging Face, los Spaces con Docker piden plan de pago: <https://huggingface.co/docs/hub/spaces-overview>
- Fly.io, plan Free: <https://fly.io/docs/about/free-plan/>
- PythonAnywhere, cuentas gratuitas y lista de sitios permitidos:
  <https://help.pythonanywhere.com/pages/FreeAccountsFeatures/> y <https://www.pythonanywhere.com/whitelist/>
- Google Cloud, nivel gratuito (exige cuenta de facturación): <https://cloud.google.com/free/docs/free-cloud-features>
- Oracle Cloud, por qué pide tarjeta y qué da gratis: <https://www.oracle.com/cloud/free/faq/> y
  <https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm>
- Earth Engine, cuentas de servicio y roles: <https://developers.google.com/earth-engine/guides/service_account>
  y <https://developers.google.com/earth-engine/guides/access_control>
- Earth Engine, niveles no comerciales (150 horas al mes sin facturación):
  <https://developers.google.com/earth-engine/guides/noncommercial_tiers>
- Google, identificador para iniciar sesión (orígenes autorizados y localhost):
  <https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid>

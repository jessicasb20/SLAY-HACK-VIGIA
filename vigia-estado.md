# VIGÍA · SLAY HACKS: contexto del proyecto

> Actualizado: miércoles 9 de diciembre de 2026 (Lima). El detalle técnico al día está en `CLAUDE.md` del repo. Para continuar en otro chat: pega este archivo al inicio y di en qué paso estás (en Claude Code basta con abrir la carpeta del proyecto: lee `CLAUDE.md` solo).

## 0. Dónde estamos y por dónde seguir

**Estado al mié 9 dic.** Todo el código de las Fases 1, 2 y 3 está escrito y subido a GitHub, y pasan las 241 pruebas automáticas. La web ya no es solo un mapa: tiene el panel "Hoy", la ficha de cada sector, el reporte con foto desde la web, la página "Cómo funciona la IA", español e inglés, y ajustes de accesibilidad (detalle en la sección 4, "Web app completa"). También están el README final en inglés, el texto para Devpost (`docs/devpost.md`), 13 capturas de pantalla en inglés (`docs/capturas/`) y la guía para publicar gratis (`docs/despliegue.md`). Avance estimado: **alrededor de 80 %** (estimación, no una medida). Lo que falta ya no es código: son pruebas con personas y celulares de verdad, terminar de publicar (la web ya está en línea), el guion y el video.

**Cómo abrir las cosas (PowerShell, en la carpeta del proyecto):**

```powershell
uv sync                                  # una vez después de bajar los cambios (hay librerías nuevas)
uv run uvicorn app.main:app --reload     # la web: abrir http://localhost:8000 (dejar la ventana abierta; Ctrl + C para apagar)
uv run python bot/bot.py                 # el bot de Telegram, en otra ventana (en UNA sola PC a la vez)
uv run pytest                            # las pruebas automáticas (unos 15 segundos, no gastan Gemini)
```

Ojo: abrir la web con `localhost`, no con `127.0.0.1`. El botón "Iniciar sesión con Google" solo funciona en las direcciones registradas.

**VIGÍA ya está publicada (mié 9 dic, 20:11, Eduardo):** <https://slay-hack-vigia-production.up.railway.app>
- Está en Railway, en la cuenta de Eduardo (proyecto "sublime-ambition"), con la web y el bot juntos y un disco para la base.
- **Comprobado desde fuera:** la web carga en español e inglés, en tamaño de PC y de celular, sin errores; el aviso del SENAMHI y el pronóstico de lluvia se bajaron solos desde el servidor; el asistente respondió una pregunta de verdad en 3 segundos, con sus 6 fuentes; el QR de Telegram sale.
- **Lo que todavía no es lo definitivo:** el bot que corre ahí es el de pruebas de Eduardo (`vigia_dev_edu_bot`), no el oficial.
- **Reporte con foto desde la web, encendido (9 dic, noche):** Eduardo creó el identificador de Google y lo puso en Railway y en su `.env`. En la web publicada ya aparece el botón "Sign in with Google" dentro de "Reportar". Jessica necesita ese mismo identificador en su `.env` (no es secreto: se ve en la página). En la consola de Google la app quedó "En producción" (puede entrar cualquier cuenta, no solo las nuestras); Google no pidió revisión.
- **No probado en el servidor:** iniciar sesión con Google y mandar una foto de verdad, escribirle al bot, que la base sobreviva a un reinicio, y cuánto gasta de verdad al día.
- **Tres cosas para tener presentes:**
  - Es una prueba gratuita de 30 días o 5 dólares: se apaga hacia el **8 de enero de 2027**, o antes si se acaba el crédito. Si el jurado mira después, hay que pasarla al plan Free (pasos en `docs/despliegue.md`).
  - Los cambios **no se publican solos**: después de cada `git push`, entrar a Railway → Settings → Source → **Check for updates**. (Railway no puede engancharse al repo porque es de la cuenta de Jessica.)
  - Mientras el servidor esté encendido, Eduardo **no puede correr el bot en su PC** con ese mismo token (los dos se pelean por los mensajes). Y cualquiera con el enlace gasta la cuota diaria de Gemini, que es de todos.
- Un tropiezo que ya está en la guía: al principio la dirección respondía "502" porque Railway la había apuntado al puerto 8080; se cambió a 8000 y quedó.

**Cerrado el mié 9 dic por la tarde (Eduardo, en su PC):**
- **El servidor para publicar se armó por primera vez** (la "imagen de Docker") y se probó en la PC: la web carga, baja sola el aviso del SENAMHI, guarda la base en su disco y el asistente respondió una pregunta de verdad; con el bot de pruebas encendido dentro, los dos arrancan sin errores y ocupan 184 MB de memoria (la guía calculaba unos 170). Falta lo que solo se ve al publicar: el hosting mismo.
- **El "usuario robot" de Earth Engine ya existe y funciona** (paso 1 de `docs/despliegue.md`). Eduardo lo creó; con él, el servidor de prueba bajó solo el pronóstico de lluvia de los 44 sectores. El archivo de la clave está en la PC de Eduardo, fuera de la carpeta del proyecto, y no se sube a ningún lado: su contenido solo se pega en el panel de Railway. Si publica Jessica, Eduardo se lo pasa por un canal privado.
- **Fotos de inundación probadas:** 8 fotos más de licencia libre con Gemini de verdad, 8 de 8 (4 inundaciones, una de noche y movida; 4 de charcos o pista mojada de noche, que no deben avisar). Con las 12 anteriores son 20, todas bien. Siguen faltando fotos nuestras tomadas en el distrito.
- **Comparación para Devpost revisada** con fuentes públicas (sección 1). Se corrigieron dos frases de `docs/devpost.md`.
- **Decidido:** la capa "Probabilidad del modelo" ahora se llama **"Índice del modelo (por píxel)"**. Lo demás que esperaba respuesta se queda como está (panel "Hoy" abierto, 12 fotos por hora por conexión, foto de la galería, sin quechua ni aymara por ahora); Jessica puede cambiarlo.

**Lo siguiente, en este orden (todo esto lo tienen que hacer Jessica o Eduardo: son sus cuentas y sus celulares):**

1. **Probar el reporte con foto desde la web.** El identificador de Google ya está creado y puesto en Railway y en el `.env` de Eduardo (9 dic); Jessica tiene que poner el mismo en su `.env` como `GOOGLE_CLIENT_ID`. Sin eso la web no deja reportar y manda a Telegram. Después, probar un reporte de verdad desde `http://localhost:8000`: nunca se ha probado con una cuenta de Google real.
2. **Probar "la quebrada avisa" con dos celulares** (nunca se ha hecho de verdad). Con el bot y la web prendidos: en el celular de "abajo", `/suscribir Pedregal` (o escanear el QR de la ficha de Pedregal Alto en la web); en el de "arriba", mandar una foto tomada por uno mismo (no reenviada) y luego la ubicación de la parte alta de la quebrada Pedregal (-11.9221, -76.7023; falta comprobar que Telegram deja elegir el punto moviendo el pin). Debe llegar el aviso al celular de abajo y verse en la pestaña "Avisos" y en el mapa. Probar también que una foto reenviada y una de calle seca no avisan a nadie. Cada foto gasta cuota de Gemini.
3. **Probar la clasificación de fotos** con fotos propias tomadas en el distrito (calle mojada, de noche, borrosas): `uv run python scripts/probar_vision.py carpeta_con_fotos`. Con fotos de licencia libre ya va 20 de 20.
4. **Ver la web en un celular de verdad** (Android y, si se puede, iPhone). Solo se ha visto en la PC simulando un celular.
5. **Terminar de publicar** (la web ya está en línea desde el 9 dic, ver arriba). Falta: el identificador de Google en Railway (punto 1), decidir con Jessica cuándo se cambia el bot de pruebas por el oficial, escribirle al bot publicado (`/start`, `/suscribir Pedregal`) y la prueba del disco (reiniciar en Railway y mandar `/riesgo`).
6. **Guion de la demo y video** (no están hechos).
7. **Devpost:** copiar los textos de `docs/devpost.md`, subir las capturas y poner los enlaces del video y de la web. La comparación con SILVIA, Geoquebradas, SISMATE y Yape ya se volvió a comprobar el 9 dic.

**Esperan respuesta de Jessica** (el 9 dic Eduardo le pidió a Claude decidir y se dejaron como están; Jessica puede cambiarlas):
- Si le gusta la web así: ahora el panel "Hoy" sale abierto al entrar. Lo que Claude eligió sin preguntar está en la sección 4.
- Quechua y aymara: **no se agregaron.** El selector de idioma permite sumar un idioma con un solo archivo, pero un aviso mal traducido es peor que ninguno; hace falta que lo revise una persona que hable el idioma. Queda como "próximo paso" en Devpost.
- Dos cosas que Claude hizo por su cuenta en la Fase 2 y Jessica puede revertir: (a) `data/pronostico.json` y `data/senamhi/aviso_hoy.json` salieron de git, porque ahora cada PC los baja sola; (b) en "la quebrada avisa", un solo reporte pasa a "alerta comunitaria" solo si el aviso del SENAMHI es Nivel 3 o más.
- Dos elecciones del reporte web: máximo 12 fotos por hora desde una misma conexión, y se puede elegir una foto de la galería (en Telegram las reenviadas se rechazan; en la web no hay forma de saberlo).

**Para Eduardo, al bajar los cambios:** `git pull --rebase` y luego `uv sync` (hay tres librerías nuevas: para el código QR y para verificar la cuenta de Google). Si `git pull` se queja de los dos archivos de datos del día: `git checkout -- data/pronostico.json data/senamhi/aviso_hoy.json` y repetir el pull. (Hecho el 9 dic: bajó todo sin choques, pasan las 241 pruebas en su PC y usa su propio bot de pruebas.)

## 1. Qué es

**VIGÍA** es un asistente de IA que le dice a cualquier persona si su zona de **Lurigancho-Chosica** (Lima, Perú) está en riesgo de **huaico o inundación** en las próximas 48 horas, y qué hacer. Se usa desde la web o desde Telegram, responde con datos oficiales y satelitales citando la fuente, y recibe fotos de los vecinos. Con **"la quebrada avisa"**, una foto enviada aguas arriba se convierte en un aviso para los suscriptores aguas abajo de la misma quebrada.

- **Hackathon:** SLAY HACKS. **Plazo extendido:** la cabecera de Devpost marca el **viernes 25 dic 2026, 17:00 Lima** (5:00 pm EST), y las reglas dicen que manda esa fecha. El cuerpo de la página y las reglas todavía dicen 7 dic. **Meta del equipo: entregar el domingo 20 dic antes de las 12:00.** Congelar el código el **jueves 17 a las 20:00**.
- **Plan vigente (2 al 20 dic):** [VIGÍA · Plan del 2 al 20 de diciembre](https://claude.ai/artifact/KL27zMocuY1TwJpgo9JwPh). Resumen en la sección 5.
- **Equipo:** Jessica (egresada de Ingeniería de Sistemas, UTP) y Eduardo. Cada uno en su PC con Windows. Reparto base: Jessica, asistente, bot y web; Eduardo, Earth Engine, datos, métricas y pruebas. **Desde el 6 dic (decisión de Jessica): por ahora Jessica avanza las dos partes de la Fase 2**, hasta donde se pueda.
- **Criterios del jurado:** innovación 25 %, implementación técnica 25 %, impacto 20 %, IA y uso responsable 15 %, experiencia y presentación 15 %. El jurado es internacional: la entrega y el video van en inglés (o con subtítulos).
- **Pitch:** "Los avisos oficiales llegan de arriba hacia abajo. Los huaicos también. VIGÍA convierte la foto del vecino de arriba en un aviso para todos los de abajo." (Antes: "Los avisos oficiales existen, pero nadie le pregunta a un portal si su casa está en peligro. A VIGÍA sí.")

### Las funciones de IA
1. **Asistente VIGÍA** (principal): Gemini con llamadas a funciones. Nunca responde de memoria; usa herramientas del backend (`app/herramientas.py`): `riesgo_sector`, `aviso_vigente`, `pronostico_lluvia`, `punto_seguro`, `que_hacer`, `alerta`, `aguas_abajo`, `ubicar` y `reportes_cercanos` (lee los reportes de vecinos de las últimas 24 horas, del sector o de aguas arriba, siempre como "no verificado"). **Ya está en el repo** (`app/asistente.py`, `/api/chat` y la pestaña "Asistente" de la web; dom 6 dic).
2. **Reporte ciudadano con foto:** foto por Telegram → Gemini visión clasifica (huaico / inundación / nada, gravedad) → aparece en el mapa como "no verificado".
3. **La quebrada avisa (nueva):** el reporte se ubica en su quebrada y se avisa a los suscriptores de los sectores aguas abajo (`data/quebradas.geojson`, `data/aguas_abajo.json`). Reglas:
   - Sin aviso: Gemini dice "nada" o el punto está a más de 300 m de una quebrada (provisional).
   - Aviso de vecino (no confirmado): 1 reporte de huaico o inundación con gravedad media o alta.
   - Alerta comunitaria: 2 reportes de personas distintas en la misma quebrada en 30 min, o 1 reporte con aviso del SENAMHI vigente de Nivel 3 o más.
   - Salvaguardas: nunca dice "evacúa"; rechaza fotos reenviadas o sin ubicación; máximo 3 reportes por persona por hora; la misma quebrada no repite nivel antes de 20 min; no promete tiempos de llegada; todo queda registrado en SQLite.
4. **Mapa de riesgo con aprendizaje automático:** Random Forest en Google Earth Engine.
5. **Qué vio el satélite (antes: "detección de cambios"):** imágenes Sentinel-2 de después de 2017 y de marzo 2023 y de las mismas fechas del año anterior, más una capa de "cerros que reverdecieron". **No hay capa de daños:** la detección automática de lodo y agua no supera al azar (ver sección 4).

### Uso responsable (visible en la app)
- Cada respuesta cita la fuente y la hora del dato, y aclara que no reemplaza las alertas oficiales (SISMATE, Defensa Civil).
- Si no hay datos, lo dice. Ante una emergencia en curso: llamar a 105 (Policía), 116 (Bomberos), 115 (Defensa Civil).
- Las fotos quedan como "no verificado".
- Página "Cómo funciona la IA" con precisión, límites y datos usados.
- No se envían nombres ni teléfonos a Gemini (nivel gratuito).

### La demo (video de 3 min, modo "Repetición de marzo de 2023")
1. Mapa de Chosica coloreado por riesgo con lista de sectores.
2. Pregunta: "Vivo en Pedregal, ¿qué hago esta noche?" → riesgo, aviso SENAMHI, lluvia, punto seguro y qué llevar, con fuentes.
3. **La quebrada avisa con dos celulares:** Jessica manda una foto desde Pedregal alto y el celular de Eduardo, suscrito aguas abajo, recibe el aviso; el recorrido se dibuja en el mapa. Usar foto propia o con licencia libre, nunca de noticias.
4. Página "Cómo funciona la IA": imagen de satélite de 2023 junto al modelo, métricas, lo que VIGÍA no habría anticipado (18 mar 2023) y reglas contra falsas alarmas.

### En qué se diferencia de lo que ya existe (para Devpost)

Comprobado el 9 dic 2026 con una búsqueda en fuentes públicas (una sola pasada; los enlaces van al lado).

- **SILVIA (SENAMHI):** "Sistema de Monitoreo de Movimientos en Masa Potenciales generados por Lluvias Intensas". Emite el aviso de posible activación de quebradas, vigente 24 h, que se consulta en la [web del SENAMHI](https://www.senamhi.gob.pe/?p=aviso-activacion-quebrada) ([Caretas, 4 nov 2026](https://caretas.pe/sociedad/senamhi-asi-funciona-silvia-el-sistema-que-permite-anticipar-la-activacion-de-quebradas-en-peru/)). VIGÍA lo usa como fuente. No encontramos app ni notificaciones, pero no lo buscamos a fondo: no afirmar que no existen.
- **Geoquebradas (MINAM):** mapa público que estima el impacto a nivel nacional, regional, provincial y distrital a partir del aviso del SENAMHI; está a disposición de autoridades regionales y municipales y también de la ciudadanía ([El Peruano, 23 feb 2026](https://elperuano.pe/noticia/289779-geoquebradas-la-herramienta-digital-del-minam-para-ubicar-zonas-de-alto-riesgo-ante-huaicos)). Se presentó en junio de 2024 ([Andina](https://andina.pe/agencia/noticia-geoquebradas-para-sirve-plataforma-digital-del-minam-ante-activacion-quebradas-990767.aspx)); en febrero de 2026 solo se volvió a difundir (nuestras notas decían "feb 2026": estaba mal). Ninguna fuente menciona chatbot ni avisos a vecinos. VIGÍA baja a 44 sectores y responde preguntas.
- **SISMATE:** alertas del Estado por difusión celular (y SMS) a los celulares de la zona que define el INDECI, de una sola vía ([RM 896-2021-MTC](https://busquedas.elperuano.pe/dispositivo/NL/1992554-1)). No es "a todos los celulares".
- **Yape "Reporta tu emergencia" (10 nov 2026, dentro del botón "Siempre Listos"):** reportes ciudadanos que van a la comisión del Fenómeno El Niño del Midagri y, cuando corresponde, al INDECI ([El Peruano](https://elperuano.pe/noticia/308731-midagri-y-yape-se-unen-para-que-ciudadanos-reporten-emergencias-ante-fenomeno-el-nino)). Nada indica que los vecinos reciban algo de vuelta. En VIGÍA el aviso vuelve a los vecinos aguas abajo.
- **Algo parecido a "la quebrada avisa":** no encontramos ningún servicio peruano que reenvíe el reporte de un vecino a los de aguas abajo. Lo más cercano es AylluDamos (PCM, 2019; Trujillo y Chiclayo), que recoge reportes para las autoridades. En Devpost va como "we found no service...", no como "no existe".

## 2. Repositorio y entorno

- **Repo:** https://github.com/jessicasb20/SLAY-HACK-VIGIA (público). Eduardo es colaborador.
- **Carpeta local:** Jessica en `C:\Users\USUARIO\Documents\vigia`; Eduardo en `C:\Users\eduar\Documents\SLAY-HACK-VIGIA`.
- **Entorno:** `uv` con Python **3.12.16** fijado (`.python-version`, `uv.lock`). Las dos PCs tienen las mismas versiones.
  - Correr: `uv run python ...` y `uv run uvicorn app.main:app --reload` (web en http://localhost:8000).
  - Librerías nuevas: `uv add nombre`, nunca `pip install`.
  - Rutina: `git pull --rebase` → `uv sync` → trabajar → commit → push.
- **Secretos:** solo en `.env` (no se sube). Variables: `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.6-flash`, `TELEGRAM_BOT_TOKEN`, `EE_PROJECT=vigia-chosica`. Plantilla en `.env.example`. Opcionales: `GOOGLE_CLIENT_ID` (activa el reporte con foto desde la web), `TELEGRAM_BOT` (usuario del bot para el enlace y el QR), `VIGIA_DB` (otra base de datos, por ejemplo una aparte para ensayar la demo) y, solo en el servidor publicado, `EE_SERVICE_ACCOUNT_JSON` y `VIGIA_SIN_BOT`.
- **Claude Code:** `CLAUDE.md` tiene las reglas del proyecto y `.claude/settings.json` bloquea que lea o edite `.env`, que haga `git push --force` y que use `pip install`. Claude Code puede hacer commit y push normal sin preguntar (muestra antes `git status`); `git reset --hard` y `git push --force` siguen prohibidos sin permiso.
- **Herramientas:** FastAPI (backend), HTML + MapLibre GL JS 4.7.1 (web, sin frameworks), `earthengine-api`, `google-genai`, `python-telegram-bot` en modo polling (con su programador de tareas: tras bajar los cambios hay que hacer `uv sync`), shapely, SQLite (`vigia.db`: suscriptores, reportes y avisos enviados; cada PC tiene la suya y no se sube), `pytest` (`uv run pytest`, 241 pruebas), `segno` (código QR) y `google-auth` (verificar la cuenta de Google de quien reporta desde la web).

### Cuentas
- **Gemini:** clave de AI Studio. `gemini-3.8-flash` estuvo saturado (503), así que se usa `gemini-3.6-flash`. Siempre con timeout de 20 s, reintentos y modelos de respaldo (`gemini-3.6-flash` → `gemini-3.5-flash-lite`). google-genai lanza errores de **`httpx2`** (no `httpx`).
- **Earth Engine:** proyecto de Google Cloud `vigia-chosica`, registrado como **no comercial, nivel Community** (sin facturación). Eduardo tiene los roles *Editor de recursos de Earth Engine* y *Consumidor de Service Usage*.
- **Telegram:** bot oficial (Jessica, PC de la demo) y bot de pruebas de Eduardo. Un token no puede correr en dos PCs a la vez. Los registros de `httpx` están silenciados para que no se vea el token en la terminal (importante para grabar el video).

## 3. Estructura

```
app/main.py              FastAPI: sirve la web, la página "Cómo funciona la IA" y los endpoints /api/...
app/asistente.py         Asistente: Gemini pide herramientas, se ejecutan aquí y se juntan las fuentes
app/herramientas.py      Herramientas del asistente; solo leen data/
app/gemini.py            Llamada a Gemini con timeout, reintentos y modelos de respaldo (usarla siempre)
app/vision.py            clasificar_foto(): huaico / inundación / nada, gravedad, confianza
app/db.py                Base SQLite (vigia.db): suscriptores, reportes, avisos enviados, modo Repetición de cada chat
app/avisos.py            Reglas de "la quebrada avisa" y avisos cuando sube el nivel de alerta (decide; no envía)
app/actualizar.py        Baja solo el aviso del SENAMHI y la lluvia cuando están viejos (lo llaman la web y el bot)
app/reportes_web.py      Reporte con foto desde la web: verifica la cuenta de Google y aplica las mismas reglas que Telegram
app/telegram.py          Envía los avisos por Telegram; da el enlace y el código QR del bot
web/index.html           Mapa oscuro (MapLibre) con todo flotando encima: barra con aviso y lluvia, panel Sectores / Avisos / Capas, chat en un botón redondo; reportes de vecinos, quebradas, satélite, modo Repetición
web/inicio.js            Panel "Hoy", ficha del sector y ajustes (colores, letra, contraste, movimiento)
web/reportar.js          Ventana "Reportar con foto" de la web
web/comun.js             Lo que comparten las páginas: traducción, ajustes guardados, leer en voz alta
web/textos-en.js         Todos los textos de la web en inglés
web/como-funciona.html   Página "Cómo funciona la IA" (español e inglés)
docs/                    despliegue.md (guía para publicar gratis), devpost.md (texto para Devpost) y capturas/ (13 imágenes en inglés)
Dockerfile               Receta del servidor para publicar (web + bot); la usa el hosting
bot/bot.py               Bot de Telegram: preguntas al asistente, /suscribir, /riesgo, /baja, foto + ubicación, /repeticion, /hoy
pruebas/                 Pruebas automáticas (pytest), sin internet; preguntas.csv = las 30 preguntas; datos/ = copias fijas del aviso y la lluvia
scripts/
  descargar_osm.py, crear_sectores.py, descargar_ingemmet.py, descargar_espacios.py
  ee_tabla_entrenamiento.py, ee_modelo_riesgo.py, ee_espacios.py     modelo de riesgo y puntos seguros
  ee_pronostico.py               GFS a 48 h → data/pronostico.json (lo corre solo app/actualizar.py)
  ee_pronostico_historico.py     GFS de marzo 2023 y revisión del umbral de lluvia
  ee_quebradas.py                red de quebradas y sectores aguas abajo
  ee_cambios.py                  imágenes Sentinel-2 antes/después y reverdecimiento
  descargar_avisos_2023.py       avisos de lluvia del SENAMHI de marzo 2023
  descargar_aviso.py             aviso de quebradas del SENAMHI de HOY → data/senamhi/aviso_hoy.json (lo corre solo app/actualizar.py)
  probar_asistente.py            hace las 30 preguntas con Gemini de verdad → data/asistente_pruebas.json
  probar_gemini.py, probar_earthengine.py, probar_quebradas.py, probar_vision.py, verificar_entorno.py
  arrancar_servidor.py           enciende la web y el bot juntos en el servidor publicado
  ee_sesion.py                   deja que Earth Engine entre con una cuenta de servicio en el servidor
data/
  limite, barrios, colegios, salud, refugios, sectores, espacios_abiertos, puntos_seguros (.geojson)
  ingemmet/ (inventario, procesos, zonas_criticas)
  entrenamiento.csv / .geojson, variables_sectores.csv, riesgo.png, modelo_metricas.json
  quebradas.geojson, aguas_abajo.json, cauces_osm.geojson
  pronostico_marzo_2023.json, umbral_lluvia.json
  cambios.json, cambios/ (4 JPG y 2 PNG)
  que_hacer.json
  senamhi/avisos_marzo_2023.json
  pronostico.json y senamhi/aviso_hoy.json: NO están en git; cada PC los baja sola al abrir la web o el bot
  asistente_pruebas.json (resultado de las 30 preguntas)
```

## 4. Avance

Las **Fases 1, 2 y 3 tienen todo su código escrito** y en GitHub (9 dic), con 241 pruebas automáticas. Avance estimado de todo el proyecto: **alrededor de 80 %** (estimación, no una medida). Lo que falta son pruebas con celulares y cuentas de verdad, publicar la web, el guion y el video. En tiempo han pasado 8 de los 16 días hasta congelar el código (jue 17).

### Día 1 ✅
- Repo con FastAPI, mapa MapLibre, bot y entorno uv idéntico en las dos PCs.
- Datos OSM y 44 sectores. Población GHSL 2020 por sector: **231.565 personas** en total.
- Aviso SENAMHI del 1 dic: no cubría Lurigancho (solo Yauyos: Alis, Laraos, Tomas).

### Día 2 ✅
**INGEMMET (Jessica):**
- `inventario.geojson`: 432 puntos (270 flujos de detritos, 39 erosión fluvial, 5 inundación fluvial).
- `procesos.geojson`: 355 polígonos del mapa de procesos de Lima Este (junio 2022), con grado (Medio, Alto, Muy alto) y estado. Pesa 4 MB.
- `zonas_criticas.geojson`: 77 zonas con lo expuesto, la recomendación y el enlace al informe. Útil para el asistente.

**Tabla de entrenamiento (Eduardo):** `data/entrenamiento.csv`, con 2.675 puntos (1.175 positivos y 1.500 negativos).
- Positivos: INGEMMET zonas 541, INGEMMET inventario 314, Sentinel-2 100 + 100 (2017/2023), Sentinel-1 60 + 60.
- 9 variables: elevación, pendiente, área de drenaje y altura sobre el cauce (MERIT Hydro), distancia a quebrada, distancia a río (HydroSHEDS), fracción construida (GHSL 2020), agua histórica (JRC), lluvia ene-mar (CHIRPS).
- Fechas de los eventos: **2017** (Niño Costero): huaicos el 16 de enero (Pedregal, Rayos de Sol, Inka Kola) y del 15 al 17 de marzo (desborde del Huaycoloro en Huachipa, Cajamarquilla y Carapongo). **2023** (ciclón Yaku): del 12 al 18 de marzo (Huaycoloro el 12, quebradas de Chosica el 13 y 14, Pedregal el 18).
- Sentinel-2 de 2017 usa nivel 1C (`COPERNICUS/S2_HARMONIZED`), porque en Perú no hay nivel 2A antes de 2019.

**Web:** casillas para zonas e inventario del INGEMMET, ejemplos del modelo y espacios abiertos. La lista muestra personas por sector.

### Día 3 ✅ (terminado según el equipo, 2 dic)

**Parte A · Modelo (`scripts/ee_modelo_riesgo.py`).**
- Random Forest en Earth Engine (`smileRandomForest`, 200 árboles, `minLeafPopulation=3`, modo PROBABILITY), con 2.629 puntos sin duplicados.
- Validación cruzada **espacial** con bloques de 2 km (`StratifiedGroupKFold`, 5 grupos), midiendo con positivos del INGEMMET contra negativos.

| Versión | AUC espacial | Exactitud | Precisión | Exhaustividad |
|---|---|---|---|---|
| a) todo | 0,929 ± 0,015 | 0,861 | 0,786 | 0,845 |
| b) sin Sentinel | 0,940 ± 0,022 | 0,875 | 0,845 | 0,804 |
| c) sin frac_construida | 0,927 ± 0,015 | 0,853 | 0,770 | 0,846 |
| **d) sin ambos (elegida)** | **0,940 ± 0,020** | 0,875 | 0,850 | 0,800 |
| d) validación al azar | 0,953 ± 0,008 | 0,897 | 0,880 | 0,829 |

- **Números finales (corrida del 1 dic, 23:15; el 0,889 era de una corrida anterior y ya no vale):** modelo solo AUC 0,940 ± 0,020; modelo + regla de inundación 0,921 ± 0,016. "Donde vive gente" (negativos difíciles): modelo solo 0,870 ± 0,074; modelo + regla **0,829 ± 0,050**. Inundaciones del INGEMMET marcadas: 71 % → 88 %. Lo que se ve en el mapa es modelo + regla. Niveles: 4 sectores bajo, 15 medio, 25 alto.
- **Importancia de las variables:** elevación 20,6 %, área de drenaje 16,8 %, distancia al río 15,3 %, pendiente 14,5 %, altura sobre el cauce 14,3 %, distancia a quebrada 10,2 %, lluvia 8,4 %, agua histórica 0 %.
- **Riesgo por sector:** promedio de la probabilidad solo donde vive gente (frac_construida > 0,05). Es un **índice relativo 0-100**, nunca se muestra como "%" (hay 44 % de positivos en los datos, mucho más que en la realidad). Cada sector tiene `riesgo`, `nivel` y `factores`, y la API devuelve `riesgo_explicacion`.
- **Cortes decididos:** bajo < 0,3; medio 0,3 a 0,6; alto ≥ 0,6. Reparto antes del componente de inundación: 11 sectores bajo (68 mil personas), 9 medio (97 mil), 24 alto (66 mil).
- **Sectores con más riesgo:** La Rivera, Los Andenes Group, Emilio del Solar (87); Villa Chosicana, Brisas de California, Pedregal Alto (86); Nicolás de Piérola (85). Coinciden con las quebradas de las noticias.
- **Componente de inundación** (para Huachipa, Cajamarquilla y Carapongo, que salían "bajo"): reglas transparentes (altura sobre el cauce < 5 m y a menos de 500 m del Rímac o el Huaycoloro); el riesgo del sector es **el mayor entre huaico (modelo) e inundación**.
- `data/riesgo.png` (EPSG:3857, transparente por debajo de 0,3, opacidad 0,7) en la casilla "Índice del modelo (por píxel)" (hasta el 9 dic decía "Probabilidad del modelo"). El endpoint `/api/modelo` devuelve `modelo_metricas.json`, que incluye la sección `limites`.

**Parte B · Herramientas del backend (`app/herramientas.py`).**
- Cada respuesta trae `fuente`, `hora_dato` y `aviso_legal`. `ubicacion` es un nombre de sector o lugar, un id o "lat, lon" (la función que ubica se llama `buscar_sector`; si es ambiguo devuelve sugerencias).
- `/api/riesgo`, `/api/pronostico`, `/api/punto_seguro`, `/api/que_hacer`, `/api/alerta`, `/api/aviso`.
- Punto seguro: 468 espacios abiertos de OSM, 30 "aptos" (riesgo < 30, no inundables, a ≥ 100 m de una quebrada). En Chosica centro casi no hay aptos y la herramienta lo dice.
- `que_hacer.json`: texto literal de gob.pe, sin consejos propios.
- Alerta de 4 niveles: **normal / atención / alerta / alerta alta**. Hay detonante si hay aviso del SENAMHI vigente de Nivel 3 o más, o si la lluvia pasa del umbral. VIGÍA nunca emite "alarma".
- `probar_api.py` no está en el repo; hoy las comprobaciones son `uv run pytest` y `scripts/probar_quebradas.py`.

### Fase 1 · parte de Eduardo ✅ (jue 3 dic)

**Red de quebradas (`scripts/ee_quebradas.py`).**
- `data/quebradas.geojson`: 2 ríos y 176 quebradas dentro del distrito, 21 con nombre. Cauces de MERIT Hydro (cuenca ≥ 0,25 km²), corregidos con el trazo de OpenStreetMap donde existe (en Pedregal el de MERIT se desviaba unos 500 m).
- **126 de 176 "confirmadas"** por otra fuente (trazo de OSM, nombre, o zona de flujo de detritos del INGEMMET). Las otras 50, casi todas en la parte plana, no se dibujan ni reciben reportes.
- `data/aguas_abajo.json` y herramienta `aguas_abajo(ubicacion)` / `/api/aguas_abajo` ("lat, lon" o nombre de quebrada; `&recorrido=true` da la línea). Distancias provisionales: sector a < 250 m del cauce; punto a < 300 m.
- El recorrido se detiene en el Rímac; los sectores río abajo van aparte. Los km son distancia por el cauce, nunca tiempo de llegada.
- **Para la demo:** el sector "Pedregal Alto" está en la parte BAJA de la quebrada; la parte alta cae en "San Antonio". Reportar desde arriba (por ejemplo -11.9221, -76.7023) y suscribirse a Pedregal Alto, La Rivera o 3 de Octubre.
- Las quebradas son cauces secos casi todo el año: en una imagen de satélite solo se ve con agua el Rímac.

**Lluvia: GFS de marzo de 2023 y umbral (`scripts/ee_pronostico_historico.py`).**
- La regla anterior (el mayor entre el distrito y 15 km alrededor, ≥ 10 mm) se cumplía el **63 %** de los días de diciembre a abril: no servía.
- **Regla decidida (Eduardo, 3 dic): máximo dentro del distrito ≥ 15 mm en 48 h.** Se cumple el 6,3 % de los días (unos 9 por temporada). En marzo de 2023 pasa el 8, 9, 10, 12, 13 y 14 (el 12-14 dio 21,7 / 24,2 / 21,9 mm); no pasa del 15 al 18 (11,4 / 6,5 / 6,4 / 12,0).
- Con un solo episodio conocido no se puede medir una tasa de aciertos.

**Satélite (`scripts/ee_cambios.py`).**
- Las máscaras automáticas de lodo (Sentinel-2) y agua (Sentinel-1) **no distinguen nada**: del "lodo" solo 3 % (2017) y 7 % (2023) cae en zonas de huaico del INGEMMET, frente a 31 % por azar; el "agua" da 8-9 % frente a 9 %. No se muestran.
- **Decidido (Eduardo, 3 dic):** mostrar antes/después real. Cuatro imágenes Sentinel-2 en color real (después del evento y mismas fechas del año anterior, para que las sombras sean iguales) y la capa "cerros que reverdecieron" (solo laderas de 10° o más): 4 311 ha en 2017 y 3 301 ha en 2023. Indica dónde llovió, no daños.
- Esto respalda haber elegido la versión d del modelo (sin los puntos de Sentinel).

### Fase 1 · parte de Jessica ✅ (dom 6 dic)

**Asistente (`app/asistente.py`, `POST /api/chat`).**
- Gemini recibe 9 herramientas, pide las que necesita y responde solo con lo que devuelven. "Vivo en Pedregal, ¿qué hago esta noche?" pide `alerta` y `punto_seguro` y contesta con el sector, el riesgo, el aviso, la lluvia, el punto seguro y las recomendaciones oficiales.
- Las fuentes y la hora de cada dato las arma el servidor con lo que devolvieron las herramientas, no el modelo. La web las muestra debajo de cada respuesta, con enlaces.
- Antes de enviar el mensaje a Gemini se quitan teléfonos, correos y números de documento.
- Comprobación de números: cada número de la respuesta tiene que estar en los datos de las herramientas o en lo que escribió la persona. Si alguno no está, se le pide al modelo que corrija (una vez) y, si sigue, la web lo avisa en amarillo debajo de la respuesta. Nació de un error real: el modelo escribió "índice 78 de 10100". No detecta un número real puesto en el lugar equivocado.
- Tarda unos 3 a 5 segundos (con el modelo "pensando" lo mínimo; con más razonamiento tardaba 27 s). Si Gemini no responde, lo dice y muestra los teléfonos de emergencia.
- En el modo Repetición responde como en el día elegido y lo marca como SIMULACIÓN.

**Chat en la web.** (Desde el rediseño del 7 dic el chat se abre con el botón redondo de abajo a la derecha; antes era la pestaña "Asistente" del panel izquierdo.) Preguntas de ejemplo, fuentes con hora, botones de emergencia (115, 116, 105) siempre visibles. Lo que el asistente consulta se ve en el mapa: el sector, los espacios abiertos (verde = cumple, gris = "menos expuesto") y el recorrido de la quebrada.

**Las 30 preguntas (`pruebas/preguntas.csv`, `scripts/probar_asistente.py`).**
- Cada pregunta dice qué herramientas debe usar el asistente, qué debe decir y qué no puede decir. La revisión es automática y por palabras; por eso además hay que leer las respuestas.
- El domingo 6 se corrió 9 veces: 25, 26, 30, 29, 30, 30, 28, 30 y 24 de 30, ajustando entre una y otra el texto de instrucciones del asistente y la propia revisión. La meta del plan era 27 de 30.
- **Lo guardado en `data/asistente_pruebas.json` es la última corrida: 24 de 30.** Cinco de las seis fallas son preguntas que Gemini no respondió (error 429: cuota gratuita); la otra es real (en la pregunta de Pedregal no dijo el nivel de alerta) y ya tiene una regla nueva, **sin probar todavía con Gemini**. Hay que volver a correrla el lunes 7.
- Todas las respuestas las redactó el modelo de respaldo (`gemini-3.5-flash-lite`). Leyéndolas aparecieron errores que el puntaje no ve (una lista de mochila inventada, un número mal escrito); se corrigieron con reglas y con la comprobación de números. Aún salen frases torpes de vez en cuando, sin datos falsos.

**Cuota gratuita de Gemini (medido el 6 dic).** El modelo principal (`gemini-3.6-flash`) da solo 20 pedidos por día; el de respaldo, 500. Cada pregunta gasta 2 o 3 pedidos: el tope real es de unas 200 preguntas al día entre web, bot y pruebas, y se reinicia hacia las 03:00. El 6 dic empezó a fallar hacia las 22:10 y a las 22:42 ya no respondía nada (muestra los teléfonos de emergencia). **Decidido (Jessica, 6 dic): se sigue con el plan gratuito**, sin gastar en Google Cloud; la demo y las pruebas las hace solo el equipo. Consecuencia: hay que cuidar la cuota (las 30 preguntas, una vez al día como mucho; no correrlas el día de la grabación) y cada foto reportada también gasta un pedido.

**Aviso del SENAMHI de hoy, automático (`scripts/descargar_aviso.py`).**
- Baja el aviso de activación de quebradas del servidor de mapas del SENAMHI y lo guarda en `aviso_hoy.json`. Ya no hay que copiarlo a mano ni correrlo cada día: lo hace solo `app/actualizar.py` (ver la Fase 2, abajo).
- Hallazgo: el aviso no es "por distrito entero", son polígonos. El 6 dic había aviso "Nivel 2" en Ricardo Palma y Santa Eulalia (aguas arriba) y solo unas tiras en el borde de Lurigancho (0,3 % del distrito).
- Regla provisional: el aviso cuenta para el distrito si cubre al menos 1 %. Si no, se informa como aviso en el borde o en distritos vecinos, sin subir el nivel de alerta.
- **Decidido (Jessica, 6 dic): la alerta de VIGÍA sube desde el Nivel 3.** El aviso tiene tres niveles (2, 3 y 4). Con Nivel 2 VIGÍA dice que hay aviso, pero no sube su nivel de alerta; antes, con cualquier nivel, los 25 sectores de riesgo alto pasaban a "alerta alta". No está calibrado con eventos pasados (el SENAMHI no guarda el histórico). Además, una tira de nivel alto en el borde del distrito ya no le sube el nivel al aviso de todo el distrito.

### Adelantado de la Fase 2 (Eduardo, jue 3 dic)

- **`app/gemini.py`:** llamada a Gemini con timeout, reintentos y respaldo. El asistente debe usarla.
- **`app/vision.py`:** `clasificar_foto(bytes)` → tipo, gravedad, confianza, descripción y si parece captura. Quita los metadatos antes de enviar. Probado con 12 fotos de licencia libre (5 de lodo o huaico, 7 sin nada), todas bien; **falta probar inundación y las 20 fotos propias**. Tarda 4 a 11 s por foto.
- **Modo Repetición:** `?fecha=2023-03-13` o `?modo=repeticion_2023` en `/api/alerta`, `/api/pronostico`, `/api/aviso_vigente`; `/api/repeticion` lista los días. En la web, selector de día y cartel "SIMULACIÓN".
  - De 2023 solo queda el aviso meteorológico de lluvia (no el de activación de quebradas); cuenta como detonante desde naranja (regla provisional).
  - **El 18 de marzo de 2023 hubo huaicos y VIGÍA no habría tenido detonante.** La web lo dice; no esconderlo en el video.
- **Mapa:** clic en una quebrada dibuja el recorrido aguas abajo; el globo de un sector muestra su nivel de alerta; ya se ven los nombres de los sectores.
- **`pruebas/`:** 58 pruebas con `pytest`.

### Fase 2 · código escrito (dom 6 dic, noche; las dos partes) — falta probarlo con celulares

**Los datos del día se bajan solos (`app/actualizar.py`).**
- Ya no hay que correr nada cada día. Al abrir la web o prender el bot (y cada 30 minutos mientras el bot está prendido), VIGÍA mira si el aviso del SENAMHI tiene más de 3 horas o el pronóstico de lluvia más de 6, y si es así los vuelve a bajar. Tarda unos 10 segundos. Probado de verdad el 6 dic.
- Si la descarga falla (el SENAMHI no contesta, Earth Engine sin sesión), se queda el archivo viejo, las respuestas lo marcan como desactualizado y se reintenta a los 20 minutos.
- **Cambio en git:** `data/pronostico.json` y `data/senamhi/aviso_hoy.json` **ya no se suben** (están en `.gitignore`). Como ahora cada PC los baja sola, si siguieran en git chocarían en cada `git pull`. Las pruebas usan dos copias fijas en `pruebas/datos/`. A mano: `uv run python -m app.actualizar --forzar`.

**Bot de Telegram (`bot/bot.py`).**
- Preguntas libres: las responde el mismo asistente de la web, con las fuentes, la hora de cada dato, el aviso de números dudosos y el aviso legal. Los mensajes largos se parten.
- `/suscribir Pedregal` (o compartir la ubicación), `/riesgo`, `/baja`, `/repeticion 13`, `/hoy`.
- Foto y después ubicación = reporte. Rechaza fotos reenviadas, capturas de pantalla y fotos sin ubicación en 10 minutos; máximo 3 reportes por persona por hora.
- Cada 30 minutos revisa si subió el nivel de alerta de algún sector con suscriptores y les avisa una sola vez.
- De cada persona solo se guarda el número de su chat. No se guardan nombres, teléfonos ni fotos.

**"La quebrada avisa" (`app/avisos.py`, con la base `app/db.py`).** Aplica las reglas de la sección 1 tal cual. Además: no se avisa a nadie si Gemini no respondió; a quien reporta no se le manda su propio aviso; los reportes hechos en modo Repetición solo les llegan a quienes están en la misma simulación; solo se avisa a los sectores de la misma quebrada, no a los de río abajo. Los mensajes nunca dicen "evacúa", nunca dan tiempos de llegada y nunca llaman "seguro" a un lugar.

**Web.**
- Pestaña nueva **"Avisos"**: línea de tiempo de los avisos enviados (48 horas) y lista de reportes, con el motivo de cada decisión ("no se avisó porque la gravedad es baja").
- Los reportes salen en el mapa como **"no verificado"** (naranja = aviso de vecino, rojo = alerta comunitaria, gris = sin aviso). Al hacer clic se dibuja el recorrido aguas abajo y se marca el borde de los sectores que toca.
- El punto se publica redondeado (unos 100 m) y nunca sale el chat de quien reportó.
- `/api/reportes`, `/api/reportes/{id}/recorrido`, `/api/alertas`, `/api/datos`.

**Qué está probado y qué no.**
- Probado: 180 pruebas automáticas (reglas, bot, API, privacidad y la regla del Nivel 3, con Telegram y Gemini simulados); el bot se conecta a Telegram de verdad sin errores; la pestaña y el mapa revisados en el navegador con reportes de ensayo.
- **No probado:** el recorrido completo con dos celulares; la clasificación de fotos con Gemini dentro del bot (el 6 dic no quedaba cuota); fotos de inundación y las 20 fotos propias.

### Rediseño de la web (lun 7 dic, madrugada)

Jessica pidió una web moderna e interactiva, de estilo "centro de comando" oscuro (mandó una imagen de referencia; se usó solo como inspiración), con el chat en un circulito que se abre al hacer clic. Se rehízo `web/index.html` entero, sin cambiar lo que la app hace ni lo que dice.

- **Cómo se ve ahora:** el mapa ocupa toda la pantalla, en oscuro y con el relieve de los cerros. Arriba, una barra con el nombre, dos lecturas que se abren al tocarlas (aviso del SENAMHI y lluvia de 48 horas, con una barrita donde la raya del medio es el umbral de 15 mm), el selector de día de la Repetición y los teléfonos 115, 116 y 105. A la izquierda, un panel con tres pestañas: **Sectores** (buscador y lista ordenada por riesgo), **Avisos** y **Capas**. Abajo a la derecha, el **botón redondo del chat**.
- **En celular:** la barra va en dos filas, el panel sube desde abajo como una hoja y el chat se abre a pantalla completa (con los tres teléfonos también adentro).
- **Colores:** un solo color para lo que se toca (celeste, "el agua"); los colores cálidos se reservan para los datos (riesgo, avisos, reportes, emergencia y el amarillo de la simulación).
- **Lo que Claude eligió sin preguntar** (se puede cambiar): las quebradas se ven desde el inicio; colegios, salud y refugios ahora se prenden y apagan en "Capas"; verde, ámbar y rojo algo distintos para que se lean sobre fondo oscuro; la página usa tres servicios gratuitos nuevos, sin clave (letras de Google Fonts, mapa base de OpenFreeMap y relieve de Terrain Tiles); el mapa base anterior (CARTO) se descartó porque ahora pide clave y ponía una marca de agua.
- **Probado** en un navegador manejado por programa (Edge), en pantalla grande, mediana, tableta y celular: todo carga, nada se pisa, la lista, los avisos, las capas, la Repetición y el chat responden, y si el mapa base nuevo no contesta sale uno de respaldo. Las 180 pruebas automáticas pasan.
- **No probado:** las respuestas del chat en esa revisión eran de mentira (no quedaba cuota de Gemini); no se ha visto en un celular de verdad ni en iPhone.

### Web app completa, documentación y hosting (lun 7 – mié 9 dic)

Jessica preguntó por qué la web era "solo un mapa" y pidió una web app más completa. Eligió: entrada guiada y ficha del sector, reportar con foto desde la web (con cuenta de Google, avisando aguas abajo con las mismas reglas que Telegram y sin guardar las fotos), resumen de hoy, que se vea cuánto acierta el modelo, que se sepa cómo suscribirse a Telegram, y ajustes de accesibilidad. Todo gratis.

- **Las 30 preguntas del asistente:** corrida del 7 dic con Gemini de verdad, **29 de 30**.
- **Panel "Hoy"** (es lo primero que se ve): "¿Dónde vives?" (nombre del barrio o ubicación del celular), cómo está hoy el distrito (si algo sube la alerta, cuántos sectores y personas hay en cada nivel), cuánto acierta el modelo, y cómo recibir avisos por Telegram (enlace y código QR).
- **Ficha del sector:** nivel de alerta de hoy con sus razones, índice de riesgo del terreno y por qué, lluvia pronosticada en el sector, personas que viven ahí, qué hacer (texto oficial), espacios abiertos cercanos y reportes de vecinos. Se puede escuchar, guardar como "mi sector" y compartir por enlace o WhatsApp. El enlace y el QR de la ficha abren el bot y suscriben a ese sector con un toque.
- **Reportar con foto desde la web:** la persona entra con su cuenta de Google, toma o elige la foto y da su ubicación (la del celular o marcando el punto en el mapa). Aplica las mismas reglas que Telegram y avisa a los suscriptores de aguas abajo. La foto no se guarda. De la persona solo queda un código que no permite saber quién es (ni nombre ni correo). Si no está puesto `GOOGLE_CLIENT_ID`, la web manda a reportar por Telegram.
- **Página "Cómo funciona la IA"** (`/como-funciona`): qué es y qué no es VIGÍA, cuánto acierta el modelo explicado sin jerga, cómo se hizo, qué vio el satélite, cuándo sube la alerta, la prueba con marzo de 2023 día por día (incluido el 18 de marzo, que VIGÍA no habría anticipado), el asistente, "la quebrada avisa", privacidad, límites y créditos. Los números los lee de los archivos del proyecto.
- **Español e inglés** en toda la web (botón ES / EN). El texto oficial de "qué hacer" se queda en español porque es una cita.
- **Ajustes** (botón de arriba a la derecha): colores para daltonismo (azul, amarillo y rojo), letra normal, grande o enorme, contraste alto y menos movimiento. Se guardan solo en el navegador.
- **Bot:** al entrar desde el enlace o el QR de un sector, suscribe a ese sector.
- **Hosting preparado, sin publicar:** `Dockerfile`, `scripts/arrancar_servidor.py` (web y bot juntos), Earth Engine con cuenta de servicio y la guía `docs/despliegue.md` (Railway gratis como recomendado, Render como plan B).
- **Documentación:** README final en inglés (incluye cómo se entrenó y probó el modelo), `docs/devpost.md` y 13 capturas en inglés.
- **Lo que Claude eligió sin preguntar** (se puede cambiar): el panel "Hoy" sale abierto al entrar en todos los tamaños; en inglés los avisos del SENAMHI se llaman "warning" y los mensajes de VIGÍA a los vecinos "notice"; la capa "Probabilidad del modelo" en inglés dice "Model score (per pixel)".

**Qué está probado y qué no.**
- Probado: 241 pruebas automáticas (con Gemini, Telegram y Google simulados); la web en un navegador manejado por programa (Edge), en tamaños de PC, tableta y celular, en los dos idiomas y con cada ajuste de accesibilidad; dos preguntas de verdad al asistente desde el chat de la web; el reporte con foto de punta a punta en un servidor de ensayo, con la cuenta de Google, la revisión de la foto y el envío por Telegram simulados.
- **No probado:** el inicio de sesión con una cuenta de Google de verdad; la revisión de una foto enviada desde la web con Gemini de verdad; dos celulares; un celular de verdad, iPhone o lector de pantalla; conexiones lentas; armar y publicar el servidor.
- **Límites que conviene saber:** la misma persona reportando por Telegram y por la web cuenta como dos personas (podría llegar sola a "alerta comunitaria"); las capturas de reportes de `docs/capturas/` son de ensayo.

### Lo que falta

- **Pruebas con personas:** identificador de Google y un reporte real desde la web; dos celulares (reportar desde -11.9221, -76.7023 y suscribirse a Pedregal Alto, La Rivera o 3 de Octubre); `vision.py` con fotos propias del distrito; ver la web en un celular de verdad.
- **Terminar de publicar** (`docs/despliegue.md`). La web ya está en línea en Railway desde el 9 dic; faltan el identificador de Google (paso 3), el bot oficial y las pruebas del bot y del disco en el servidor (paso 4, puntos 6 a 8).
- **Guion de la demo, video y envío a Devpost** (el texto ya está en `docs/devpost.md`).
- **Pendientes sueltos:** el guion del video todavía cita AUC 0,889 y "radar de 2023" (los números buenos están en el README y en la página "Cómo funciona la IA").

## 5. Plan del 2 al 20 de diciembre (resumen)

Detalle día por día y por persona en [VIGÍA · Plan del 2 al 20 de diciembre](https://claude.ai/artifact/KL27zMocuY1TwJpgo9JwPh).

| Fase | Fechas | Qué se hace | Listo cuando |
|---|---|---|---|
| 1 · Núcleo de IA | mié 2 – dom 6 | Asistente con function calling, chat web, 30 preguntas de prueba; `quebradas.geojson` y `aguas_abajo.json`; capas de detección de cambios; GFS de marzo 2023 y umbral de 10 mm | "Vivo en Pedregal…" responde con fuente y hora; ≥ 27 de 30 preguntas bien |
| 2 · Telegram y "la quebrada avisa" | lun 7 – dom 13 | SQLite, suscripción por zona, preguntas en el bot, `app/vision.py`, la quebrada avisa, avisos diarios automáticos, recorrido aguas abajo en el mapa, modo Repetición en bot y web, `pytest` | Una foto desde Pedregal alto hace vibrar el celular suscrito aguas abajo; una foto reenviada o de calle seca no avisa a nadie |
| 3 · Transparencia, diseño y despliegue | lun 14 – jue 17 | Página "Cómo funciona la IA", web en celular y botón ES/EN, atribuciones de datos, hosting gratuito de web y bot, README en inglés; congelar jue 17 a las 20:00 | Enlace público funcionando, README instalable desde cero, demo 3 veces sin errores |
| 4 · Video y entrega | vie 18 – dom 20 | Guion y grabación (OBS, dos celulares), edición con subtítulos en inglés, YouTube no listado, texto de Devpost en inglés con comparación frente a SILVIA, Geoquebradas, SISMATE y Yape | Enviado el dom 20 antes de las 12:00 |

**Opcional, solo si sobra tiempo:** prueba con vecinos reales de Lima Este, dejarlo funcionando en temporada de lluvias, comparar con Geoquebradas (automatizar el aviso del SENAMHI ya está hecho). Próximos pasos para Devpost: WhatsApp y avisos en quechua (con validación de hablantes).

## 6. Decisiones y avisos importantes

- `FAO/GAUL/2015/level2` en Perú es nivel **provincia**: para recortar el distrito se usa `data/limite.geojson`.
- Earth Engine calcula una vez y guarda archivos en `data/`; la web y el bot solo leen esos archivos.
- Los datos (OSM, INGEMMET, Earth Engine) los genera **una sola persona** y los sube; la otra hace `git pull`. Excepción: el aviso del SENAMHI y el pronóstico de lluvia de hoy, que cada PC baja sola y no van a git.
- OSM casi no tiene refugios en Chosica, así que el punto seguro sale de los espacios abiertos y no es oficial.
- overpass-api.de dio un certificado vencido; el servidor de respaldo funcionó. El servidor del INGEMMET necesita `truststore` por su certificado intermedio.
- No mostrar el token de Telegram ni el `.env` en capturas ni en el video.
- Para ver la web sin capturas, Claude Code puede abrirla con el Edge instalado en modo sin ventana (Playwright; receta en `CLAUDE.md`).
- Los ids de quebradas (Q001...) cambian si se regeneran: buscar por nombre o coordenadas.
- El aviso del SENAMHI (`data/senamhi/aviso_hoy.json`) se actualiza solo al usar la web o el bot. Si pasan más de 24 horas sin actualizar (por ejemplo, el servidor del SENAMHI no responde), el asistente dice que el aviso está desactualizado. Para comparar a mano: senamhi.gob.pe/mapas/mapa-quebradas/index.php.
- Un token de Telegram no puede correr en dos PCs a la vez: para la demo, el bot corre en una sola PC.
- Citar en la web y el README todas las fuentes de datos (OSM con "© OpenStreetMap contributors", INGEMMET, Copernicus, GHSL, CHIRPS, MERIT Hydro, HydroSHEDS, JRC).

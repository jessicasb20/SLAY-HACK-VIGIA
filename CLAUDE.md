# VIGÍA — instrucciones para Claude Code

Proyecto para el hackathon SLAY HACKS (plazo extendido: Devpost marca el 25 dic 2026, 17:00 Lima; meta del equipo: entregar el dom 20 dic antes de las 12:00 y congelar el código el jue 17 a las 20:00). Asistente de IA que dice si una zona de Lurigancho-Chosica (Lima, Perú) está en riesgo de huaico o inundación en las próximas 48 h y qué hacer. Equipo: Jessica y Eduardo, cada uno en su PC con Windows.

## Reglas que no se rompen

1. **Secretos.** Nunca leas, muestres, edites ni subas `.env`. Las variables que existen están en `.env.example` (`GEMINI_API_KEY`, `GEMINI_MODEL`, `TELEGRAM_BOT_TOKEN`, `EE_PROJECT`). El código las lee con `python-dotenv`. Si hace falta una variable nueva, agrégala a `.env.example` con un valor de ejemplo y avísame para que yo la llene en mi `.env`. No pongas claves en el código, en logs ni en mensajes de commit. No cifres ni muevas `.env`. Jessica y Eduardo se pasan el archivo `.env` entre ellos por un canal privado (WhatsApp, Drive privado), nunca por git.
2. **Entorno idéntico en las dos PCs.** Usa solo `uv`:
   - Correr: `uv run python ...` / `uv run uvicorn app.main:app --reload`
   - Agregar librería: `uv add nombre` (nunca `pip install`, nunca editar `uv.lock` a mano).
   - Pruebas: `uv run pytest` antes de cada push (tardan 2 segundos).
   - Python fijado en 3.12 (`.python-version`). No lo cambies.
   - No subas `.venv/`. No cambies `.gitignore` para incluir `.env` o `.venv`.
3. **Terminal:** Windows PowerShell. Da comandos para PowerShell, no para bash.
4. **Correr cosas:** puedes correr sin preguntar todo lo que el proyecto necesite: scripts, servidor, bot, pruebas y Earth Engine. Los archivos de `data/` deben ser iguales en ambas PCs: si vuelves a generar alguno (`descargar_osm.py`, `crear_sectores.py`, Earth Engine), avisa qué cambió y súbelo para que el otro lo baje con `git pull`.
5. **Git:** puedes hacer commit y `git push` normal sin preguntar. Antes de cada commit, muestra `git status` y confirma que no aparecen `.env` ni `.venv`. `git reset --hard` y `git push --force` siguen prohibidos sin preguntarme.

## Estructura

```
app/main.py        FastAPI: sirve web/index.html y /api/capas, /api/sectores, /api/aviso, /api/modelo y las herramientas
app/herramientas.py  Funciones que usa el asistente (riesgo, aviso, lluvia, punto seguro, qué hacer, alerta, aguas abajo); solo leen data/
app/gemini.py      Llamada a Gemini con timeout, reintentos y modelos de respaldo: generar(contents, config). Úsala siempre
app/vision.py      clasificar_foto(bytes): huaico / inundación / nada, gravedad, confianza (Gemini visión)
web/index.html     Mapa con MapLibre GL JS 4.7.1 (sin frameworks ni compilación)
pruebas/           Pruebas automáticas: uv run pytest (no usan internet ni Gemini)
bot/bot.py         Bot de Telegram, python-telegram-bot en modo polling
scripts/           Descarga de OSM, sectores, pruebas de Gemini/Earth Engine, verificar_entorno.py
data/              GeoJSON (limite, barrios, colegios, salud, refugios, sectores) y data/senamhi/aviso_hoy.json
data/ingemmet/     Peligros geológicos del INGEMMET: procesos (polígonos), inventario y zonas_criticas (puntos)
.claude/settings.json   Permisos de Claude Code: bloquea leer/editar .env, pip install y git push --force
vigia-estado.md    Resumen del proyecto en lenguaje llano (qué es, avance, qué falta): para retomar en otro chat
```

## Convenciones

- Todo en Python. Código simple que los dos puedan leer; comentarios y mensajes al usuario en español.
- README, textos de Devpost y la UI pública del video: en inglés (el jurado es internacional).
- Gemini (librería `google-genai`): siempre con timeout (`types.HttpOptions(timeout=20_000)`), reintentos y modelos de respaldo ante 429/500/503/504: `GEMINI_MODEL` → `gemini-3.6-flash` → `gemini-3.5-flash-lite`. Atrapa `errors.APIError` y `httpx2.TransportError`, no `Exception` (ojo: `google-genai` usa `httpx2`, no `httpx`; con `httpx.TransportError` los cortes de red no se atrapan). El SDK manda ese timeout al servidor como plazo: si el modelo tarda más de 20 s responde 504 (no es que el modelo no exista), así que 504 se trata igual que 503. Con 404 (modelo no disponible para la clave) se pasa al siguiente sin reintentar. Ejemplo de referencia: `scripts/probar_gemini.py`.
- No enviar nombres ni teléfonos de usuarios a Gemini (nivel gratuito).
- Cada respuesta del asistente cita fuente y hora del dato y aclara que no reemplaza alertas oficiales.
- Earth Engine calcula una vez y guarda GeoJSON en `data/`; la web y el bot solo leen esos archivos.
- Para ver la web sin que nadie mande capturas: con el servidor corriendo, un script de Playwright con el Edge instalado (`uv run --with playwright python script.py`, `p.chromium.launch(channel="msedge", headless=True, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])`). El mapa es la variable global `mapa` (`page.evaluate("mapa.jumpTo(...)")`). Playwright no está en el proyecto a propósito.
- Ojo: `FAO/GAUL/2015/level2` en Perú es nivel provincia; para recortar el distrito usa `data/limite.geojson`.
- Ejemplos de huaicos (INGEMMET, revisado 1 dic): servidor `https://geocatmin.ingemmet.gob.pe/arcgis/rest/services`, consulta `/<servicio>/MapServer/<n>/query` con `f=geojson`. Dentro del distrito hay:
  - `SERV_PELIGROS_GEOLOGICOS/7` (polígonos fotointerpretados, jun 2022): 268 de flujo de detritos (28 km², 11,5 % del distrito), 6 de inundación fluvial. Es la mejor fuente para entrenar.
  - `SERV_PELIGROS_GEOLOGICOS/0` (inventario, puntos): 377, de ellos 270 flujos de detritos.
  - `SERV_PERU_ALERTA/1` (zonas críticas, puntos): 77.
  - Son zonas mapeadas, no eventos con fecha: sirven para susceptibilidad, no para saber qué pasó en marzo de 2017 o 2023.
  - `SERV_PERU_ALERTA/5` (activación de quebradas) solo guarda el último aviso, no el archivo de marzo 2023.
  - Ese servidor no envía el certificado intermedio: con `httpx2` hay que usar `verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` (nunca `verify=False`).
  - Ya están descargadas en `data/ingemmet/` con `scripts/descargar_ingemmet.py`: `procesos.geojson` (355 polígonos), `inventario.geojson` (432 puntos) y `zonas_criticas.geojson` (77 puntos). Los huaicos son los de `tipo` = "Flujo de detritos".

## Plan

Plan del 2 al 20 de diciembre (reemplaza al de 7 días). Reparto base: Jessica, asistente, bot y web; Eduardo, Earth Engine, datos, métricas y pruebas. Función nueva: "la quebrada avisa" (un reporte con foto aguas arriba avisa a los suscriptores de los sectores aguas abajo de la misma quebrada; nunca dice "evacúa" ni promete tiempos de llegada).

| Fase | Fechas | Objetivo |
|---|---|---|
| 1 · Núcleo de IA | mié 2 – dom 6 | Asistente con llamadas a funciones y chat web, 30 preguntas de prueba; red de quebradas y `aguas_abajo`; capas de detección de cambios; GFS de marzo 2023 y umbral de 10 mm |
| 2 · Telegram y "la quebrada avisa" | lun 7 – dom 13 | SQLite, suscripción por zona, `app/vision.py`, reglas de escalamiento, avisos diarios, recorrido aguas abajo en el mapa, modo Repetición, `pytest` |
| 3 · Transparencia y despliegue | lun 14 – jue 17 | Página "Cómo funciona la IA", web en celular y ES/EN, atribuciones, hosting, README. Congelar jue 17 a las 20:00 |
| 4 · Video y entrega | vie 18 – dom 20 | Video de 3 min con subtítulos en inglés, texto de Devpost, enviar el dom 20 antes de las 12:00 |

## Estado (actualizado jue 3 dic, noche: días 1 a 3 terminados; fase 1 en curso)

- Hecho: entorno con `uv`; `scripts/probar_gemini.py` responde con `gemini-3.6-flash` (la clave funciona).
- Hecho: repo git propio dentro de `vigia/` (rama `main`) con el primer commit.
- Hecho: repo en GitHub, `https://github.com/jessicasb20/SLAY-HACK-VIGIA` (`origin`), con el primer push.
- Hecho: Eduardo invitado como colaborador y con el `.env` de Jessica (enviado por WhatsApp).
- Hecho: Eduardo ya clonó, corre Earth Engine en su PC y sube cambios. Falta confirmar que usa el token de su propio bot de prueba.
- Hecho: `data/` ya tiene los 6 GeoJSON (limite, barrios, colegios, salud, refugios, sectores), incluidos en el primer commit.
- Hecho: `TELEGRAM_BOT_TOKEN` en el `.env` de Jessica; Telegram lo acepta (bot de prueba `@vigia_chosica_bot`).
- Hecho: `.env` de Jessica completo (`EE_PROJECT=vigia-chosica`); `verificar_entorno.py` dice "Todo listo".
- Hecho (día 1): el mapa carga con las 6 capas y los 44 sectores; el bot arranca y conecta con Telegram.
- Hecho: Earth Engine responde en la PC de Jessica (`scripts/probar_earthengine.py`: 858 m en Chosica).
- Hecho: Jessica le dio acceso a Eduardo al proyecto `vigia-chosica` de Google Cloud.
- Hecho: ejemplos de huaicos del INGEMMET descargados en `data/ingemmet/` (268 polígonos de flujo de detritos).
- Hecho (día 2, Eduardo): `scripts/ee_tabla_entrenamiento.py` → `data/entrenamiento.csv` (positivos del INGEMMET y Sentinel, negativos al azar); capas en el mapa; población por sector.
- Hecho (día 3, modelo; Eduardo + Jessica, corrida final 1 dic 23:15 en la PC de Jessica): `scripts/ee_modelo_riesgo.py`. Random Forest en Earth Engine, validación espacial por bloques de 2 km, versión d (sin Sentinel y sin `frac_construida`). Cortes de nivel 0,3 / 0,6. El riesgo es un índice relativo 0-100, nunca "%".
  - Regla de inundación APLICADA: píxel inundable = a < 5 m sobre el cauce y a < 500 m de un cauce con > 100 km² de cuenca (Rímac, Huaycoloro); riesgo del píxel = mayor(modelo, 0,8). El 0,8 lo elegimos nosotros (constante `INUND_VALOR`, dicho en "limites").
  - Números (todos por grupos de la validación espacial): modelo solo AUC 0,940 ± 0,020; modelo + regla 0,921 ± 0,016. "Donde vive gente" (negativos difíciles): modelo solo 0,870 ± 0,074; modelo + regla 0,829 ± 0,050. Inundaciones del INGEMMET marcadas: 71 % → 88 %. Lo que se ve en el mapa es modelo + regla: en la página "Cómo funciona la IA" mostrar esos dos y el del modelo solo al lado.
  - Niveles: 4 bajo / 15 medio / 25 alto. Cada sector tiene `riesgo`, `riesgo_modelo`, `pct_inundable`, `peligro_principal` ("huaico" o "inundación"; 6 sectores de Huachipa son de inundación) y `factores`.
- Hecho (día 3, backend; Jessica): `app/herramientas.py` con `riesgo_sector`, `aviso_vigente`, `pronostico_lluvia`, `punto_seguro`, `que_hacer` y `alerta`; endpoints `/api/riesgo`, `/api/pronostico`, `/api/punto_seguro`, `/api/que_hacer`, `/api/alerta` (todos con `?ubicacion=` = nombre de sector o lugar, id o "lat, lon").
  - `scripts/ee_pronostico.py` → `data/pronostico.json` (GFS, 48 h). Hay que correrlo para actualizar; si el periodo ya pasó, la herramienta lo marca `desactualizado`.
  - `scripts/ee_espacios.py` → `data/puntos_seguros.geojson`: 468 espacios abiertos de OSM, 30 "aptos" (riesgo < 30, no inundables, a ≥ 100 m de una quebrada). En Chosica centro casi no hay aptos: `punto_seguro` lo dice y da aparte los "menos expuestos", sin presentarlos como seguros.
  - `data/que_hacer.json`: texto literal de gob.pe (PCM: huaicos 37566, inundaciones 37568; teléfonos gob.pe/547). No agregar consejos propios.
  - Alerta de 4 niveles: normal / atención / alerta / alerta alta. Hay detonante si el SENAMHI tiene aviso vigente para el distrito o si el máximo pronosticado DENTRO del distrito llega a 15 mm en 48 h (`UMBRAL_LLUVIA_MM`; decidido el 3 dic con `data/umbral_lluvia.json`, ver abajo). VIGÍA nunca emite "alarma".
- Ojo: "Rayos de Sol" no aparece en INGEMMET ni en OSM. "Quirio" cae en el sector La Esperanza y "Carossio" en San Antonio (por los registros del INGEMMET).
- Falta (fase 1, Jessica): asistente con Gemini llamando a las funciones de `app/herramientas.py` y chat en la web.
- Hecho (jue 3 dic, Eduardo): red de quebradas para "la quebrada avisa". `scripts/ee_quebradas.py` → `data/quebradas.geojson` (2 ríos y 176 quebradas, 21 con nombre; solo los cauces que corren dentro del distrito) y `data/aguas_abajo.json` (sectores junto a cada cauce, de arriba hacia abajo). Herramienta `aguas_abajo(ubicacion)` y endpoint `/api/aguas_abajo?ubicacion=` ("lat, lon" o nombre de quebrada; `&recorrido=true` trae la línea para el mapa). Casilla "Quebradas y ríos" en el mapa. Prueba sin internet: `scripts/probar_quebradas.py` (Pedregal, Quirio, Carossio, Rayos de Sol, Huaycoloro).
  - Cauces: MERIT Hydro (90 m) seguido píxel por píxel en la PC, con cuenca ≥ 0,25 km² (más bajo que el 0,5 del modelo, a propósito: Carossio tiene 0,31 km² y La Libertad 0,44). Donde OSM tiene el cauce dibujado se usa ese trazo (30 quebradas): en el cono de Pedregal el de MERIT se desviaba unos 500 m. Los cauces de OSM quedan guardados en `data/cauces_osm.geojson`; para bajarlos de nuevo hay que borrar ese archivo.
  - Cauce "confirmado" (vie 4 dic): 126 de las 176 quebradas tienen otro respaldo además del modelo de elevación (trazo de OSM, nombre, o ≥ 200 m dentro de una zona de flujo de detritos del INGEMMET; campo `respaldo`). Las otras 50 (`confirmado: false`, casi todas en la parte plana de Huachipa, Carapongo y Jicamarca) no se dibujan en el mapa y `aguas_abajo` no les asigna reportes. Las quebradas son cauces secos casi todo el año: en una imagen de satélite solo se ve con agua el Rímac.
  - Distancias PROVISIONALES: un sector cuenta si está a < 250 m del cauce (`DIST_SECTOR_M`, en el script); un punto se asigna a un cauce si está a < 300 m (`MAX_DIST_REPORTE_M`, en `herramientas.py`).
  - El recorrido se detiene al llegar al Rímac; los sectores río abajo van aparte (`desemboca_en.sectores_rio_abajo`) y los que están frente a la desembocadura, con el río de por medio, en `sectores_al_otro_lado_del_rio`. Los km son distancia por el cauce, nunca tiempo de llegada.
  - Ojo: el sector "Pedregal Alto" (celda del barrio de OSM) queda en la parte BAJA de la quebrada Pedregal; la parte alta de la quebrada cae en el sector "San Antonio". Para la demo: reportar desde la parte alta (por ejemplo -11.9221, -76.7023) y suscribirse a Pedregal Alto, La Rivera o 3 de Octubre.
  - Límites: "Rayos de Sol" es el nombre que le pusimos a lo que el INGEMMET llama "Rayito de Sol", "Rayo del Sol" y "Corrales" (mismo punto). Carossio sale solo de MERIT y su trazo en la parte urbana es aproximado. Señor de los Milagros y Virgen del Rosario (< 0,1 km²) no se pueden trazar con píxeles de 90 m. Los ids (Q001...) cambian si se vuelve a generar: en el código hay que buscar por nombre o por coordenadas, no por id.
  - `scripts/descargar_osm.py` ahora usa los certificados de Windows (`truststore`): con los de Python, overpass-api.de salía como "certificado vencido".
- Hecho (jue 3 dic, Eduardo): `scripts/ee_pronostico_historico.py` → `data/pronostico_marzo_2023.json` (pronóstico del GFS a 48 h, día por día del 8 al 21 mar 2023, corrida de las 12 UTC = 07:00 Lima, con valor por sector; para el modo Repetición) y `data/umbral_lluvia.json` (1057 días de dic-abr desde dic 2019).
  - Regla de lluvia DECIDIDA (Eduardo, 3 dic): detonante si el máximo dentro del distrito ≥ 15 mm. Se cumple el 6,3 % de los días de la temporada (unos 9 por temporada). En marzo de 2023 pasa el 8, 9, 10, 12, 13 y 14 (el 12-14, aviso rojo del SENAMHI, dio 21,7 / 24,2 / 21,9 mm); NO pasa del 15 al 18 (11,4 / 6,5 / 6,4 / 12,0), cuando siguió habiendo huaicos: esos días el detonante era el aviso naranja del SENAMHI, y el 18 no había ninguno. Decirlo así en "Cómo funciona la IA".
  - La regla anterior (el mayor entre el distrito y 15 km alrededor, ≥ 10 mm) se cumplía el 63 % de los días: los alrededores incluyen la sierra, donde llueve casi a diario. `mm_maximo_alrededores` se sigue devolviendo como dato, pero ya no decide.
  - Con un solo episodio no se puede calcular una tasa de aciertos: `umbral_lluvia.json` mide qué tan seguido se pasa del umbral, no si acierta.
- Hecho (jue 3 dic, Eduardo): imágenes de satélite de antes y después. `scripts/ee_cambios.py` → `data/cambios/` (4 JPG en color real de Sentinel-2 y 2 PNG de "cerros que reverdecieron") y `data/cambios.json`; endpoints `/api/cambios` y `/api/cambios/{archivo}`; en el mapa, selector "Satélite" en la leyenda.
  - "Antes" son las MISMAS FECHAS DEL AÑO ANTERIOR (2017: 18 mar-14 may de 2016 y de 2017; 2023: 19 mar-29 abr de 2022 y de 2023), para que las sombras de los cerros sean iguales. Comparando con los meses previos, en 2017 las sombras se confundían con cambio.
  - Reverdecimiento = ladera de 10° o más, NDVI antes < 0,20 y subida ≥ 0,10: 4 311 ha del distrito en 2017 y 3 301 ha en 2023, casi todo en los cerros del este (sobre Chosica). La condición de ladera es necesaria: sin ella la capa marcaba chacras recién sembradas de Huachipa. Indica dónde llovió; NO indica huaicos ni daños.
  - NO hay capa de daños, a propósito: las máscaras automáticas de lodo (Sentinel-2) y agua (radar Sentinel-1) con los criterios de `ee_tabla_entrenamiento.py` no distinguen nada. Del "lodo" solo el 3 % (2017) y 7 % (2023) cae en zonas de flujo de detritos del INGEMMET, frente a 31 % esperado por azar (marca chacras de Carapongo y Huachipa); el "agua" da 8-9 % frente a 9 %. Probando ventanas cortas y otras bandas tampoco hubo señal en los cauces. El script repite esa medición en cada corrida y la guarda en `cambios.json` → `mascaras_descartadas`. En el pitch, la función 5 ya no es "detección de daños" sino "qué vio el satélite": decirlo así en Devpost y en el video.
  - Esto respalda haber elegido la versión d del modelo (sin los puntos de Sentinel): esos puntos no eran huaicos.
- Hecho (jue 3 dic, Eduardo; adelantado de la Fase 2): visión, modo Repetición, recorrido en el mapa y pruebas.
  - `app/gemini.py`: `generar(contents, config)` devuelve (respuesta, modelo) o lanza `GeminiNoDisponible`. Aplica la regla de Gemini del proyecto y además deja al final, por 10 minutos, el modelo que acaba de fallar por saturación (si no, cada pedido espera 40 s al modelo lento antes de pasar al de respaldo). El asistente debe usar esta función en vez de repetir los reintentos.
  - `app/vision.py`: `clasificar_foto(bytes)` → `{ok, tipo: huaico|inundación|nada, gravedad: ninguna|baja|media|alta, confianza 0-1, parece_captura, descripcion, modelo}`. Reduce la foto a 1280 px y la vuelve a guardar como JPG antes de enviarla (se pierden GPS y demás metadatos). Si Gemini no responde o responde algo raro devuelve `ok: False`: en ese caso NO se avisa a nadie. Las definiciones de gravedad son del equipo (están en el prompt). `parece_captura` marca capturas de pantalla y fotos de noticieros.
  - Probado con 12 fotos de licencia libre de Wikimedia Commons (`scripts/probar_vision.py`): 5 de lodo o huaico y 7 sin nada, todas bien. FALTA probar con fotos de inundación y con las 20 fotos propias del plan (calle mojada, de noche, borrosas). Con el modelo principal lento tarda 4 a 11 s por foto.
  - Modo Repetición en la API: `aviso_vigente`, `pronostico_lluvia` y `alerta` aceptan `fecha="2023-03-13"`; endpoints con `?fecha=` o `?modo=repeticion_2023` (sin fecha usa el 13 mar) y `/api/repeticion` (lista de días). Cada respuesta trae `repeticion: true` y `repeticion_nota` ("SIMULACIÓN..."). En la web: selector de día bajo el aviso y cartel amarillo sobre el mapa.
  - Regla PROVISIONAL de la Repetición (`REPETICION_NIVEL_MINIMO = 3`): el aviso meteorológico cuenta como detonante desde naranja. Con eso hay detonante del 8 al 17 mar (8-9 solo por lluvia; 11 y 15-17 solo por aviso) y NO el 18, día del huaico de Pedregal: la web lo dice ("VIGÍA no lo habría anticipado"). No esconderlo en el video.
  - En el mapa, clic en una quebrada dibuja el recorrido aguas abajo (`window.verRecorrido(lat, lon)`, pensado para reutilizarse desde la capa de reportes) y el globo de un sector muestra su nivel de alerta (hoy o el día simulado).
  - `pruebas/` con `pytest` (dependencia de desarrollo: hacer `uv sync`): sectores, aguas abajo, umbral de lluvia y alerta, Repetición, visión y reintentos de Gemini (simulados).
- Pendiente de la Fase 2 de Eduardo que depende de Jessica: `/api/reportes`, `/api/alertas` y la capa de reportes "no verificado" (necesitan las tablas SQLite).
- Hecho (para el modo Repetición): `data/senamhi/avisos_marzo_2023.json`, nivel del aviso meteorológico de lluvia del SENAMHI en el distrito, día por día del 8 al 21 mar 2023 (rojo el 12, 13 y 14; naranja el 10-11 y 15-17). Lo genera `scripts/descargar_avisos_2023.py` (se corre con `uv run --with pmtiles --with mapbox-vector-tile python ...`; esas dos librerías no están en el proyecto a propósito).
  - Ojo: es el aviso meteorológico numerado (044, 046, 048...), NO el aviso de activación de quebradas. De ese producto el SENAMHI no conserva nada de 2023 (su capa histórica `view_av_activ_qdrahist` está vacía y no hay copias en Wayback). En la Repetición hay que decirlo así.
  - Pistas para "qué pasó", encontradas por búsqueda y aún sin revisar por nosotros: reportes del IGP con hora exacta de activación del Huaycoloro y Río Seco del 12 al 18 mar (PDF en Wayback, `igp.gob.pe/.../reportes/Evento_DD_03_2023_<HL1|HL2|RS1|RS2>.pdf`); prensa (Andina, 12 mar 22:27: quebradas Tarazona, Rosario, Libertad, Quirio y Santo Domingo); balance del INDECI del 24 may 2023 (14 quebradas activadas en el distrito, sin fecha por quebrada).

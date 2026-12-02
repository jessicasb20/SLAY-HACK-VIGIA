# VIGÍA — instrucciones para Claude Code

Proyecto para el hackathon SLAY HACKS (entrega: 7 dic 2026, 17:00 Lima). Asistente de IA que dice si una zona de Lurigancho-Chosica (Lima, Perú) está en riesgo de huaico o inundación en las próximas 48 h y qué hacer. Equipo: Jessica y Eduardo, cada uno en su PC con Windows.

## Reglas que no se rompen

1. **Secretos.** Nunca leas, muestres, edites ni subas `.env`. Las variables que existen están en `.env.example` (`GEMINI_API_KEY`, `GEMINI_MODEL`, `TELEGRAM_BOT_TOKEN`, `EE_PROJECT`). El código las lee con `python-dotenv`. Si hace falta una variable nueva, agrégala a `.env.example` con un valor de ejemplo y avísame para que yo la llene en mi `.env`. No pongas claves en el código, en logs ni en mensajes de commit. No cifres ni muevas `.env`. Jessica y Eduardo se pasan el archivo `.env` entre ellos por un canal privado (WhatsApp, Drive privado), nunca por git.
2. **Entorno idéntico en las dos PCs.** Usa solo `uv`:
   - Correr: `uv run python ...` / `uv run uvicorn app.main:app --reload`
   - Agregar librería: `uv add nombre` (nunca `pip install`, nunca editar `uv.lock` a mano).
   - Python fijado en 3.12 (`.python-version`). No lo cambies.
   - No subas `.venv/`. No cambies `.gitignore` para incluir `.env` o `.venv`.
3. **Terminal:** Windows PowerShell. Da comandos para PowerShell, no para bash.
4. **Correr cosas:** puedes correr sin preguntar todo lo que el proyecto necesite: scripts, servidor, bot, pruebas y Earth Engine. Los archivos de `data/` deben ser iguales en ambas PCs: si vuelves a generar alguno (`descargar_osm.py`, `crear_sectores.py`, Earth Engine), avisa qué cambió y súbelo para que el otro lo baje con `git pull`.
5. **Git:** puedes hacer commit y `git push` normal sin preguntar. Antes de cada commit, muestra `git status` y confirma que no aparecen `.env` ni `.venv`. `git reset --hard` y `git push --force` siguen prohibidos sin preguntarme.

## Estructura

```
app/main.py        FastAPI: sirve web/index.html y /api/capas, /api/sectores, /api/aviso, /api/modelo y las herramientas
app/herramientas.py  Funciones que usa el asistente (riesgo, aviso, lluvia, punto seguro, qué hacer, alerta); solo leen data/
web/index.html     Mapa con MapLibre GL JS 4.7.1 (sin frameworks ni compilación)
bot/bot.py         Bot de Telegram, python-telegram-bot en modo polling
scripts/           Descarga de OSM, sectores, pruebas de Gemini/Earth Engine, verificar_entorno.py
data/              GeoJSON (limite, barrios, colegios, salud, refugios, sectores) y data/senamhi/aviso_hoy.json
data/ingemmet/     Peligros geológicos del INGEMMET: procesos (polígonos), inventario y zonas_criticas (puntos)
.claude/settings.json   Permisos de Claude Code: bloquea leer/editar .env, pip install y git push --force
```

## Convenciones

- Todo en Python. Código simple que los dos puedan leer; comentarios y mensajes al usuario en español.
- README, textos de Devpost y la UI pública del video: en inglés (el jurado es internacional).
- Gemini (librería `google-genai`): siempre con timeout (`types.HttpOptions(timeout=20_000)`), reintentos y modelos de respaldo ante 429/500/503/504: `GEMINI_MODEL` → `gemini-3.6-flash` → `gemini-3.5-flash-lite`. Atrapa `errors.APIError` y `httpx2.TransportError`, no `Exception` (ojo: `google-genai` usa `httpx2`, no `httpx`; con `httpx.TransportError` los cortes de red no se atrapan). El SDK manda ese timeout al servidor como plazo: si el modelo tarda más de 20 s responde 504 (no es que el modelo no exista), así que 504 se trata igual que 503. Con 404 (modelo no disponible para la clave) se pasa al siguiente sin reintentar. Ejemplo de referencia: `scripts/probar_gemini.py`.
- No enviar nombres ni teléfonos de usuarios a Gemini (nivel gratuito).
- Cada respuesta del asistente cita fuente y hora del dato y aclara que no reemplaza alertas oficiales.
- Earth Engine calcula una vez y guarda GeoJSON en `data/`; la web y el bot solo leen esos archivos.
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

| Día | Objetivo |
|---|---|
| Lun 30 nov | Preparar todo: repo, cuentas, datos OSM, mapa con sectores, bot responde "hola" |
| Mié 2 | Capas en el mapa + script de Earth Engine con variables y ejemplos de huaicos |
| Jue 3 | Random Forest en Earth Engine, riesgo por sector, endpoints del backend |
| Vie 4 | Asistente: Gemini con llamadas a funciones y chat en la web |
| Sáb 5 | Bot completo, fotos con Gemini visión, modo Repetición marzo 2023, página "Cómo funciona la IA". Congelado 20:00 |
| Dom 6 | Video y textos |
| Lun 7 | Enviar en Devpost antes de las 12:00 |

## Estado (actualizado mar 1 dic, noche: días 1, 2 y 3 terminados)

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
  - Alerta de 4 niveles: normal / atención / alerta / alerta alta. Hay detonante si el SENAMHI tiene aviso vigente para el distrito o si el pronóstico pasa de 10 mm en 48 h (`UMBRAL_LLUVIA_MM`, PROVISIONAL). VIGÍA nunca emite "alarma".
- Ojo: "Rayos de Sol" no aparece en INGEMMET ni en OSM. "Quirio" cae en el sector La Esperanza y "Carossio" en San Antonio (por los registros del INGEMMET).
- Falta (día 4): asistente con Gemini llamando a las funciones de `app/herramientas.py` y chat en la web.
- Hecho (para el modo Repetición): `data/senamhi/avisos_marzo_2023.json`, nivel del aviso meteorológico de lluvia del SENAMHI en el distrito, día por día del 8 al 21 mar 2023 (rojo el 12, 13 y 14; naranja el 10-11 y 15-17). Lo genera `scripts/descargar_avisos_2023.py` (se corre con `uv run --with pmtiles --with mapbox-vector-tile python ...`; esas dos librerías no están en el proyecto a propósito).
  - Ojo: es el aviso meteorológico numerado (044, 046, 048...), NO el aviso de activación de quebradas. De ese producto el SENAMHI no conserva nada de 2023 (su capa histórica `view_av_activ_qdrahist` está vacía y no hay copias en Wayback). En la Repetición hay que decirlo así.
  - Pistas para "qué pasó", encontradas por búsqueda y aún sin revisar por nosotros: reportes del IGP con hora exacta de activación del Huaycoloro y Río Seco del 12 al 18 mar (PDF en Wayback, `igp.gob.pe/.../reportes/Evento_DD_03_2023_<HL1|HL2|RS1|RS2>.pdf`); prensa (Andina, 12 mar 22:27: quebradas Tarazona, Rosario, Libertad, Quirio y Santo Domingo); balance del INDECI del 24 may 2023 (14 quebradas activadas en el distrito, sin fecha por quebrada).

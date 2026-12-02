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
app/main.py        FastAPI: sirve web/index.html y /api/capas, /api/sectores, /api/aviso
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

## Estado (actualizado mar 1 dic)

- Hecho: entorno con `uv`; `scripts/probar_gemini.py` responde con `gemini-3.6-flash` (la clave funciona).
- Hecho: repo git propio dentro de `vigia/` (rama `main`) con el primer commit.
- Hecho: repo en GitHub, `https://github.com/jessicasb20/SLAY-HACK-VIGIA` (`origin`), con el primer push.
- Hecho: Eduardo invitado como colaborador y con el `.env` de Jessica (enviado por WhatsApp).
- Falta: que Eduardo acepte la invitación, clone, corra `uv sync` y `scripts/verificar_entorno.py`, y ponga en su `.env` el token de su propio bot de prueba.
- Hecho: `data/` ya tiene los 6 GeoJSON (limite, barrios, colegios, salud, refugios, sectores), incluidos en el primer commit.
- Hecho: `TELEGRAM_BOT_TOKEN` en el `.env` de Jessica; Telegram lo acepta (bot de prueba `@vigia_chosica_bot`).
- Hecho: `.env` de Jessica completo (`EE_PROJECT=vigia-chosica`); `verificar_entorno.py` dice "Todo listo".
- Hecho (día 1): el mapa carga con las 6 capas y los 44 sectores; el bot arranca y conecta con Telegram.
- Hecho: Earth Engine responde en la PC de Jessica (`scripts/probar_earthengine.py`: 858 m en Chosica).
- Hecho: Jessica le dio acceso a Eduardo al proyecto `vigia-chosica` de Google Cloud.
- Hecho: ejemplos de huaicos del INGEMMET descargados en `data/ingemmet/` (268 polígonos de flujo de detritos).
- Falta (mié 2): script de Earth Engine con las variables y la tabla de entrenamiento; faltan también los ejemplos de "no huaico" y los avisos de SENAMHI de marzo 2023 para el modo Repetición.
- Falta: que Eduardo corra `scripts/probar_earthengine.py` en su PC para confirmar que Earth Engine le funciona.
- En curso (día 3, modelo): `scripts/ee_modelo_riesgo.py` (Random Forest en Earth Engine, validación espacial por bloques de 2 km). Elegida la versión d (sin Sentinel y sin frac_construida): AUC espacial 0,940 ± 0,020. Cortes de nivel 0,3 / 0,6 (decidido). El riesgo es un índice relativo 0-100, nunca "%".
- Ojo: los `data/sectores.geojson`, `data/riesgo.png` y `data/modelo_metricas.json` subidos son de una corrida ANTERIOR a las frases nuevas de los factores. Hay que volver a correr el script completo.
- Pendiente de decidir antes de esa corrida:
  1. Regla de inundación (propuesta, sin aplicar): un píxel es inundable si está a < 5 m sobre el cauce y a < 500 m de un cauce con > 100 km² de cuenca (Rímac, Huaycoloro). Riesgo del píxel = mayor(modelo, 0,8 si es inundable). Motivo: la versión d perdió los 120 positivos de inundación de Sentinel-1 y Huachipa/Cajamarquilla salían "bajo". Con la regla: AUC 0,940 → 0,921, inundaciones INGEMMET marcadas 71 % → 88 %, niveles 11/9/24 → 4/15/25. Agregaría `peligro_principal` y `pct_inundable` a cada sector.
  2. Número "donde vive gente" (negativos difíciles): 0,870 ± 0,074 medido por grupos, igual que el 0,940 (el 0,889 guardado se calculó con todos los puntos juntos).
- Siguiente: commit del modelo y luego las herramientas del backend (`app/herramientas.py`, `ee_espacios.py`, `ee_pronostico.py`, alerta con 4 niveles y umbral provisional de 10 mm en 48 h). "Rayos de Sol" no aparece en INGEMMET ni en OSM.

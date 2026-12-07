# VIGÍA

AI assistant that tells anyone whether their area of Lurigancho-Chosica (Lima, Peru) is at risk of debris flows (*huaicos*) or floods in the next 48 hours, and what to do. Built for SLAY HACKS 2026.

> Work in progress. VIGÍA does not replace official alerts from SENAMHI or INDECI.

## Setup (Windows / PowerShell)

Requires [uv](https://docs.astral.sh/uv/). It installs the exact Python and package versions pinned in `uv.lock`, so every machine gets the same environment.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # once per machine
git clone https://github.com/jessicasb20/SLAY-HACK-VIGIA.git vigia
cd vigia
uv sync                       # creates .venv from uv.lock
copy .env.example .env        # fill in your keys (never commit .env)
uv run python scripts/verificar_entorno.py
```

## Run

```powershell
uv run uvicorn app.main:app --reload       # web: http://127.0.0.1:8000
uv run python bot/bot.py                   # Telegram bot
```

The two pieces of data that change every day (the SENAMHI ravine-activation notice and the 48-hour GFS rain forecast) are downloaded automatically when the web page is opened or the bot starts, and again while they run, whenever the saved copy is older than 3 hours (notice) or 6 hours (forecast). They are not in git. If a download fails, the old copy is kept and every answer marks it as out of date. To force a refresh: `uv run python -m app.actualizar --forzar` (the forecast needs Earth Engine access).

Tests (offline, no API keys needed):

```powershell
uv run pytest
uv run python scripts/probar_vision.py my_photos   # real Gemini call on a folder of your own photos
uv run python scripts/probar_asistente.py          # real Gemini calls: the 30 test questions in pruebas/preguntas.csv (about 70 of the 500 free requests per day)
```

## The assistant

Open the web app and click the round chat button at the bottom right (the assistant opens over the map), or call the API directly:

```powershell
$body = @{ mensajes = @(@{ rol = "usuario"; texto = "Vivo en Pedregal, ¿qué hago esta noche?" }) } | ConvertTo-Json -Depth 5
$r = Invoke-WebRequest http://127.0.0.1:8000/api/chat -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body)) -UseBasicParsing
$answer = [Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json   # decode as UTF-8 so accents survive in Windows PowerShell
$answer.texto; $answer.fuentes
```

How it works (`app/asistente.py`):

- Gemini never answers from memory. It is given nine tools (`alerta`, `riesgo_sector`, `aviso_vigente`, `pronostico_lluvia`, `punto_seguro`, `que_hacer`, `aguas_abajo`, `ubicar`, `reportes_cercanos`), asks for the ones it needs, and writes the answer from what they return. The tools only read files in `data/`.
- The list of sources and the time of each piece of data shown under every answer is built by the server from the tool results, not written by the model.
- Phone numbers, e-mails and ID numbers are removed from the message before it is sent to Gemini.
- Every number in the answer must exist in the tool results or in the user's own messages. If one does not, the model is asked once to rewrite the answer; if it still does not, the web app shows a warning under the answer (`numeros_por_revisar`). This catches made-up or mistyped numbers, not a real number used in the wrong place.
- It does not predict debris flows, give arrival times or issue evacuation orders, and it says so. Safe spots are open spaces ranked by the risk model, not official evacuation points.
- If Gemini is unavailable, the reply says so and shows the emergency numbers (115, 116, 105).

## Telegram bot and "la quebrada avisa" (the ravine warns)

Debris flows travel downstream, so a photo taken upstream can warn the people below. In the bot:

| Send | What happens |
|---|---|
| any question | answered by the same assistant as the web app, with sources and the time of each piece of data |
| `/suscribir Pedregal` | subscribes the chat to that sector (or send your location instead of a name) |
| `/riesgo` | current alert level of your sector(s), without calling Gemini |
| a photo you took, then your location | a neighbour report (see below) |
| `/repeticion 13` · `/hoy` | replay of 13 March 2023 for that chat (every message is marked SIMULACIÓN) · back to today |
| `/baja` | removes all subscriptions |

A report is a photo followed by the sender's location. Gemini vision classifies the photo (`app/vision.py`: debris flow / flood / nothing, severity, whether it looks like a screenshot). The point is matched to a confirmed ravine within 300 m and the ravine is followed downstream (`data/aguas_abajo.json`). `app/avisos.py` then applies fixed rules, not the model:

- **No notice:** nothing in the photo, low severity, or no confirmed ravine within 300 m. The report still appears on the map.
- **Neighbour notice:** one report of a debris flow or flood with medium or high severity. Subscribers of the sectors downstream on the same ravine get a message that says it is not confirmed.
- **Community alert:** two reports from different people on the same ravine within 30 minutes, or one report while a SENAMHI notice of level 3 or higher is in force for the district.

Safeguards: forwarded photos and screenshots are rejected; a photo without a location within 10 minutes is dropped; at most 3 reports per person per hour; the same ravine does not repeat the same level within 20 minutes; nobody is notified if Gemini fails; messages never tell people to evacuate and never give arrival times; reports made in replay mode only reach subscribers who are in the same replay. Every report and every notice sent is stored in SQLite (`vigia.db`, local, not in git) and shown in the web app: the **Avisos** tab is a timeline of the notices sent, and reports are drawn on the map as "no verificado" (not verified) with their downstream route. These thresholds were chosen by the team and have not been calibrated against real events.

The bot also checks every 30 minutes whether the alert level of a subscribed sector went up and messages its subscribers once. The level goes up when SENAMHI's ravine-activation notice for the district is level 3 or higher (the notice has levels 2, 3 and 4; a level 2 notice is reported but does not raise the level), or when the forecast inside the district reaches 15 mm in 48 hours. Both thresholds are team decisions, not calibrated values.

Privacy: the database stores the Telegram chat number (needed to send notices) and nothing else about the person: no names, phone numbers or photos. Only the image goes to Gemini, re-encoded without its metadata. The public API rounds report coordinates to about 100 m and never returns chat numbers.

Status: the rules, the bot handlers and the API are covered by offline tests with Telegram and Gemini simulated. The full path with two real phones has not been tested yet.

Data (already committed in `data/`; only regenerate on purpose):

```powershell
uv run python scripts/descargar_osm.py
uv run python scripts/crear_sectores.py
uv run python scripts/descargar_ingemmet.py   # mapped debris-flow zones -> data/ingemmet/
uv run python scripts/ee_quebradas.py         # ravine network + downstream sectors -> data/quebradas.geojson, data/aguas_abajo.json
uv run python scripts/probar_quebradas.py     # offline check of the ravine network (five known ravines)
uv run python scripts/ee_pronostico_historico.py  # archived GFS forecasts: March 2023 replay + rain-threshold check
uv run python scripts/ee_cambios.py           # Sentinel-2 before/after images + hillside greening -> data/cambios/
```

## Structure

```
app/        FastAPI backend (serves web + data), assistant (Gemini function calling), its tools, Gemini helper, photo classifier,
            SQLite storage (db.py), report rules (avisos.py) and automatic refresh of the daily data (actualizar.py)
web/        index.html with MapLibre GL JS (single file, no build step): dark map with floating panels (sectors, notices, layers),
            readouts for today's notice and rain, and the assistant behind a round chat button
bot/        Telegram bot (polling): questions, subscriptions, photo reports, replay mode
scripts/    data download, Earth Engine and environment checks
pruebas/    automated tests (pytest); pruebas/datos/ holds fixed copies of the two daily files so tests give the same result on any day
data/       GeoJSON layers and March 2023 archives (committed). Not committed: today's notice and forecast (downloaded automatically)
```

## Data sources

- © OpenStreetMap contributors (ODbL), via Overpass API
- Base map: OpenFreeMap © OpenMapTiles, data from OpenStreetMap (fallback when it does not answer: OpenStreetMap standard tiles)
- Hillshade: Terrain Tiles (Tilezen Joerd, AWS Open Data). SRTM and GMTED2010 terrain data courtesy of the U.S. Geological Survey; ETOPO1 terrain data, U.S. National Oceanic and Atmospheric Administration
- Fonts: Archivo and Martian Mono (SIL Open Font License), served by Google Fonts
- SENAMHI — short-term notices for possible ravine activation (WFS layer `g_acti_quebrada:view_av_activ_qdra`) and numbered rain warnings of March 2023
- Presidencia del Consejo de Ministros / INDECI (gob.pe) — official recommendations quoted by the assistant
- INGEMMET (GEOCATMIN) — geological hazard inventory, mapped debris-flow zones and critical zones
- MERIT Hydro v1.0.1 (Yamazaki et al., 2019) — flow direction and drainage area used to trace the ravine network
- Contains modified Copernicus Sentinel data (2016-2023) — Sentinel-2 before/after images
- NOAA GFS — 48-hour rain forecast
- Other Google Earth Engine datasets (SRTM, JRC, GHSL, CHIRPS) — used by the risk model

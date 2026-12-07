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

Tests (offline, no API keys needed):

```powershell
uv run pytest
uv run python scripts/probar_vision.py my_photos   # real Gemini call on a folder of your own photos
uv run python scripts/probar_asistente.py          # real Gemini calls: the 30 test questions in pruebas/preguntas.csv (about 70 of the 500 free requests per day)
```

## The assistant

Open the web app and use the **Asistente** tab, or call the API directly:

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

Data (already committed in `data/`; only regenerate on purpose):

```powershell
uv run python scripts/descargar_osm.py
uv run python scripts/crear_sectores.py
uv run python scripts/descargar_ingemmet.py   # mapped debris-flow zones -> data/ingemmet/
uv run python scripts/ee_quebradas.py         # ravine network + downstream sectors -> data/quebradas.geojson, data/aguas_abajo.json
uv run python scripts/probar_quebradas.py     # offline check of the ravine network (five known ravines)
uv run python scripts/ee_pronostico.py        # GFS 48-hour rain forecast -> data/pronostico.json (run to refresh)
uv run python scripts/descargar_aviso.py      # today's SENAMHI ravine-activation notice -> data/senamhi/aviso_hoy.json (run daily, after ~13:00 Lima)
uv run python scripts/ee_pronostico_historico.py  # archived GFS forecasts: March 2023 replay + rain-threshold check
uv run python scripts/ee_cambios.py           # Sentinel-2 before/after images + hillside greening -> data/cambios/
```

## Structure

```
app/        FastAPI backend (serves web + data), assistant (Gemini function calling), its tools, Gemini helper and photo classifier
web/        index.html with MapLibre GL JS: map, sector list and chat
bot/        Telegram bot (polling)
scripts/    data download, Earth Engine and environment checks
pruebas/    automated tests (pytest)
data/       GeoJSON layers and SENAMHI notices (committed)
```

## Data sources

- © OpenStreetMap contributors (ODbL), via Overpass API
- SENAMHI — short-term notices for possible ravine activation (WFS layer `g_acti_quebrada:view_av_activ_qdra`) and numbered rain warnings of March 2023
- Presidencia del Consejo de Ministros / INDECI (gob.pe) — official recommendations quoted by the assistant
- INGEMMET (GEOCATMIN) — geological hazard inventory, mapped debris-flow zones and critical zones
- MERIT Hydro v1.0.1 (Yamazaki et al., 2019) — flow direction and drainage area used to trace the ravine network
- Contains modified Copernicus Sentinel data (2016-2023) — Sentinel-2 before/after images
- NOAA GFS — 48-hour rain forecast
- Other Google Earth Engine datasets (SRTM, JRC, GHSL, CHIRPS) — used by the risk model

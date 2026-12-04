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
```

Data (already committed in `data/`; only regenerate on purpose):

```powershell
uv run python scripts/descargar_osm.py
uv run python scripts/crear_sectores.py
uv run python scripts/descargar_ingemmet.py   # mapped debris-flow zones -> data/ingemmet/
uv run python scripts/ee_quebradas.py         # ravine network + downstream sectors -> data/quebradas.geojson, data/aguas_abajo.json
uv run python scripts/probar_quebradas.py     # offline check of the ravine network (five known ravines)
uv run python scripts/ee_pronostico.py        # GFS 48-hour rain forecast -> data/pronostico.json (run to refresh)
uv run python scripts/ee_pronostico_historico.py  # archived GFS forecasts: March 2023 replay + rain-threshold check
uv run python scripts/ee_cambios.py           # Sentinel-2 before/after images + hillside greening -> data/cambios/
```

## Structure

```
app/        FastAPI backend (serves web + data), assistant tools, Gemini helper and photo classifier
web/        index.html with MapLibre GL JS
bot/        Telegram bot (polling)
scripts/    data download, Earth Engine and environment checks
pruebas/    automated tests (pytest)
data/       GeoJSON layers and SENAMHI notices (committed)
```

## Data sources

- © OpenStreetMap contributors (ODbL), via Overpass API
- SENAMHI — short-term notices for possible ravine activation
- INGEMMET (GEOCATMIN) — geological hazard inventory, mapped debris-flow zones and critical zones
- MERIT Hydro v1.0.1 (Yamazaki et al., 2019) — flow direction and drainage area used to trace the ravine network
- Contains modified Copernicus Sentinel data (2016-2023) — Sentinel-2 before/after images
- NOAA GFS — 48-hour rain forecast
- Other Google Earth Engine datasets (SRTM, JRC, GHSL, CHIRPS) — used by the risk model

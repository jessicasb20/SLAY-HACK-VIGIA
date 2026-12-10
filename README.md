# VIGÍA

**VIGÍA tells people in Lurigancho-Chosica (Lima, Peru) whether their neighbourhood is exposed to debris flows (*huaicos*) or floods in the next 48 hours, why, and what to do.** It puts four things that exist separately on one map, one chat and one Telegram bot: a terrain risk model, SENAMHI's official warning, the rain forecast, and photo reports from neighbours upstream.

Built for SLAY HACKS 2026.

**Live app:** <https://slay-hack-vigia-production.up.railway.app> (a free trial host: it may be switched off once the trial credit runs out).

> VIGÍA is a hackathon prototype. It does not replace official alerts from SENAMHI, INDECI or the municipality. Emergencies in Peru: 115 (Civil Defence), 116 (Fire brigade), 105 (Police).

![The Today panel: where do you live, what is raising the alert today, and how well the model does](docs/capturas/01-today.jpg)

## Contents

- [What it does](#what-it-does)
- [How the risk model was trained and tested](#how-the-risk-model-was-trained-and-tested)
- [When the alert rises](#when-the-alert-rises)
- [The assistant](#the-assistant)
- ["La quebrada avisa": photo reports that warn people downstream](#la-quebrada-avisa-photo-reports-that-warn-people-downstream)
- [Telegram bot](#telegram-bot)
- [Languages and accessibility](#languages-and-accessibility)
- [Privacy](#privacy)
- [What has and has not been tested](#what-has-and-has-not-been-tested)
- [Setup, run and tests](#setup-run-and-tests)
- [Deployment](#deployment)
- [Structure](#structure)
- [Data sources and credits](#data-sources-and-credits)

## What it does

Lurigancho-Chosica sits where dry ravines (*quebradas*) come down to the Rímac river. Most of the year they carry no water; with summer rain some of them activate as debris flows. In March 2023, during Cyclone Yaku, ravines in the district activated over seven days in a row, according to the press and INDECI.

The district is divided into 44 sectors. For each one VIGÍA answers three questions:

| Question | Where the answer comes from |
|---|---|
| How prone is the terrain here? | A Random Forest trained on the hazard zones mapped by INGEMMET (Peru's geological survey). It gives a relative index from 0 to 100, not a probability. |
| Is something raising the alert today? | SENAMHI's ravine-activation warning and the 48-hour GFS rain forecast, both downloaded automatically. |
| What should I do? | The official text published on gob.pe, quoted word for word, and the emergency numbers. |

In the web app:

- **Today.** Type your neighbourhood or use your location. The panel shows whether anything is raising the alert in the district, how many sectors and people are at each alert level, how well the model does, and how to get notices on Telegram (link and QR code).
- **Sector sheet.** Alert level today with its reasons, the terrain index and the factors that weigh most in that sector, the rain forecast for the sector, how many people live there, the official recommendations, nearby open spaces, and recent neighbour reports. It can be read aloud, starred as "my sector" and shared by link or WhatsApp.
- **Assistant.** A chat that answers in Spanish or English using only the project's data, and shows the source and time of each piece of data under every answer.
- **Report with a photo.** A neighbour sends a photo and a location. Gemini classifies the photo, the point is matched to a ravine, and subscribers of the sectors downstream on that ravine get a notice on Telegram.
- **Replay of March 2023.** Pick a day between 8 and 21 March 2023 and see what VIGÍA would have said that morning, including the day it would have missed.
- **How the AI works.** A plain-language page with the model's test results, the rules, the limits and the credits. Its numbers are read from the project's data files, not typed by hand.

| | |
|---|---|
| ![Sector sheet](docs/capturas/02-sector.jpg) Sector sheet: alert level, terrain index and why | ![Replay of 13 March 2023](docs/capturas/03-replay-13-march-2023.jpg) Replay of 13 March 2023, always labelled as a simulation |
| ![Assistant](docs/capturas/07-assistant.jpg) The assistant, answering with Gemini and the project's tools | ![Photo report result](docs/capturas/04-photo-report-result.jpg) Result of a photo report (test data) |
| ![Report on the map with its downstream route](docs/capturas/05-report-on-map-downstream.jpg) The report on the map with its route downstream (test data) | ![How well the model works](docs/capturas/09-how-well-the-model-works.jpg) "How the AI works": the model's test, without jargon |
| ![March 2023 day by day](docs/capturas/10-march-2023-day-by-day.jpg) March 2023 day by day, with the miss on 18 March | ![Settings](docs/capturas/13-accessibility-settings.jpg) Settings: language, colour-blind palette, text size, contrast, motion |

<p>
  <img src="docs/capturas/11-phone-today.jpg" alt="Today panel on a phone" width="260">
  <img src="docs/capturas/12-phone-sector.jpg" alt="Sector sheet on a phone" width="260">
</p>

The screenshots of reports use test data: the Google sign-in, the photo classification and the Telegram delivery were simulated in a rehearsal server. Everything else, including the assistant's answer, is the real app.

## How the risk model was trained and tested

The model ranks the terrain from less to more prone to debris flows and floods (susceptibility). It does not predict when one will happen. Script: `scripts/ee_modelo_riesgo.py`; full results: `data/modelo_metricas.json`.

**Examples.** 2,327 points inside the district:

- 840 positives from INGEMMET: 313 points of its hazard inventory and 527 sampled inside the debris-flow and flood zones it mapped in 2022.
- 1,487 negatives placed at random, more than 300 m from any positive.

We also generated 302 automatic examples from Sentinel-1 and Sentinel-2 imagery and left them out because automatic labels are less reliable than a geologist's map. A later check against INGEMMET's zones confirmed that they were not picking up debris flows (see [What the satellite saw](#what-the-satellite-saw)).

**Algorithm.** Random Forest in Google Earth Engine (`ee.Classifier.smileRandomForest`): 200 trees, at least 3 points per leaf, fixed seed, 30 m pixels.

**Variables and their importance:**

| Variable | Source | Importance |
|---|---|---|
| Elevation | SRTM | 20.6 |
| Drainage area (log) | MERIT Hydro | 16.8 |
| Distance to river | HydroSHEDS | 15.3 |
| Slope | SRTM | 14.5 |
| Height above the nearest channel | MERIT Hydro | 14.3 |
| Distance to ravine | MERIT Hydro | 10.2 |
| January to March rain | CHIRPS | 8.4 |
| Historical surface water | JRC Global Surface Water | 0.0 |

A ninth variable, built-up fraction, was removed on purpose. INGEMMET maps hazards mostly where people live, so that variable could teach the model where geologists looked instead of where the hazard is. Removing it and the satellite examples did not lower the score (0.929 with everything, 0.940 without).

**Validation.** A model can score well simply because it recognises the neighbourhood, so the district was split into 2 km blocks dealt into 5 groups: the model trains on four groups and is tested on the fifth, which it never saw.

| Test | AUC (0.5 is chance, 1 is perfect) |
|---|---|
| What the map shows (model + flood rule), spatial blocks | **0.921 ± 0.016** |
| Model alone, spatial blocks | 0.940 ± 0.020 |
| Model alone, random split (neighbouring points leak into the test; shown only for contrast) | 0.953 |
| Hard test: mapped hazard against 300 inhabited places with no mapped hazard, model + flood rule | 0.829 ± 0.050 |
| Hard test, model alone | 0.870 ± 0.074 |

With an index of 50 or more counted as "flagged", the map flags 82 % of the places where INGEMMET mapped a debris flow and 88 % of those where it mapped a flood. It also flags 27 % of the inhabited places with no mapped hazard.

**Flood rule.** INGEMMET mapped only six flood zones in the district, so the forest learned ravines well and river overflow badly: Huachipa and Cajamarquilla came out as low risk. A fixed rule is applied on top: a pixel less than 5 m above the channel and less than 500 m from a channel that drains more than 100 km² (the Rímac and the Huaycoloro) gets at least 0.8. With the rule, mapped floods flagged go from 71 % to 88 %, and the AUC drops from 0.940 to 0.921. The 0.8 was chosen by the team, not computed from data.

**From pixel to sector.** A sector's index is the average over its built-up pixels, where people live. Cut-offs of 30 and 60 give 4 low-risk, 15 medium-risk and 25 high-risk sectors.

**Limits.**

- The index compares places inside the district with each other. It is not the probability that a debris flow will occur: more than a third of the training examples are positives (840 of 2,327), far more than in reality.
- The examples are zones mapped by geologists, not dated events. They say where, not when.
- Negatives were placed more than 300 m from any positive, so the model saw no hard cases at the edge of the hazard zones and its scores are somewhat optimistic. That is why the hard test is reported next to the main one.
- Historical surface water carries no weight in the final model.

### What the satellite saw

The web app can show Sentinel-2 true-colour images from before and after the rains of 2017 and 2023, and a layer of hillsides that turned green (4,311 ha in 2017 and 3,301 ha in 2023). "Before" is the same dates one year earlier, so the hill shadows match. The greening layer shows where it rained. It does not show debris flows or damage.

There is no damage layer, on purpose. We tried automatic masks for mud (Sentinel-2) and water (Sentinel-1 radar) and measured them against INGEMMET's debris-flow zones: only 3 % (2017) and 7 % (2023) of the "mud" fell inside them, against 31 % expected by chance. The masks were marking ploughed fields. `scripts/ee_cambios.py` repeats that measurement on every run and stores it in `data/cambios.json`.

## When the alert rises

The terrain index does not change from one day to the next. What changes is whether something could set it off. VIGÍA has four alert levels (normal, attention, alert, high alert) and two triggers; one is enough:

1. **SENAMHI's ravine-activation warning** is in force for the district at Level 3 or higher. A Level 2 warning is reported but does not raise the alert. A warning that covers less than 1 % of the district (the edge of a neighbouring district's polygon) is reported as "at the border" and does not count.
2. **The forecast rain** inside the district reaches 15 mm in 48 hours (NOAA GFS). Over 1,057 rainy-season days since December 2019 that happened on 6.3 % of them, about 9 days per season.

With a trigger, a low-risk sector goes to "attention", a medium-risk one to "alert" and a high-risk one to "high alert". Without one, every sector is "normal", which means "no trigger today", not "no risk". If the warning or the forecast is out of date, VIGÍA says which data is missing and that "normal" is not certain. VIGÍA never issues an "alarm" and never tells anyone to evacuate.

**The test against March 2023.** Replaying 8 to 21 March 2023 with each morning's rain warning and archived forecast:

- Ravines in the district activated on 7 days (12 to 18 March). VIGÍA would have had a trigger on 6 of them.
- **It would have missed 18 March**: no warning in force and 12.0 mm forecast, under the threshold. The web app and the "How the AI works" page say so.
- It would also have raised the alert on 8 to 11 March, four days with no debris flows on record.

What this test does not say: one episode is not enough to compute a hit rate; the days with debris flows come from the press and INDECI, without an exact date for each ravine; the rain is the forecast, not what fell; and all three thresholds (Level 3, 15 mm, 1 %) are team decisions that have not been calibrated. SENAMHI does not keep its 2023 ravine-activation warnings, so the replay uses its numbered meteorological rain warnings instead (counted from orange upwards).

## The assistant

Open the web app and click the round chat button at the bottom right, or call the API:

```powershell
$body = @{ mensajes = @(@{ rol = "usuario"; texto = "Vivo en Pedregal, ¿qué hago esta noche?" }) } | ConvertTo-Json -Depth 5
$r = Invoke-WebRequest http://localhost:8000/api/chat -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body)) -UseBasicParsing
$answer = [Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json   # decode as UTF-8 so accents survive in Windows PowerShell
$answer.texto; $answer.fuentes
```

How it works (`app/asistente.py`):

- Gemini never answers from memory. It is given nine tools (`alerta`, `riesgo_sector`, `aviso_vigente`, `pronostico_lluvia`, `punto_seguro`, `que_hacer`, `aguas_abajo`, `ubicar`, `reportes_cercanos`), asks for the ones it needs, and writes the answer from what they return. The tools only read the project's files and its local database.
- The list of sources and the time of each piece of data shown under every answer is built by the server from the tool results, not written by the model.
- Phone numbers, e-mails and ID numbers are removed from the message before it is sent to Gemini.
- Every number in the answer must exist in the tool results or in the user's own messages. If one does not, the model is asked once to rewrite the answer; if it still does not, the answer is shown with a warning. This catches made-up or mistyped numbers, not a real number used in the wrong place.
- It does not predict debris flows, give arrival times or issue evacuation orders, and it says so. Suggested open spaces are ranked by the risk model; they are not official evacuation points.
- If Gemini is unavailable (timeout, quota, outage) the call is retried and passed to a backup model (`app/gemini.py`). If none answers, the reply says so and shows the emergency numbers.

**Test.** 30 questions in `pruebas/preguntas.csv`, each with the tools it should use, what it must say and what it must not. In the last run with real Gemini calls (7 December 2026) 29 of 30 passed. The check is automatic and keyword-based: it does not measure how clear the wording is. Reading the answers found mistakes the check cannot see, such as an invented emergency-kit list; the prompt now forbids adding advice that is not in the official text.

The project runs on Gemini's free tier, so the public chat is limited to 12 questions per minute per address and, in practice, to roughly 200 questions a day in total.

## "La quebrada avisa": photo reports that warn people downstream

Debris flows travel downstream, so a photo taken upstream can warn the people below. A report is a photo plus a location, sent from the web app (after signing in with Google) or from Telegram. Both paths apply the same rules.

1. Gemini vision classifies the photo (`app/vision.py`): debris flow, flood or nothing; severity; whether it looks like a screenshot or a photo of a TV screen.
2. The point is matched to a confirmed ravine within 300 m, and the ravine is followed downstream to the Rímac (`data/aguas_abajo.json`).
3. `app/avisos.py` applies fixed rules. The model does not decide who is notified:

- **No notice to neighbours:** nothing in the photo, low severity, or no confirmed ravine within 300 m. The report still appears on the map.
- **Neighbour notice:** one report of a debris flow or flood with medium or high severity. Subscribers of the sectors downstream on the same ravine get a message that says it is not confirmed.
- **Community alert:** two reports from different people on the same ravine within 30 minutes, or one report while a SENAMHI warning of Level 3 or higher is in force for the district.

Safeguards: forwarded photos and screenshots are rejected; at most 3 reports per person per hour (and 12 photos per hour per address on the web); the same ravine does not repeat the same level within 20 minutes; nobody is notified if Gemini fails; messages never tell people to evacuate, never give arrival times and never say a place is safe; reports made in replay mode only reach subscribers who are in the same replay.

Every report and every notice sent is shown in the web app: the **Notices** tab is a timeline with the reason for each decision, and reports are drawn on the map as "unverified" with their route downstream. These thresholds were chosen by the team and have not been calibrated against real events.

The ravine network (`scripts/ee_quebradas.py`) has 2 rivers and 176 ravines traced from MERIT Hydro, corrected with OpenStreetMap where it has the channel drawn. Only the 126 ravines with a second source behind them (an OpenStreetMap trace, a name, or an INGEMMET debris-flow zone) are drawn and can receive reports. Distances along the channel are distances, never arrival times.

![Notices timeline](docs/capturas/06-notices-timeline.jpg)

## Telegram bot

| Send | What happens |
|---|---|
| any question | answered by the same assistant as the web app, with sources and the time of each piece of data |
| `/suscribir Pedregal` | subscribes the chat to that sector (or send your location instead of a name) |
| `/riesgo` | current alert level of your sector(s), without calling Gemini |
| a photo you took, then your location | a neighbour report |
| `/repeticion 13` · `/hoy` | replay of 13 March 2023 for that chat (every message is marked SIMULACIÓN) · back to today |
| `/baja` | removes all subscriptions |

Each sector sheet in the web app has a link and a QR code that open the bot and subscribe the chat to that sector in one tap.

Every 30 minutes the bot refreshes the day's data and checks whether the alert level of a subscribed sector went up; if it did, its subscribers get one message.

## Languages and accessibility

- Spanish and English, switchable at any time. The language follows the browser the first time and is remembered afterwards. The official recommendations stay in Spanish because they are quoted from gob.pe.
- Settings, saved only in the browser: a colour-blind friendly palette (blue, yellow, red), three text sizes, high contrast and reduced motion. The risk level is always written out, never shown by colour alone.
- "Listen" reads a sector sheet or an answer aloud with the browser's own voice.
- On phones the panels become a bottom sheet and the chat goes full screen. The emergency numbers 115, 116 and 105 are always on screen.

Quechua and Aymara are not included. Adding a language is one dictionary file, but a mistranslated warning is worse than none, so they need review by native speakers first.

## Privacy

- **Telegram:** the database stores the chat number, needed to send notices, and nothing else about the person.
- **Web reports:** Google sign-in is used only to tell people apart and limit abuse. The server checks the sign-in token and keeps a number derived from a one-way hash of the Google account id. The name and the e-mail address are never stored.
- **Photos are not stored.** The browser shrinks the photo and strips the camera data (including GPS) before sending it; the server passes the image to Gemini and keeps only the classification and its one-line description.
- The local database keeps the exact point of a report, needed to follow the ravine. The public API rounds it to about 100 m and never returns who reported.
- VIGÍA does not store what is typed in the chat. The conversation lives in the page, and phone numbers, e-mails and ID numbers are removed before the text goes to Gemini.
- Questions and report photos go to Gemini (Google), on its free tier. That is why the chat asks people not to type their name, phone number or exact address.
- Google Fonts, OpenFreeMap and Terrain Tiles (AWS) serve the fonts and the map; like any website, they see the internet address the page is opened from.
- Location from "Use my location" is used once to find the sector and is not stored.

## What has and has not been tested

Tested:

- 241 automated tests (`uv run pytest`), offline, with Gemini, Telegram and Google simulated: tools, alert rules, replay, report rules, privacy of the API, bot handlers, web reports, and that every text of the web app has an English translation.
- The web app in Microsoft Edge driven by Playwright, at desktop, tablet and phone sizes, in both languages and with every accessibility setting.
- The assistant with real Gemini calls: the 30 test questions (29 passed) and questions typed in the web chat.
- The photo classifier with 20 freely licensed photos from Wikimedia Commons: 5 of mud or debris flows, 4 of floods (one taken at night and blurred) and 11 of nothing (among them 4 of wet streets or puddles, 3 of those at night). All classified correctly. It is still a small test.
- The Docker image, built and run on one of our PCs: the web app loads, the SENAMHI warning downloads from inside the container, the database is written to the mounted volume, the assistant answered a real question, the web app and a test bot start together without errors, and the rain forecast downloads inside the container with an Earth Engine service account.
- The public deployment on Railway (9 Dec 2026): the web app and a test bot start together, the SENAMHI warning and the rain forecast download from the host, the assistant answered a real question with its sources, and the pages load without console errors at desktop and phone sizes in both languages.

Not tested yet:

- The full report path with two real phones, and Google sign-in with a real account (the browser tests used a simulated sign-in).
- The photo classifier with our own photos taken in the district, and with more hard cases (very dark or very blurred photos).
- Real phones, iPhone / Safari, screen readers and slow connections.
- On the public host: messages to the bot, photo reports from the web (Google sign-in is not set up there yet), whether the database survives a restart, and how long the free credit lasts.

Known limits beyond the model's: the same person reporting from Telegram and from the web counts as two people; Gemini's free tier caps the number of questions and photos per day; "Rayos de Sol" and a few very small ravines cannot be traced with 90 m elevation data.

## Setup, run and tests

Windows / PowerShell. Requires [uv](https://docs.astral.sh/uv/), which installs the exact Python and package versions pinned in `uv.lock`.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # once per machine
git clone https://github.com/jessicasb20/SLAY-HACK-VIGIA.git vigia
cd vigia
uv sync                       # creates .venv from uv.lock
copy .env.example .env        # fill in your keys (never commit .env)
uv run python scripts/verificar_entorno.py
```

`.env.example` lists the variables: a Gemini API key (free tier), a Telegram bot token and a Google Earth Engine project. Optional: `GOOGLE_CLIENT_ID` (a free OAuth client id) turns on photo reports from the web; without it the web app points to Telegram for reporting.

```powershell
uv run uvicorn app.main:app --reload       # web: http://localhost:8000
uv run python bot/bot.py                   # Telegram bot
```

Open `http://localhost:8000` rather than `127.0.0.1`: Google sign-in only works on the origins registered for the client id.

The two pieces of data that change every day (SENAMHI's ravine-activation warning and the 48-hour GFS rain forecast) are downloaded automatically when the web page is opened or the bot starts, and again while they run, whenever the saved copy is older than 3 hours (warning) or 6 hours (forecast). They are not in git. If a download fails, the old copy is kept and every answer marks it as out of date. To force a refresh: `uv run python -m app.actualizar --forzar` (the forecast needs Earth Engine access).

```powershell
uv run pytest                                      # 241 tests, offline, no keys needed
uv run python scripts/probar_vision.py my_photos   # real Gemini calls on a folder of your own photos
uv run python scripts/probar_asistente.py          # real Gemini calls: the 30 test questions (about 70 requests)
```

Data already committed in `data/`; regenerate only on purpose:

```powershell
uv run python scripts/descargar_osm.py            # neighbourhoods, schools, health centres, shelters
uv run python scripts/crear_sectores.py           # the 44 sectors
uv run python scripts/descargar_ingemmet.py       # mapped hazard zones -> data/ingemmet/
uv run python scripts/ee_tabla_entrenamiento.py   # training table
uv run python scripts/ee_modelo_riesgo.py         # risk model, metrics and sector index
uv run python scripts/ee_espacios.py              # open spaces ranked by the model
uv run python scripts/ee_quebradas.py             # ravine network + sectors downstream
uv run python scripts/ee_pronostico_historico.py  # archived GFS forecasts: March 2023 replay + rain threshold
uv run python scripts/ee_cambios.py               # Sentinel-2 before/after images + hillside greening
```

## Deployment

The repository has a `Dockerfile` and a launcher (`scripts/arrancar_servidor.py`) that runs the web app and the bot together, and Earth Engine can sign in with a service account on a server (`scripts/ee_sesion.py`). The step-by-step guide for a free host is in [docs/despliegue.md](docs/despliegue.md) (in Spanish). The image was built and run on our own PC first and has been deployed on Railway's free trial since 9 Dec 2026, at the address at the top of this page. The bot running there is a test bot, and photo reports from the web are switched off until the Google sign-in is set up.

## Structure

```
app/        FastAPI backend
              main.py          pages and API
              asistente.py     assistant (Gemini function calling)
              herramientas.py  the assistant's tools and the alert rules
              gemini.py        Gemini calls with timeout, retries and backup models
              vision.py        photo classifier
              avisos.py        rules of "la quebrada avisa"
              reportes_web.py  photo reports from the web (Google sign-in)
              telegram.py      sending notices, bot link and QR code
              db.py            SQLite storage
              actualizar.py    automatic refresh of the daily data
web/        No framework and no build step
              index.html       map (MapLibre GL JS), top bar, panels and chat
              inicio.js        Today panel, sector sheet, settings
              reportar.js      photo report dialog
              comun.js         shared helpers: translation, settings, read aloud
              textos-en.js     English dictionary
              como-funciona.html   "How the AI works" (bilingual)
bot/        Telegram bot (polling): questions, subscriptions, photo reports, replay mode
scripts/    Data download, Earth Engine (model, ravines, forecast, satellite), checks, server launcher
pruebas/    Automated tests (pytest), the 30 test questions and fixed copies of the two daily files
data/       GeoJSON layers, model metrics, March 2023 archives. Not committed: today's warning and forecast
docs/       Deployment guide and screenshots
```

## Data sources and credits

All free. The same list, with links, is on the "How the AI works" page.

Official Peruvian data:

- **SENAMHI**: short-term warning for possible ravine activation (WFS layer `g_acti_quebrada:view_av_activ_qdra`) and the numbered meteorological rain warnings of March 2023
- **INGEMMET (GEOCATMIN)**: geological hazard inventory, debris-flow and flood zones (2022) and critical zones
- **Presidencia del Consejo de Ministros / INDECI (gob.pe)**: official recommendations and emergency numbers, quoted word for word

The map:

- © OpenStreetMap contributors (ODbL), via Overpass API: neighbourhoods, schools, health centres, shelters, open spaces and drawn channels
- Base map: OpenFreeMap © OpenMapTiles, data from OpenStreetMap (fallback: OpenStreetMap standard tiles)
- Hillshade: Terrain Tiles (Tilezen Joerd, AWS Open Data). SRTM and GMTED2010 terrain data courtesy of the U.S. Geological Survey; ETOPO1 terrain data, U.S. National Oceanic and Atmospheric Administration
- MapLibre GL JS (3-Clause BSD licence)

The model, the ravines and the satellite images:

- MERIT Hydro v1.0.1 (Yamazaki et al., 2019; CC BY-NC 4.0 / ODbL 1.0): drainage area and height above the channel
- HydroSHEDS Free Flowing Rivers (Lehner & Grill, 2013; Grill et al., 2019): rivers
- SRTM (NASA / USGS): elevation and slope at 30 m
- CHIRPS (Climate Hazards Center, UC Santa Barbara): January to March rain
- JRC Global Surface Water (Pekel et al., 2016)
- GHSL 2020 (European Commission, JRC; CC BY 4.0): population and built-up surface
- Contains modified Copernicus Sentinel data (2016-2023): Sentinel-2 before/after images
- NOAA GFS: 48-hour rain forecast, today and March 2023
- Google Earth Engine (non-commercial use): where the model, the forecast and the images are computed

AI, messaging and type:

- Gemini API (Google, free tier): writes the assistant's answers and classifies report photos
- Google Identity Services: sign-in for web reports
- Telegram Bot API
- Wikimedia Commons: the 20 freely licensed photos used to test the classifier
- Fonts: Archivo and Martian Mono (SIL Open Font License), served by Google Fonts

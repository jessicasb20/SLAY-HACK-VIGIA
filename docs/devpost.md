<!--
  PARA EL EQUIPO (esto no se pega en Devpost):
  · Cada título de abajo es un campo del formulario de Devpost. Copien el texto que está debajo de cada uno.
  · Falta poner dos enlaces al final: el video y, si llegan a publicar la web, su dirección.
  · Las imágenes están en docs/capturas/. El orden sugerido está al final.
  · Los números de este texto salen del proyecto (data/modelo_metricas.json, umbral_lluvia.json, las pruebas).
    Si cambian un número en el código, cámbienlo aquí.
  · La comparación con SILVIA, Geoquebradas, SISMATE y Yape se volvió a comprobar el 9 dic 2026 con una búsqueda
    en fuentes públicas (los enlaces están en vigia-estado.md, sección 1). Cambiaron dos frases: Geoquebradas
    también está abierta a la ciudadanía (no es solo para autoridades) y SISMATE llega a los celulares de la
    zona afectada (no a todos). "We found no service..." sale de una sola búsqueda: no cambiarlo por "none exists".
-->

# VIGÍA

## Tagline

Is my neighbourhood at risk tonight? VIGÍA turns Peru's hazard maps, official warnings and rain forecasts into one plain answer, and lets neighbours upstream warn the people below.

## Inspiration

Lurigancho-Chosica is the district east of Lima where dry ravines come down to the Rímac river, through neighbourhoods where an estimated 230,000 people live. Most of the year the ravines carry no water. With summer rain, some of them activate as debris flows, called *huaicos* in Peru. In March 2023, during Cyclone Yaku, ravines in the district activated over seven days in a row.

The information needed to know whether tonight is dangerous already exists, but it is scattered and technical. SENAMHI, the weather service, publishes its ravine-activation warning as map polygons. INGEMMET, the geological survey, publishes hazard maps made for specialists. The rain forecast is a global model. The official recommendations sit on a government page. A neighbour would have to read four sources to answer one question: is my street at risk tonight, and what do I do?

And when a ravine does activate, the first people to see it are upstream. They have no direct way to tell the people below. Official warnings travel from the top down. So do debris flows. VIGÍA turns the photo taken by the neighbour upstream into a notice for everyone below.

## What it does

VIGÍA divides the district into 44 sectors and answers three questions for each one.

**How prone is the terrain here?** A Random Forest trained on INGEMMET's mapped hazard zones gives each sector a relative index from 0 to 100, with the factors behind it.

**Is something raising the alert today?** VIGÍA downloads SENAMHI's ravine-activation warning and the 48-hour rain forecast by itself. If either crosses its threshold, the sector's alert level rises, and the app says why.

**What should I do?** The official government text, quoted word for word, plus the emergency numbers, always on screen.

People reach it in three ways:

- **A map-first web app**, in Spanish and English. Type your neighbourhood or use your location and you get your sector's sheet: alert level, terrain index, forecast rain, nearby open spaces and what to do.
- **An AI assistant** that answers questions in plain language. It can only use the project's data, and every answer shows its sources and the time of each piece of data.
- **A Telegram bot** that sends a message when the alert level of your sector goes up.

Then there is the part we care about most, **"La quebrada avisa"** (the ravine warns). A neighbour sends a photo and a location, from the web app or from Telegram. Gemini classifies the photo as debris flow, flood or nothing. VIGÍA finds the ravine, follows it downstream, and notifies the subscribers of the sectors below on that same ravine. Fixed rules decide who is notified, not the model: one credible report sends a "neighbour notice", and two reports from different people within 30 minutes send a "community alert". Messages always say the report is unverified. They never tell anyone to evacuate and never promise arrival times.

Two more features exist to earn trust:

- **Replay of March 2023.** Pick a day of Cyclone Yaku and see what VIGÍA would have said that morning.
- **"How the AI works."** A plain-language page with the model's test results, the rules, the limits and the credits.

The app also has a colour-blind palette, three text sizes, high contrast, reduced motion and a read-aloud button.

### How it differs from what already exists

- **SILVIA (SENAMHI)** issues ravine-activation warnings that people look up on SENAMHI's website. VIGÍA uses them as a source and brings them down to the sector where you live.
- **Geoquebradas (Ministry of the Environment)** is a public map that estimates exposure down to district level, mainly to support decisions by regional and local authorities. VIGÍA goes down to 44 sectors and answers a neighbour's question.
- **SISMATE** broadcasts one-way alerts from the State to the mobile phones in an affected area.
- **Yape's "Reporta tu emergencia"** collects citizen reports for the authorities. In VIGÍA the notice goes back to the neighbours downstream.

We found no service in Peru that sends a neighbour's report back to the people downstream on the same ravine.

## How we built it

**Risk model.** Random Forest in Google Earth Engine, 200 trees, 30 m pixels. It learned from 2,327 points: 840 places where INGEMMET mapped a hazard and 1,487 random places away from them. It looks at eight terrain variables: elevation and slope (SRTM), drainage area and height above the channel (MERIT Hydro), distance to rivers and ravines, summer rain (CHIRPS) and historical surface water (JRC). A fixed rule on top marks low ground next to the two large rivers as flood-prone, because the hazard maps contain only six flood zones and the model alone missed river overflow.

**Validation.** We split the district into 2 km blocks and tested the model on blocks it never saw. On that test, what the map shows scores an AUC of 0.921 ± 0.016. In plain words: take one place with a mapped hazard and one without, and the map gives the higher index to the right one about 92 times out of 100. On a harder test, against 300 inhabited places with no mapped hazard, it scores 0.829.

**Alert rules.** Two triggers, written as code: a SENAMHI ravine-activation warning of Level 3 or higher for the district, or 15 mm of forecast rain in 48 hours (NOAA GFS). We measured how often the rain threshold is crossed: 6.3 % of rainy-season days over 1,057 days.

**Assistant.** Gemini with function calling. The model gets nine tools that read the project's data and must build its answer from what they return. The server, not the model, assembles the list of sources. Phone numbers, e-mails and ID numbers are stripped before anything is sent. Every number in an answer is checked against the tool results; if one is not there, the model is asked to correct it, and if it still is not, the answer is flagged.

**Ravine network.** 176 ravines traced pixel by pixel from MERIT Hydro and corrected with OpenStreetMap. Only the 126 with a second source behind them can receive reports.

**Stack.** Python and FastAPI, SQLite, python-telegram-bot, and a single-page map with MapLibre GL JS, with no framework and no build step. 241 automated tests run offline with Gemini, Telegram and Google sign-in simulated. Everything runs on free tiers and open data.

## Challenges we ran into

**Our damage-detection layer did not work, so we removed it.** We planned to detect mud and flooding from Sentinel satellite images. When we measured the automatic masks against the geologists' maps, only 3 % to 7 % of the "mud" fell inside debris-flow zones, against 31 % expected by chance. They were marking ploughed fields. The app now shows what the satellite did see, which is hillsides that turned green after the rains, and says clearly that it is not a damage map.

**Honest validation gives lower numbers.** A random train-test split gave an AUC of 0.953. Neighbouring points leak between the two sets, so we report the spatial-block result instead, and the hard test next to it.

**The model wrote "index 78 of 10100".** A language model can mistype a number in a safety answer. That is where the number check came from. Reading the answers one by one also turned up an invented emergency-kit list, so the prompt now forbids any advice that is not in the official text.

**Official data does not line up.** SENAMHI's warning polygons use a district boundary that does not match OpenStreetMap's. One morning a warning for the neighbouring districts touched 0.3 % of ours, a sliver along the border. Counted as a warning for the district, it would have put 25 sectors on high alert. We now require a warning to cover at least 1 % of the district.

**Free tiers.** The main Gemini model gave us 20 free requests a day. We built retries, a backup model and a fallback message with the emergency numbers, and we simulate the model in the tests.

## Accomplishments that we're proud of

- **We show the day we would have missed.** Replaying March 2023, VIGÍA would have raised the alert on 6 of the 7 days on which ravines activated. On 18 March it would have said nothing: no warning in force and a forecast below the threshold. The app says so on that day's screen.
- **The model never decides who gets warned.** It classifies a photo and writes answers. Who is notified, and at what level, is fixed code that anyone can read.
- **Every answer shows where it comes from**, with the time of the data, and says that VIGÍA does not replace official alerts.
- **Privacy by default.** Photos are not stored. For a web report we keep a one-way code derived from the Google account, with no name and no e-mail. Report locations are published rounded to about 100 m.
- **It costs nothing to run.** Free tiers and open data only.

## What we learned

- A negative result is worth publishing. Dropping the damage layer made the project more honest, and it confirmed our choice to train only on the geologists' maps.
- How a model is validated matters as much as the model. The gap between 0.953 and 0.921 is the gap between recognising a neighbourhood and recognising a hazard.
- An index is not a probability. More than a third of our training examples are hazards, far more than in reality, so we call the output a relative index everywhere and never show a percentage.
- A language model is safest when it is boxed in: tools instead of memory, sources assembled by the server, numbers checked, advice quoted from the official text.
- One episode cannot calibrate a threshold. Our thresholds are team decisions, and the app says that too.

## What's next for VIGÍA

- A field test of "La quebrada avisa" with real phones along one ravine. So far it has been tested with simulated services only.
- A full rainy season of data to calibrate the thresholds, working with people who know the ravines.
- Quechua and Aymara, reviewed by native speakers before release. A mistranslated warning is worse than none.
- A host that stays on. The app is live on a free trial host, which switches off when the trial credit runs out.
- The same pipeline for other districts of the Rímac valley. The data sources cover all of Peru.

## Built with

python, fastapi, google-earth-engine, gemini, random-forest, maplibre-gl-js, telegram-bot-api, sqlite, openstreetmap, sentinel-2, google-identity-services, javascript, html, css, pytest, docker

## Links

- Code: https://github.com/jessicasb20/SLAY-HACK-VIGIA
- Video: (add link)
- Live app: https://slay-hack-vigia-production.up.railway.app

## Images, in this order

1. `01-today.jpg`: The Today panel. Where do you live, what is raising the alert, how well the model does.
2. `02-sector.jpg`: A sector's sheet. Alert level, terrain index and the reasons behind both.
3. `07-assistant.jpg`: The assistant answering a real question with the project's data.
4. `04-photo-report-result.jpg`: Result of a photo report (test data).
5. `05-report-on-map-downstream.jpg`: The report on the map with its route downstream (test data).
6. `06-notices-timeline.jpg`: Timeline of notices sent, with the reason for each decision (test data).
7. `03-replay-13-march-2023.jpg`: Replay of 13 March 2023, labelled as a simulation.
8. `10-march-2023-day-by-day.jpg`: March 2023 day by day, including the miss on 18 March.
9. `09-how-well-the-model-works.jpg`: "How the AI works", the model's test without jargon.
10. `13-accessibility-settings.jpg`: Language, colour-blind palette, text size, contrast and motion.
11. `11-phone-today.jpg` and `12-phone-sector.jpg`: The same app on a phone.

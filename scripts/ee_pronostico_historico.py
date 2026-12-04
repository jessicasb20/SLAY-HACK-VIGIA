"""Qué pronosticaba el GFS en marzo de 2023 y qué tan seguido pasa del umbral de lluvia.

Genera en data/:
    pronostico_marzo_2023.json  la lluvia pronosticada a 48 horas, día por día del 8 al 21 de marzo
                                de 2023, con los mismos campos que data/pronostico.json (para el
                                modo Repetición)
    umbral_lluvia.json          cuántos días de cada temporada de lluvias (diciembre a abril, desde
                                diciembre de 2019) el pronóstico pasó de 5, 10, 15... mm: sirve para
                                revisar el umbral UMBRAL_LLUVIA_MM de app/herramientas.py

Para cada día se usa la corrida de las 12:00 UTC (07:00 de Lima), que cubre desde esa mañana hasta
la mañana de dos días después. El número que se compara con el umbral es el mismo que usa la
alerta: el máximo dentro del distrito. Hasta el 3 dic 2026 se usaba el mayor entre ese máximo y
el de 15 km alrededor, con 10 mm: se cumplía el 63 % de los días de la temporada (los alrededores
incluyen la sierra, donde llueve casi a diario), así que se cambió con los datos de este script.

Ojo: esto mide qué tan seguido el pronóstico pasa del umbral, no si acierta. Para saber si acierta
harían falta las fechas de todos los huaicos, y solo tenemos las de marzo de 2023.

Correr desde la raíz del repo (tarda varios minutos):
    uv run python scripts/ee_pronostico_historico.py
"""
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

import ee
from shapely.geometry import shape

from ee_pronostico import BANDA, DATA, HORAS, RADIO_ALREDEDORES_M, TRAMOS

sys.stdout.reconfigure(encoding="utf-8")

# ----------------------------- parámetros ajustables -----------------------------
HORA_CORRIDA_UTC = 12                       # 07:00 de Lima
REPETICION = (date(2023, 3, 8), date(2023, 3, 21))   # los mismos días que data/senamhi/avisos_marzo_2023.json
PRIMERA_TEMPORADA = 2020                    # temporada dic 2019 - abr 2020: desde ahí el archivo del GFS es uniforme
UMBRALES_MM = [5, 10, 15, 20, 30, 40]
UMBRAL_ACTUAL_MM = 15                       # igual que UMBRAL_LLUVIA_MM en app/herramientas.py
# Días con huaicos confirmados en el distrito (ciclón Yaku; ver CLAUDE.md)
EVENTO_2023 = (date(2023, 3, 12), date(2023, 3, 18))
# ----------------------------------------------------------------------------------


def dias(desde, hasta):
    return [desde + timedelta(days=i) for i in range((hasta - desde).days + 1)]


def lluvia_48h(dia):
    """Imagen con los mm acumulados en 48 h según la corrida de ese día, y cuántos tramos de 6 h tiene."""
    corrida = ee.Date(dia).advance(HORA_CORRIDA_UTC, "hour")
    tramos = (ee.ImageCollection("NOAA/GFS0P25").filterDate(corrida, corrida.advance(1, "hour"))
              .filter(ee.Filter.eq("creation_time", corrida.millis()))
              .filter(ee.Filter.inList("forecast_hours", TRAMOS)))
    # Si falta la corrida, la suma queda vacía: se rellena con una imagen sin datos para que no dé error
    lluvia = ee.Image(ee.Algorithms.If(tramos.size().gt(0), tramos.select(BANDA).sum(),
                                       ee.Image.constant(0).selfMask())).rename("mm")
    return lluvia, tramos.size()


def serie(fechas, aoi):
    """Para cada día: lluvia promedio y máxima en el distrito y máxima en los alrededores (mm en 48 h)."""
    alrededores = aoi.buffer(RADIO_ALREDEDORES_M)

    def un_dia(texto):
        lluvia, n = lluvia_48h(texto)
        suave = lluvia.resample("bilinear")  # igual que scripts/ee_pronostico.py
        distrito = suave.reduceRegion(ee.Reducer.mean().combine(ee.Reducer.max(), sharedInputs=True), aoi, 1000,
                                      maxPixels=1e8)
        return ee.Feature(None, {"fecha": texto, "tramos": n, "promedio": distrito.get("mm_mean"),
                                 "maximo": distrito.get("mm_max"),
                                 "alrededores": lluvia.reduceRegion(ee.Reducer.max(), alrededores, 5000).get("mm")})

    fc = ee.FeatureCollection(ee.List([f.isoformat() for f in fechas]).map(un_dia))
    filas = {}
    for f in fc.getInfo()["features"]:
        p = f["properties"]
        if p["tramos"] == len(TRAMOS) and p.get("alrededores") is not None:
            filas[p["fecha"]] = {"promedio_mm": round(p["promedio"], 1), "maximo_mm": round(p["maximo"], 1),
                                 "alrededores_maximo_mm": round(p["alrededores"], 1),
                                 "mayor_mm": round(max(p["maximo"], p["alrededores"]), 1)}
    return filas


def por_sector(dia, centros):
    lluvia, _ = lluvia_48h(dia.isoformat())
    filas = (lluvia.resample("bilinear").reduceRegions(collection=centros, reducer=ee.Reducer.first(), scale=1000)
             .reduceColumns(ee.Reducer.toList(2), ["id", "first"]).get("list").getInfo())
    return {sid: round(mm, 1) for sid, mm in filas}


def main():
    ee.Initialize(project=os.getenv("EE_PROJECT"))
    limite = json.loads((DATA / "limite.geojson").read_text(encoding="utf-8"))
    sectores = json.loads((DATA / "sectores.geojson").read_text(encoding="utf-8"))
    aoi = ee.Geometry(limite["features"][0]["geometry"])
    centros = ee.FeatureCollection([
        ee.Feature(ee.Geometry.Point(list(shape(f["geometry"]).representative_point().coords)[0]),
                   {"id": f["properties"]["id"]}) for f in sectores["features"]])
    limites_gfs = ("El GFS tiene cuadros de unos 27 km: indica si se espera lluvia en la zona, no cuánto caerá en cada "
                   "barrio. Es un pronóstico global, no el pronóstico oficial del SENAMHI.")

    # ---------- 1. Repetición de marzo de 2023 ----------
    print("Pronóstico de marzo de 2023...")
    fechas = dias(*REPETICION)
    resumen = serie(fechas, aoi)
    avisos = {d["fecha"]: d for d in json.loads(
        (DATA / "senamhi" / "avisos_marzo_2023.json").read_text(encoding="utf-8"))["dias"]}
    lista = []
    for f in fechas:
        r = resumen.get(f.isoformat())
        if not r:
            print(f"   {f}: falta la corrida en el archivo")
            continue
        corrida = datetime(f.year, f.month, f.day, HORA_CORRIDA_UTC, tzinfo=timezone.utc)
        lista.append({
            "fecha": f.isoformat(), "corrida_utc": corrida.isoformat(timespec="minutes"),
            "desde_utc": corrida.isoformat(timespec="minutes"),
            "hasta_utc": (corrida + timedelta(hours=HORAS)).isoformat(timespec="minutes"),
            "distrito": {"promedio_mm": r["promedio_mm"], "maximo_mm": r["maximo_mm"]},
            "alrededores_maximo_mm": r["alrededores_maximo_mm"], "mayor_mm": r["mayor_mm"],
            "supera_umbral": r["maximo_mm"] >= UMBRAL_ACTUAL_MM,
            "hubo_huaicos": EVENTO_2023[0] <= f <= EVENTO_2023[1],
            "aviso_senamhi": avisos.get(f.isoformat(), {}).get("color"),
            "sectores": por_sector(f, centros),
        })
        d = lista[-1]
        print(f"   {f:%d %b}: máximo del distrito {d['distrito']['maximo_mm']:5.1f} mm "
              f"{'(pasa el umbral)' if d['supera_umbral'] else '                '} · alrededores "
              f"{d['alrededores_maximo_mm']:5.1f} mm · aviso SENAMHI {d['aviso_senamhi'] or '-':8} · {'HUAICOS' if d['hubo_huaicos'] else ''}")
    (DATA / "pronostico_marzo_2023.json").write_text(json.dumps({
        "fuente": "NOAA GFS 0,25° (Google Earth Engine, NOAA/GFS0P25), corridas archivadas",
        "generado": datetime.now().astimezone().isoformat(timespec="minutes"),
        "que_es": f"Lo que pronosticaba el GFS cada día a las {HORA_CORRIDA_UTC}:00 UTC (07:00 de Lima) para las "
                  f"{HORAS} horas siguientes. No es la lluvia que cayó.",
        "horas": HORAS, "unidad": f"mm acumulados en {HORAS} horas", "alrededores_km": RADIO_ALREDEDORES_M // 1000,
        "umbral_mm": UMBRAL_ACTUAL_MM, "umbral_se_compara_con": "distrito.maximo_mm",
        "hubo_huaicos_nota": "Días del 12 al 18 de marzo de 2023 (ciclón Yaku), cuando se activaron quebradas del "
                             "distrito según la prensa y el INDECI. No tenemos la fecha exacta de cada quebrada.",
        "aviso_senamhi_nota": "Color del aviso meteorológico de lluvia del SENAMHI ese día en el distrito "
                              "(data/senamhi/avisos_marzo_2023.json).",
        "limites": limites_gfs, "dias": lista}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✔ data/pronostico_marzo_2023.json ({len(lista)} días)")

    # ---------- 2. Qué tan seguido se pasa del umbral ----------
    print("Temporadas de lluvia (diciembre a abril)...")
    hoy = date.today()
    temporadas, todos = [], {}
    for anio in range(PRIMERA_TEMPORADA, hoy.year + 2):
        desde, hasta = date(anio - 1, 12, 1), min(date(anio, 4, 30), hoy - timedelta(days=3))
        if hasta < desde:
            break
        filas = serie(dias(desde, hasta), aoi)
        todos.update(filas)
        mayores = sorted(v["maximo_mm"] for v in filas.values())
        temporadas.append({
            "temporada": f"dic {anio - 1} - abr {anio}", "dias_con_dato": len(mayores),
            "completa": hasta == date(anio, 4, 30),
            "dias_sobre_umbral": {str(u): sum(m >= u for m in mayores) for u in UMBRALES_MM},
            "mediana_mm": mayores[len(mayores) // 2], "maximo_mm": mayores[-1],
            "dia_del_maximo": max(filas, key=lambda k: filas[k]["maximo_mm"]),
        })
        t = temporadas[-1]
        print(f"   {t['temporada']}: {t['dias_con_dato']} días; pasan de "
              + ", ".join(f"{u} mm: {t['dias_sobre_umbral'][str(u)]}" for u in UMBRALES_MM)
              + f"; máximo {t['maximo_mm']} mm el {t['dia_del_maximo']}")
    total = len(todos)
    evento = [todos[f.isoformat()]["maximo_mm"] for f in dias(*EVENTO_2023) if f.isoformat() in todos]
    # Las tres formas de resumir la lluvia del día, para comparar cuál separa mejor marzo de 2023 del resto
    medidas = {"maximo_mm": "máximo dentro del distrito (lo que usa la alerta)",
               "mayor_mm": "el mayor entre el máximo del distrito y el máximo en los alrededores "
                           "(lo que usaba la alerta hasta el 3 dic 2026, con 10 mm)",
               "promedio_mm": "promedio del distrito"}
    comparacion = {}
    for clave, que_es in medidas.items():
        valores = sorted(v[clave] for v in todos.values())
        en_evento = {f.isoformat(): todos[f.isoformat()][clave] for f in dias(*EVENTO_2023) if f.isoformat() in todos}
        comparacion[clave] = {
            "que_es": que_es,
            "pct_dias_sobre_umbral": {str(u): round(100 * sum(v >= u for v in valores) / total, 1) for u in UMBRALES_MM},
            "percentiles_mm": {str(q): valores[min(total - 1, int(total * q / 100))] for q in (50, 75, 90, 95, 99)},
            "marzo_2023_mm": en_evento,
            "dias_de_marzo_2023_sobre_umbral": {str(u): sum(v >= u for v in en_evento.values()) for u in UMBRALES_MM},
        }
    (DATA / "umbral_lluvia.json").write_text(json.dumps({
        "fuente": "NOAA GFS 0,25° (Google Earth Engine, NOAA/GFS0P25), corridas archivadas",
        "generado": datetime.now().astimezone().isoformat(timespec="minutes"),
        "que_mide": f"Para cada día de diciembre a abril, el pronóstico de lluvia a {HORAS} horas de la corrida de las "
                    f"{HORA_CORRIDA_UTC}:00 UTC: el máximo dentro del distrito (el mismo número que usa la alerta de "
                    f"VIGÍA). En comparacion_de_medidas están también el promedio del distrito y el máximo contando "
                    f"{RADIO_ALREDEDORES_M // 1000} km alrededor.",
        "umbral_actual_mm": UMBRAL_ACTUAL_MM, "dias_en_total": total,
        "pct_dias_sobre_umbral": {str(u): round(100 * sum(v["maximo_mm"] >= u for v in todos.values()) / total, 1)
                                  for u in UMBRALES_MM},
        "marzo_2023": {"dias": [f.isoformat() for f in dias(*EVENTO_2023)], "maximo_mm_por_dia": evento,
                       "minimo_mm": min(evento), "maximo_mm": max(evento)},
        "limites": ["Mide qué tan seguido el pronóstico pasa de cada umbral, no si acierta: solo conocemos las fechas "
                    "de los huaicos de marzo de 2023, y con un solo episodio no se puede calcular una tasa de aciertos.",
                    limites_gfs],
        "comparacion_de_medidas": comparacion,
        "temporadas": temporadas,
        "serie": {k: [v["mayor_mm"], v["maximo_mm"], v["promedio_mm"]] for k, v in sorted(todos.items())},
        "serie_columnas": ["mayor_mm", "maximo_mm", "promedio_mm"],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✔ data/umbral_lluvia.json ({total} días)")
    print("   días que pasan de cada umbral: " + ", ".join(
        f"{u} mm: {100 * sum(v['maximo_mm'] >= u for v in todos.values()) / total:.1f} %" for u in UMBRALES_MM))
    print(f"   12 al 18 de marzo de 2023: entre {min(evento)} y {max(evento)} mm")
    for clave, c in comparacion.items():
        print(f"   {clave}: % de días sobre cada umbral {c['pct_dias_sobre_umbral']}; percentiles {c['percentiles_mm']}")
        print(f"      días del 12 al 18 mar 2023 sobre cada umbral (de {len(c['marzo_2023_mm'])}): "
              f"{c['dias_de_marzo_2023_sobre_umbral']}; valores {list(c['marzo_2023_mm'].values())}")


if __name__ == "__main__":
    main()

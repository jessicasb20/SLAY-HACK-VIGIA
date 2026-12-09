"""Lluvia pronosticada para las próximas 48 horas (GFS de la NOAA, en Earth Engine).

Guarda data/pronostico.json con los milímetros esperados en cada sector. La web, el bot y
el asistente solo leen ese archivo: hay que correr este script cada vez que se quiera
actualizar el pronóstico (la NOAA publica una corrida nueva cada 6 horas).

Ojo: el GFS tiene cuadros de unos 27 km, casi el ancho del distrito. Sirve para saber si
se espera lluvia en la zona, no para distinguir un barrio de otro. Por eso también se guarda
el máximo en 15 km alrededor: las quebradas se activan con la lluvia que cae cerro arriba.

Correr desde la raíz del repo:
    uv run python scripts/ee_pronostico.py
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import ee
from dotenv import load_dotenv
from shapely.geometry import shape

from ee_sesion import iniciar

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
load_dotenv(RAIZ / ".env")
sys.stdout.reconfigure(encoding="utf-8")

HORAS = 48
RADIO_ALREDEDORES_M = 15_000
BANDA = "total_precipitation_surface"
# En el GFS de Earth Engine la lluvia se acumula en tramos de 6 horas (1-6, 7-12...):
# la suma de las horas 6, 12, ..., 48 da el total de las 48 horas.
TRAMOS = list(range(6, HORAS + 1, 6))


def ultima_corrida_completa(col):
    """La corrida más reciente que ya tiene todas las horas hasta 48 (la última puede estar subiendo)."""
    corridas = col.aggregate_array("creation_time").distinct().sort().getInfo()
    for corrida in reversed(corridas):
        tramos = col.filter(ee.Filter.eq("creation_time", corrida)).filter(ee.Filter.inList("forecast_hours", TRAMOS))
        if tramos.size().getInfo() == len(TRAMOS):
            return corrida, tramos
    raise SystemExit("No hay ninguna corrida completa del GFS en los últimos 2 días.")


def main():
    iniciar()   # sesión local en las PCs; cuenta de servicio en el servidor (scripts/ee_sesion.py)
    limite = json.loads((DATA / "limite.geojson").read_text(encoding="utf-8"))
    sectores = json.loads((DATA / "sectores.geojson").read_text(encoding="utf-8"))
    aoi = ee.Geometry(limite["features"][0]["geometry"])

    ahora = datetime.now(timezone.utc)
    col = ee.ImageCollection("NOAA/GFS0P25").filterDate((ahora - timedelta(days=2)).strftime("%Y-%m-%d"),
                                                        (ahora + timedelta(days=1)).strftime("%Y-%m-%d"))
    corrida_ms, tramos = ultima_corrida_completa(col)
    corrida = datetime.fromtimestamp(corrida_ms / 1000, tz=timezone.utc)
    lluvia = tramos.select(BANDA).sum().rename("mm")  # mm (kg/m²) en 48 h
    suave = lluvia.resample("bilinear")               # interpola entre los cuadros de 27 km

    # Un valor por sector, leído en su centro
    centros = ee.FeatureCollection([
        ee.Feature(ee.Geometry.Point(list(shape(f["geometry"]).representative_point().coords)[0]),
                   {"id": f["properties"]["id"]}) for f in sectores["features"]])
    filas = (suave.reduceRegions(collection=centros, reducer=ee.Reducer.first(), scale=1000)
             .reduceColumns(ee.Reducer.toList(2), ["id", "first"]).get("list").getInfo())
    por_sector = {sid: round(mm, 1) for sid, mm in filas}
    distrito = suave.reduceRegion(ee.Reducer.mean().combine(ee.Reducer.max(), sharedInputs=True),
                                  aoi, 1000, maxPixels=1e8).getInfo()
    alrededores = lluvia.reduceRegion(ee.Reducer.max(), aoi.buffer(RADIO_ALREDEDORES_M), 5000).getInfo()["mm"]

    salida = {
        "fuente": "NOAA GFS 0,25° (Google Earth Engine, NOAA/GFS0P25)",
        "corrida_utc": corrida.isoformat(timespec="minutes"),
        "generado": datetime.now().astimezone().isoformat(timespec="minutes"),
        "horas": HORAS,
        "desde_utc": corrida.isoformat(timespec="minutes"),
        "hasta_utc": (corrida + timedelta(hours=HORAS)).isoformat(timespec="minutes"),
        "unidad": "mm acumulados en 48 horas",
        "distrito": {"promedio_mm": round(distrito["mm_mean"], 1), "maximo_mm": round(distrito["mm_max"], 1)},
        "alrededores_maximo_mm": round(alrededores, 1),
        "alrededores_km": RADIO_ALREDEDORES_M // 1000,
        "sectores": por_sector,
        "limites": "El GFS tiene cuadros de unos 27 km: indica si se espera lluvia en la zona, no cuánto caerá "
                   "en cada barrio. Es un pronóstico global, no el pronóstico oficial del SENAMHI.",
    }
    (DATA / "pronostico.json").write_text(json.dumps(salida, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Corrida del GFS: {corrida:%d %b %Y %H:%M} UTC (cubre hasta {corrida + timedelta(hours=HORAS):%d %b %H:%M} UTC)")
    print(f"Lluvia en 48 h: distrito promedio {salida['distrito']['promedio_mm']} mm, máximo "
          f"{salida['distrito']['maximo_mm']} mm; máximo en {RADIO_ALREDEDORES_M // 1000} km alrededor "
          f"{salida['alrededores_maximo_mm']} mm")
    print(f"✔ data/pronostico.json ({len(por_sector)} sectores)")


if __name__ == "__main__":
    main()

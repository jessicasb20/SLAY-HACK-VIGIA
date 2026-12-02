"""Día 2: arma en Earth Engine la tabla de entrenamiento del modelo de riesgo.

Qué hace:
  1. Calcula las variables de cada punto del distrito (pendiente, quebradas, ríos,
     zona construida, agua histórica, lluvia).
  2. Junta ejemplos POSITIVOS (lugares donde hubo huaico o inundación):
       - INGEMMET (data/ingemmet/, lo descargó Jessica): puntos del inventario y puntos
         al azar dentro de las zonas de huaico e inundación mapeadas. Es lo más confiable.
       - cambios en Sentinel-2 antes/después de 2017 y 2023 (lodo en quebradas)
       - zonas que el radar Sentinel-1 vio inundadas en 2017 y 2023 (junto al río)
  3. Elige ejemplos NEGATIVOS al azar, lejos de los positivos y fuera de las zonas
     mapeadas y de los cambios detectados.
  4. Lee las variables en todos los puntos y guarda:
       data/entrenamiento.csv       la tabla para entrenar el Random Forest (día 3)
       data/entrenamiento.geojson   los mismos puntos, para verlos en el mapa
       data/variables_sectores.csv  promedio de las variables por sector (para predecir el día 3)
     y agrega la población (GHSL 2020) a cada sector en data/sectores.geojson.

Correr desde la raíz del repo (tarda unos minutos):
    uv run python scripts/ee_tabla_entrenamiento.py
"""
import csv
import json
import os
import random
from collections import Counter
from pathlib import Path

import ee
from dotenv import load_dotenv
from shapely.geometry import Point, shape
from shapely.ops import unary_union

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
load_dotenv(RAIZ / ".env")

# ----------------------------- parámetros ajustables -----------------------------
ESCALA = 30                 # metros por píxel al leer las variables
UMBRAL_QUEBRADA_KM2 = 0.5   # área de drenaje mínima (km²) para considerar un cauce o quebrada
N_SENTINEL2 = 100           # máximo de positivos por cambios de Sentinel-2, por evento
N_SENTINEL1 = 60            # máximo de positivos por inundación vista por radar, por evento
MAX_PUNTOS_ZONAS = 400      # máximo de puntos sacados de las zonas mapeadas del INGEMMET
RADIO_EXCLUSION_M = 300     # los negativos se eligen a más de esta distancia de un positivo
SEMILLA = 42

# Fechas confirmadas: 2017 = Niño Costero (huaicos del 16 ene y del 15-17 mar, desborde del
# Huaycoloro); 2023 = ciclón Yaku (quebradas activas del 12 al 18 mar). "antes" es la temporada
# seca previa (cielo despejado); "despues_*" son las ventanas para buscar los cambios.
EVENTOS = {
    "2017": {
        "s2": "COPERNICUS/S2_HARMONIZED",       # en Perú no hay Sentinel-2 nivel 2A antes de 2019
        "antes": ("2016-07-01", "2016-12-15"),
        "despues_s2": ("2017-03-25", "2017-06-30"),
        "despues_s1": ("2017-03-12", "2017-03-31"),
    },
    "2023": {
        "s2": "COPERNICUS/S2_SR_HARMONIZED",
        "antes": ("2022-07-01", "2022-12-15"),
        "despues_s2": ("2023-03-22", "2023-06-30"),
        "despues_s1": ("2023-03-10", "2023-03-31"),
    },
}
# Criterios de cambio (súbelos si ves demasiados puntos falsos en el mapa)
S2_CAIDA_NDVI = -0.05       # la vegetación baja al menos esto...
S2_SUBE_BRILLO = 0.03       # ...y el suelo se ve más claro (lodo seco, piedras)
S2_MAX_DIST_QUEBRADA = 120  # m: el lodo se deposita en el cauce o junto a él
S2_MAX_PENDIENTE = 20       # grados: zona de depósito, no ladera
S1_CAIDA_DB = -3            # el radar se oscurece (agua lisa)
S1_MAX_DB = -15
S1_MAX_ALTURA_CAUCE = 5     # m sobre el cauce más cercano
# ----------------------------------------------------------------------------------

# Tipos del INGEMMET que cuentan como positivos, y cómo se llaman en VIGÍA
TIPOS_INGEMMET = {"Flujo de detritos": "huaico", "Inundación fluvial": "inundacion",
                  "Erosión fluvial": "inundacion"}

BANDAS = ["elevacion", "pendiente", "log_area_drenaje", "altura_sobre_cauce", "dist_quebrada",
          "dist_rio", "frac_construida", "agua_historica", "lluvia_ene_mar"]


def leer(nombre):
    ruta = DATA / f"{nombre}.geojson"  # nombre puede incluir subcarpeta: "ingemmet/inventario"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


def variables(aoi):
    srtm = ee.Image("USGS/SRTMGL1_003")
    merit = ee.Image("MERIT/Hydro/v1_0_1")
    area_drenaje = merit.select("upa")  # km² de cuenca aguas arriba de cada píxel
    quebradas = area_drenaje.gte(UMBRAL_QUEBRADA_KM2)
    rios = ee.FeatureCollection("WWF/HydroSHEDS/v1/FreeFlowingRivers").filterBounds(aoi.buffer(10000))
    chirps = (ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY")
              .filterDate("2000-01-01", "2025-01-01")
              .filter(ee.Filter.calendarRange(1, 3, "month")))
    return ee.Image.cat([
        srtm.rename("elevacion"),
        ee.Terrain.slope(srtm).rename("pendiente"),
        area_drenaje.max(0.001).log10().rename("log_area_drenaje"),
        merit.select("hnd").rename("altura_sobre_cauce"),
        quebradas.distance(ee.Kernel.euclidean(3000, "meters")).unmask(3000).rename("dist_quebrada"),
        rios.distance(10000).unmask(10000).rename("dist_rio"),
        ee.Image("JRC/GHSL/P2023A/GHS_BUILT_S/2020").select("built_surface").divide(10000)
          .rename("frac_construida"),
        ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0).rename("agua_historica"),
        chirps.sum().divide(25).rename("lluvia_ene_mar"),  # mm promedio de enero a marzo
    ]).float()


def s2_mediana(coleccion, inicio, fin, aoi):
    """Mediana sin nubes de Sentinel-2 (usa la probabilidad de nube oficial)."""
    s2 = ee.ImageCollection(coleccion).filterBounds(aoi).filterDate(inicio, fin)
    nubes = ee.ImageCollection("COPERNICUS/S2_CLOUD_PROBABILITY").filterBounds(aoi).filterDate(inicio, fin)
    unidas = ee.Join.saveFirst("nube").apply(
        primary=s2, secondary=nubes,
        condition=ee.Filter.equals(leftField="system:index", rightField="system:index"))

    def limpiar(img):
        img = ee.Image(img)
        prob = ee.Image(img.get("nube")).select("probability")
        return img.select(["B2", "B3", "B4", "B8"]).divide(10000).updateMask(prob.lt(40))

    return ee.ImageCollection(unidas).filter(ee.Filter.notNull(["nube"])).map(limpiar).median()


def cambios_sentinel2(ev, aoi, var):
    antes = s2_mediana(ev["s2"], *ev["antes"], aoi)
    despues = s2_mediana(ev["s2"], *ev["despues_s2"], aoi)
    ndvi = lambda i: i.normalizedDifference(["B8", "B4"])
    brillo = lambda i: i.select(["B2", "B3", "B4"]).reduce(ee.Reducer.mean())
    return (ndvi(despues).subtract(ndvi(antes)).lt(S2_CAIDA_NDVI)
            .And(brillo(despues).subtract(brillo(antes)).gt(S2_SUBE_BRILLO))
            .And(var.select("dist_quebrada").lte(S2_MAX_DIST_QUEBRADA))
            .And(var.select("pendiente").lte(S2_MAX_PENDIENTE))
            .And(var.select("agua_historica").lt(10)))  # no contar el cauce normal del Rímac


def inundacion_sentinel1(ev, aoi, var):
    col = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(aoi)
           .filter(ee.Filter.eq("instrumentMode", "IW"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
           .select("VV"))
    antes = col.filterDate(*ev["antes"])
    despues = col.filterDate(*ev["despues_s1"])
    if antes.size().getInfo() == 0 or despues.size().getInfo() == 0:
        return None
    pre, post = antes.median(), despues.min()  # min = el momento más "mojado"
    return (post.subtract(pre).lt(S1_CAIDA_DB)
            .And(post.lt(S1_MAX_DB))
            .And(var.select("altura_sobre_cauce").lte(S1_MAX_ALTURA_CAUCE))
            .And(var.select("pendiente").lt(5))
            .And(var.select("agua_historica").lt(50)))


def puntos_al_azar(geom, n, rng):
    """n puntos al azar dentro de un polígono (shapely), siempre los mismos con la misma semilla."""
    minx, miny, maxx, maxy = geom.bounds
    pts, intentos = [], 0
    while len(pts) < n and intentos < n * 200:
        intentos += 1
        p = Point(rng.uniform(minx, maxx), rng.uniform(miny, maxy))
        if geom.contains(p):
            pts.append(p)
    return pts


def ee_punto(p, props):
    return ee.Feature(ee.Geometry.Point([round(p.x, 6), round(p.y, 6)]), props)


def muestrear(mascara, n, aoi, props, semilla):
    pts = (mascara.selfMask().toByte().rename("m")
           .stratifiedSample(numPoints=n, classBand="m", region=aoi, scale=ESCALA,
                             seed=semilla, geometries=True, tileScale=4))
    return pts.map(lambda f: ee.Feature(f.geometry(), props))


def main():
    ee.Initialize(project=os.getenv("EE_PROJECT"))
    limite = leer("limite")
    distrito = shape(limite["features"][0]["geometry"]).buffer(0)
    aoi = ee.Geometry(limite["features"][0]["geometry"])
    var = variables(aoi)

    rng = random.Random(SEMILLA)

    # 1) Positivos del INGEMMET (se arman aquí, en Python, para no subir 4 MB de polígonos)
    positivos, zonas = [], []
    inventario = leer("ingemmet/inventario")
    procesos = leer("ingemmet/procesos")
    if not inventario or not procesos:
        raise SystemExit("Falta data/ingemmet/. Haz git pull: Jessica ya subió esos archivos.")
    for f in inventario["features"]:
        tipo = TIPOS_INGEMMET.get(f["properties"].get("tipo"))
        pt = shape(f["geometry"])
        if tipo and distrito.contains(pt):
            positivos.append((pt, {"clase": 1, "tipo": tipo, "fuente": "INGEMMET inventario",
                                   "evento": "inventario"}))
    for f in procesos["features"]:
        tipo = TIPOS_INGEMMET.get(f["properties"].get("tipo"))
        if tipo and f["properties"].get("estado") != "Inactivo-relicto":  # relicto = muy antiguo
            zona = shape(f["geometry"]).buffer(0).intersection(distrito)
            if not zona.is_empty:
                zonas.append((zona, tipo))
    area_total = sum(z.area for z, _ in zonas)
    for zona, tipo in zonas:  # más puntos en las zonas más grandes, al menos 1 por zona
        n = max(1, round(MAX_PUNTOS_ZONAS * zona.area / area_total))
        for pt in puntos_al_azar(zona, n, rng):
            positivos.append((pt, {"clase": 1, "tipo": tipo, "fuente": "INGEMMET zonas",
                                   "evento": "mapa 2022"}))
    print(f"INGEMMET: {len(positivos)} positivos ({len(zonas)} zonas de huaico/inundación)")
    pos = ee.FeatureCollection([ee_punto(p, props) for p, props in positivos])

    # 2) Positivos detectados por satélite
    candidatos = ee.Image(0)
    for anio, ev in EVENTOS.items():
        m2 = cambios_sentinel2(ev, aoi, var)
        pos = pos.merge(muestrear(m2, N_SENTINEL2, aoi, {"clase": 1, "tipo": "huaico",
                                  "fuente": "Sentinel-2", "evento": anio}, SEMILLA))
        candidatos = candidatos.Or(m2.unmask(0))
        m1 = inundacion_sentinel1(ev, aoi, var)
        if m1 is None:
            print(f"⚠ {anio}: no hay imágenes Sentinel-1 en las fechas elegidas")
        else:
            pos = pos.merge(muestrear(m1, N_SENTINEL1, aoi, {"clase": 1, "tipo": "inundacion",
                                      "fuente": "Sentinel-1", "evento": anio}, SEMILLA + 1))
            candidatos = candidatos.Or(m1.unmask(0))

    n_pos = pos.size().getInfo()
    print(f"Positivos en total (INGEMMET + satélite): {n_pos}")

    # 3) Negativos: al azar, lejos de los puntos del INGEMMET y fuera de sus zonas mapeadas.
    #    Los que caigan en un cambio satelital se descartan después de leer la banda "candidato".
    radio = RADIO_EXCLUSION_M / 111_000  # metros a grados, aprox. a esta latitud
    prohibido = unary_union([p.buffer(radio) for p, _ in positivos] + [z.buffer(radio / 3) for z, _ in zonas])
    libre = distrito.difference(prohibido)
    n_neg = min(max(2 * n_pos, 300), 1500)
    negativos = puntos_al_azar(libre, int(n_neg * 1.2), rng)  # 20 % extra por los descartes
    neg = ee.FeatureCollection([ee_punto(p, {"clase": 0, "tipo": "ninguno", "fuente": "aleatorio",
                                             "evento": "ninguno"}) for p in negativos])
    var = var.addBands(candidatos.rename("candidato"))

    # 4) Leer las variables en cada punto
    print("Leyendo variables en Earth Engine (puede tardar unos minutos)...")
    tabla = var.sampleRegions(collection=pos.merge(neg), properties=["clase", "tipo", "fuente", "evento"],
                              scale=ESCALA, geometries=True, tileScale=4).getInfo()
    filas, descartados, neg_ok = [], 0, 0
    feats_ok = []
    for f in tabla["features"]:
        p = f["properties"]
        if p["clase"] == 0 and (p.pop("candidato", 0) == 1 or neg_ok >= n_neg):
            descartados += 1
            continue
        p.pop("candidato", None)
        neg_ok += p["clase"] == 0
        lon, lat = f["geometry"]["coordinates"]
        filas.append({"lon": round(lon, 6), "lat": round(lat, 6), **p})
        feats_ok.append(f)
    tabla["features"] = feats_ok
    columnas = ["lon", "lat", "clase", "tipo", "fuente", "evento"] + BANDAS
    with open(DATA / "entrenamiento.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=columnas, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)
    (DATA / "entrenamiento.geojson").write_text(json.dumps(tabla, ensure_ascii=False), encoding="utf-8")

    # 5) Variables y población por sector (para predecir y mostrar el día 3)
    sectores = leer("sectores")
    fc_sect = ee.FeatureCollection([ee.Feature(ee.Geometry(f["geometry"]), {"id": f["properties"]["id"]})
                                    for f in sectores["features"]])
    medias = var.select(BANDAS).reduceRegions(collection=fc_sect, reducer=ee.Reducer.mean(),
                               scale=ESCALA, tileScale=4).getInfo()
    pob = (ee.Image("JRC/GHSL/P2023A/GHS_POP/2020").select("population_count")
           .reduceRegions(collection=fc_sect, reducer=ee.Reducer.sum(), scale=100).getInfo())
    pob_por_id = {f["properties"]["id"]: round(f["properties"].get("sum") or 0) for f in pob["features"]}
    with open(DATA / "variables_sectores.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id"] + BANDAS + ["poblacion"], extrasaction="ignore")
        w.writeheader()
        for f in medias["features"]:
            p = f["properties"]
            w.writerow({**p, "poblacion": pob_por_id.get(p["id"], 0)})
    for f in sectores["features"]:
        f["properties"]["poblacion"] = pob_por_id.get(f["properties"]["id"], 0)
    (DATA / "sectores.geojson").write_text(json.dumps(sectores, ensure_ascii=False), encoding="utf-8")

    # Resumen
    print(f"\n✔ data/entrenamiento.csv: {len(filas)} puntos ({descartados} negativos descartados)")
    for (clase, fuente, evento), n in sorted(Counter((r["clase"], r["fuente"], r["evento"]) for r in filas).items()):
        print(f"   clase {clase} · {fuente:10} · {evento:10} {n}")
    print(f"✔ data/variables_sectores.csv: {len(medias['features'])} sectores")
    print(f"✔ población agregada a sectores.geojson: {sum(pob_por_id.values()):,} personas en total")


if __name__ == "__main__":
    main()

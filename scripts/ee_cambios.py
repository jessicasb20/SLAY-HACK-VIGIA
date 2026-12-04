"""Qué vio el satélite antes y después de las lluvias de 2017 y de marzo de 2023 (Sentinel-2).

Genera en data/cambios/ las imágenes para poner sobre el mapa y data/cambios.json con sus fechas,
esquinas y límites:

    s2_2017_antes.jpg, s2_2017_despues.jpg     imagen en color real (mediana sin nubes del periodo)
    s2_2023_antes.jpg, s2_2023_despues.jpg
    verdor_2017.png, verdor_2023.png           suelo que estaba pelado y reverdeció después de las lluvias

Por qué no hay una capa de "daños": probamos detectar de forma automática el lodo (Sentinel-2) y el
agua (radar Sentinel-1) con los criterios de scripts/ee_tabla_entrenamiento.py y no distinguen
nada. Este script repite esa medición cada vez que corre y la guarda en "mascaras_descartadas":
qué parte de lo detectado cae dentro de las zonas que el INGEMMET ya tenía mapeadas, comparada con
lo que saldría por azar. A 10 m por píxel el lodo de un huaico no se separa del suelo de alrededor;
lo que sí se ve es que los cerros reverdecen donde llovió.

Correr desde la raíz del repo (tarda varios minutos):
    uv run python scripts/ee_cambios.py
"""
import json
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import ee
import numpy as np
import shapely
from PIL import Image
from shapely.geometry import shape

from ee_tabla_entrenamiento import (DATA, ESCALA, EVENTOS, S1_MAX_ALTURA_CAUCE, S2_MAX_DIST_QUEBRADA,
                                    S2_MAX_PENDIENTE, cambios_sentinel2, inundacion_sentinel1, leer, s2_mediana,
                                    variables)

sys.stdout.reconfigure(encoding="utf-8")

# ----------------------------- parámetros ajustables -----------------------------
PIXEL_M = 10          # tamaño del píxel de las imágenes (el de Sentinel-2)
LADO_PEDAZO = 1024    # la imagen se pide a Earth Engine en pedazos de este tamaño
CALIDAD_JPG = 85
# "despues" son las semanas que siguen a cada evento. 2017: huaicos del 16 ene y del 15 al 17 mar (Niño
# Costero). 2023: del 12 al 18 mar (ciclón Yaku). "antes" son LAS MISMAS FECHAS DEL AÑO ANTERIOR: así el sol
# está a la misma altura en las dos imágenes y las sombras de los cerros no se confunden con un cambio
# (comparando con los meses previos, en 2017 las sombras salían como vegetación nueva).
# "vis" es el rango de reflectancia que va de negro a blanco.
PERIODOS = {
    "2017": {"coleccion": "COPERNICUS/S2_HARMONIZED",       # en Perú no hay nivel 2A antes de 2019
             "antes": ("2016-03-18", "2016-05-15"), "despues": ("2017-03-18", "2017-05-15"),
             "vis": {"min": 0.07, "max": 0.36, "gamma": 1.3}},
    "2023": {"coleccion": "COPERNICUS/S2_SR_HARMONIZED",
             "antes": ("2022-03-19", "2022-04-30"), "despues": ("2023-03-19", "2023-04-30"),
             "vis": {"min": 0.03, "max": 0.30, "gamma": 1.3}},
}
VERDOR_SUBE_NDVI = 0.10       # el índice de vegetación (NDVI) sube al menos esto...
VERDOR_MAX_NDVI_ANTES = 0.20  # ...en suelo que antes estaba casi pelado (deja fuera parques y cultivos permanentes)...
VERDOR_MIN_PENDIENTE = 10     # ...y en ladera (grados): en el valle plano, lo que "reverdece" son chacras recién sembradas
COLOR_VERDOR = "#16a34a"
# ----------------------------------------------------------------------------------

RADIO_TIERRA = 6378137.0  # el de la proyección del mapa web (EPSG:3857)
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def a_mercator(lon, lat):
    return RADIO_TIERRA * math.radians(lon), RADIO_TIERRA * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def bajar_bandas(img, oeste, sur, este, norte):
    """Baja una imagen de Earth Engine como matrices, en la proyección del mapa web y por pedazos.

    Devuelve las matrices por banda, la longitud de cada columna y la latitud de cada fila (centros)
    y las esquinas exactas de la imagen [oeste, sur, este, norte].
    """
    x0, y_sur = a_mercator(oeste, sur)
    x1, y0 = a_mercator(este, norte)
    ancho, alto = math.ceil((x1 - x0) / PIXEL_M), math.ceil((y0 - y_sur) / PIXEL_M)
    pedazos = [(c, f) for f in range(0, alto, LADO_PEDAZO) for c in range(0, ancho, LADO_PEDAZO)]

    def bajar(p):
        c, f = p
        w, h = min(LADO_PEDAZO, ancho - c), min(LADO_PEDAZO, alto - f)
        for intento in range(3):
            try:
                return c, f, ee.data.computePixels({
                    "expression": img, "fileFormat": "NUMPY_NDARRAY",
                    "grid": {"dimensions": {"width": w, "height": h}, "crsCode": "EPSG:3857",
                             "affineTransform": {"scaleX": PIXEL_M, "shearX": 0, "translateX": x0 + c * PIXEL_M,
                                                 "shearY": 0, "scaleY": -PIXEL_M, "translateY": y0 - f * PIXEL_M}}})
            except ee.EEException as err:
                print(f"   pedazo {c},{f} falló ({str(err)[:80]}); reintento {intento + 1}")
        raise SystemExit(f"No se pudo descargar el pedazo {c},{f}")

    bandas = None
    with ThreadPoolExecutor(max_workers=4) as hilos:
        for n, (c, f, datos) in enumerate(hilos.map(bajar, pedazos), 1):
            if bandas is None:
                bandas = {b: np.zeros((alto, ancho), dtype=datos.dtype[b]) for b in datos.dtype.names}
            for b in bandas:
                bandas[b][f:f + datos.shape[0], c:c + datos.shape[1]] = datos[b]
            print(f"   pedazo {n}/{len(pedazos)}", end="\r")
    lon = np.degrees((x0 + (np.arange(ancho) + 0.5) * PIXEL_M) / RADIO_TIERRA)
    lat = np.degrees(2 * np.arctan(np.exp((y0 - (np.arange(alto) + 0.5) * PIXEL_M) / RADIO_TIERRA)) - math.pi / 2)
    # Esquinas exactas de la imagen (un poco más grande que el distrito, por el redondeo a píxeles enteros)
    este_real = math.degrees((x0 + ancho * PIXEL_M) / RADIO_TIERRA)
    sur_real = math.degrees(2 * math.atan(math.exp((y0 - alto * PIXEL_M) / RADIO_TIERRA)) - math.pi / 2)
    return bandas, lon, lat, [round(v, 6) for v in (oeste, sur_real, este_real, norte)]


def dias_con_imagen(coleccion, inicio, fin, zona):
    """Cuántos días distintos tienen imagen en el periodo."""
    ms = ee.ImageCollection(coleccion).filterBounds(zona).filterDate(inicio, fin).aggregate_array("system:time_start")
    return len({datetime.fromtimestamp(m / 1000, tz=timezone.utc).date() for m in ms.getInfo()})


def periodo_en_texto(inicio, fin):
    """('2023-01-01', '2023-03-09') -> '1 ene - 9 mar 2023' (el fin no se incluye: se muestra el día anterior)"""
    a, b = datetime.fromisoformat(inicio), datetime.fromisoformat(fin)
    b = b.fromordinal(b.toordinal() - 1)
    anio_a = f" {a.year}" if a.year != b.year else ""
    return f"{a.day} {MESES[a.month - 1]}{anio_a} - {b.day} {MESES[b.month - 1]} {b.year}"


def ndvi(img):
    return img.normalizedDifference(["B8", "B4"])


def main():
    ee.Initialize(project=os.getenv("EE_PROJECT"))
    limite = shape(leer("limite")["features"][0]["geometry"])
    aoi = ee.Geometry(leer("limite")["features"][0]["geometry"])
    caja = ee.Geometry.Rectangle(list(limite.bounds), None, False)
    shapely.prepare(limite)

    # ---------- qué se pide a Earth Engine: una banda de 0 a 255 por cada cosa ----------
    bandas, capas = [], {}
    pendiente = ee.Terrain.slope(ee.Image("USGS/SRTMGL1_003"))  # grados, del modelo de elevación SRTM (30 m)
    for anio, p in PERIODOS.items():
        medianas = {m: s2_mediana(p["coleccion"], *p[m], caja) for m in ("antes", "despues")}
        for momento, img in medianas.items():
            nombre = f"s2_{anio}_{momento}"
            bandas.append(img.visualize(bands=["B4", "B3", "B2"], **p["vis"])
                          .rename([f"{nombre}_r", f"{nombre}_g", f"{nombre}_b"]))
            capas[nombre] = {
                "archivo": f"cambios/{nombre}.jpg", "tipo": "imagen", "evento": anio, "momento": momento,
                "titulo": f"{anio} · {'un año antes' if momento == 'antes' else 'después'} ({periodo_en_texto(*p[momento])})",
                "periodo": list(p[momento]), "dias_con_imagen": dias_con_imagen(p["coleccion"], *p[momento], caja),
                "producto": "Sentinel-2 nivel 1C (sin corrección atmosférica)" if "SR" not in p["coleccion"]
                            else "Sentinel-2 nivel 2A",
            }
        sube = ndvi(medianas["despues"]).subtract(ndvi(medianas["antes"]))
        bandas.append(sube.gte(VERDOR_SUBE_NDVI).And(ndvi(medianas["antes"]).lt(VERDOR_MAX_NDVI_ANTES))
                      .And(pendiente.gte(VERDOR_MIN_PENDIENTE)).rename(f"verdor_{anio}"))
        capas[f"verdor_{anio}"] = {
            "archivo": f"cambios/verdor_{anio}.png", "tipo": "verdor", "evento": anio, "color": COLOR_VERDOR,
            "titulo": f"Cerros que reverdecieron ({anio})",
            "periodo_antes": list(p["antes"]), "periodo_despues": list(p["despues"]),
        }

    # Las máscaras automáticas que se descartaron: se vuelven a medir para dejar constancia
    # (el terreno se calcula a 30 m, como en la tabla de entrenamiento)
    var = variables(aoi).reproject(crs="EPSG:4326", scale=ESCALA)
    descartadas = []
    for anio, ev in EVENTOS.items():
        descartadas.append(cambios_sentinel2(ev, aoi, var).rename(f"lodo_{anio}"))
        agua = inundacion_sentinel1(ev, aoi, var)
        if agua is not None:
            descartadas.append(agua.rename(f"agua_{anio}"))
    descartadas.append(var.select("dist_quebrada").lte(S2_MAX_DIST_QUEBRADA)
                       .And(var.select("pendiente").lte(S2_MAX_PENDIENTE))
                       .And(var.select("agua_historica").lt(10)).rename("terreno_lodo"))
    descartadas.append(var.select("altura_sobre_cauce").lte(S1_MAX_ALTURA_CAUCE)
                       .And(var.select("pendiente").lt(5))
                       .And(var.select("agua_historica").lt(50)).rename("terreno_agua"))
    img = ee.Image.cat(bandas + [ee.Image.cat(descartadas).unmask(0).clip(aoi)]).unmask(0).toByte()

    print("Bajando las imágenes de Earth Engine (píxeles de 10 m)...")
    datos, lon, lat, limites = bajar_bandas(img, *limite.bounds)
    alto, ancho = datos["terreno_lodo"].shape
    ha_fila = (PIXEL_M * np.cos(np.radians(lat))) ** 2 / 10_000  # hectáreas reales de un píxel de cada fila
    print(f"   imagen de {ancho} × {alto} px")
    (DATA / "cambios").mkdir(exist_ok=True)

    # ---------- imágenes en color real ----------
    for nombre, capa in capas.items():
        if capa["tipo"] != "imagen":
            continue
        rgb = np.dstack([datos[f"{nombre}_{c}"] for c in "rgb"])
        Image.fromarray(rgb, "RGB").save(DATA / capa["archivo"], quality=CALIDAD_JPG, optimize=True)
        capa["pct_sin_dato"] = round(100 * float((rgb.max(axis=2) == 0).mean()), 1)  # nubes en todas las fechas
        print(f"✔ {capa['archivo']}: {capa['dias_con_imagen']} días con imagen, {capa['pct_sin_dato']} % sin dato")

    # ---------- cerros que reverdecieron ----------
    r, g, b = (int(COLOR_VERDOR[i:i + 2], 16) for i in (1, 3, 5))
    for anio in PERIODOS:
        capa, mascara = capas[f"verdor_{anio}"], datos[f"verdor_{anio}"] == 1
        rgba = np.zeros(mascara.shape + (4,), dtype=np.uint8)
        rgba[mascara] = (r, g, b, 255)
        Image.fromarray(rgba, "RGBA").save(DATA / capa["archivo"], optimize=True)
        f, c = np.nonzero(mascara)
        dentro = shapely.contains_xy(limite, lon[c], lat[f])
        capa["hectareas_en_la_imagen"] = round(float(ha_fila[f].sum()))
        capa["hectareas_en_el_distrito"] = round(float(ha_fila[f][dentro].sum()))
        print(f"✔ {capa['archivo']}: {capa['hectareas_en_el_distrito']} ha dentro del distrito "
              f"({capa['hectareas_en_la_imagen']} ha en toda la imagen)")

    # ---------- las máscaras descartadas, medidas contra las zonas del INGEMMET ----------
    procesos = leer("ingemmet/procesos")["features"]
    zonas = {"lodo": shapely.union_all([shape(f["geometry"]).buffer(0) for f in procesos
                                        if f["properties"].get("tipo") == "Flujo de detritos"]),
             "agua": shapely.union_all([shape(f["geometry"]).buffer(0) for f in procesos
                                        if f["properties"].get("tipo") in ("Inundación fluvial", "Erosión fluvial")])}
    for z in zonas.values():
        shapely.prepare(z)

    def en_zona(mascara, zona):
        """Hectáreas de la máscara y qué parte (%) cae dentro de la zona."""
        f, c = np.nonzero(mascara)
        if not len(f):
            return 0.0, None
        dentro = shapely.contains_xy(zona, lon[c], lat[f])
        return float(ha_fila[f].sum()), round(100 * float(ha_fila[f][dentro].sum() / ha_fila[f].sum()))

    medidas = {}
    for nombre in sorted(k for k in datos if k.startswith(("lodo_", "agua_"))):
        tipo = nombre.split("_")[0]
        ha, pct = en_zona(datos[nombre] == 1, zonas[tipo])
        _, pct_azar = en_zona(datos[f"terreno_{tipo}"] == 1, zonas[tipo])
        medidas[nombre] = {"hectareas": round(ha, 1), "pct_en_zonas_ingemmet": pct, "pct_esperado_por_azar": pct_azar}
        print(f"   descartada {nombre}: {ha:.1f} ha; en zonas del INGEMMET {pct} % (por azar se esperaría {pct_azar} %)")

    salida = {
        "generado": datetime.now().astimezone().isoformat(timespec="minutes"),
        "fuente": "Copernicus Sentinel-2 (ESA), procesado en Google Earth Engine",
        "atribucion": "Contiene datos modificados de Copernicus Sentinel (2016-2023)",
        "limites_imagen": limites, "crs": "EPSG:3857", "pixel_m": PIXEL_M,
        "que_muestra": {
            "imagen": "Color real. Cada píxel es la mediana de las imágenes sin nubes del periodo: no es una foto de un "
                      "día, y lo que duró pocos días (agua, lodo fresco) no aparece. 'Antes' son las mismas fechas del año "
                      "anterior, para que las sombras de los cerros sean iguales en las dos imágenes.",
            "verdor": f"Laderas (pendiente de {VERDOR_MIN_PENDIENTE}° o más) casi sin vegetación antes "
                      f"(NDVI menor que {str(VERDOR_MAX_NDVI_ANTES).replace('.', ',')}) "
                      f"cuyo NDVI subió {str(VERDOR_SUBE_NDVI).replace('.', ',')} o más frente a las mismas fechas del año anterior. Señala dónde llovió lo "
                      f"suficiente para que brotara vegetación. No señala huaicos ni daños.",
        },
        "limites": [
            "A 10 m por píxel el lodo de un huaico no se distingue del suelo de alrededor: estas capas no muestran daños.",
            "El reverdecimiento solo se marca en laderas: en el valle plano lo que cambia de un año a otro son las chacras.",
            "El reverdecimiento depende también del tipo de suelo y de la orientación del cerro: que una ladera no "
            "reverdezca no quiere decir que ahí no llovió.",
            "La imagen de 2017 no tiene corrección atmosférica (no existe para esa fecha en Perú): los colores no son "
            "comparables con los de 2023.",
        ],
        "mascaras_descartadas": {
            "que_son": "Detección automática de lodo (Sentinel-2) y de agua (radar Sentinel-1) con los criterios de "
                       "scripts/ee_tabla_entrenamiento.py. No se muestran en el mapa.",
            "como_se_midio": "pct_en_zonas_ingemmet = parte de lo detectado que cae dentro de las zonas que el INGEMMET "
                             "mapeó en 2022 (flujo de detritos para el lodo; inundación y erosión fluvial para el agua). "
                             "pct_esperado_por_azar = la misma parte para todo el terreno donde el criterio puede marcar "
                             "algo. Si lo detectado no supera al azar, la capa no distingue nada.",
            "resultado": "El lodo detectado cae en zonas de huaico mucho menos que el azar (marca sobre todo chacras de "
                         "Carapongo y Huachipa) y el agua, igual que el azar.",
            "medidas": medidas,
        },
        "capas": capas,
    }
    (DATA / "cambios.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    print("✔ data/cambios.json")


if __name__ == "__main__":
    main()

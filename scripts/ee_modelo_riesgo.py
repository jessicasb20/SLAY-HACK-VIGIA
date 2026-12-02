"""Día 3: entrena en Earth Engine el modelo de riesgo (Random Forest) y pinta los sectores.

Qué hace:
  1. Lee data/entrenamiento.csv y quita los puntos repetidos (mismo píxel de 30 m).
  2. Validación cruzada ESPACIAL: bloques de ~2 km repartidos en 5 grupos. Se entrena con
     4 grupos y se prueba con el otro. Solo se mide con positivos del INGEMMET y negativos
     (los puntos de Sentinel no se usan para medir, para no evaluarse a sí mismo).
  3. Compara 4 versiones (a: todo; b: sin Sentinel; c: sin frac_construida; d: sin ambos)
     y elige la más sencilla cuyo AUC baje menos de 0,03 frente a la versión a.
  4. Entrena el modelo final con todos los puntos de esa versión.
  5. Clasifica el distrito (probabilidad por píxel de 30 m) y calcula el riesgo de cada
     sector solo donde vive gente (frac_construida > 0,05), con sus 3 factores principales.
  6. Guarda data/riesgo.png, data/modelo_metricas.json y el riesgo en data/sectores.geojson.

El "riesgo" es un índice RELATIVO de susceptibilidad del terreno, no la probabilidad de
que ocurra un huaico (en los ejemplos casi la mitad son positivos, mucho más que en la realidad).

Correr desde la raíz del repo (tarda unos minutos):
    uv run python scripts/ee_modelo_riesgo.py
Para cambiar solo los cortes de bajo/medio/alto sin volver a usar Earth Engine:
    uv run python scripts/ee_modelo_riesgo.py --solo-niveles
"""
import csv
import json
import math
import os
import sys
import urllib.request
from collections import Counter
from datetime import datetime

import random
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import ee
import numpy as np
from PIL import Image
from shapely.geometry import Point, shape
from shapely.ops import unary_union
from shapely.prepared import prep
from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold

# Reutiliza la imagen de variables del día 2 (importar no vuelve a correr ese script)
from ee_tabla_entrenamiento import (BANDAS, DATA, ESCALA, RADIO_EXCLUSION_M, TIPOS_INGEMMET,
                                    leer, variables)

sys.stdout.reconfigure(encoding="utf-8")

# ----------------------------- parámetros ajustables -----------------------------
ARBOLES = 200
MIN_HOJA = 3
SEMILLA = 42
BLOQUE_KM = 2               # tamaño de los bloques de la validación espacial
GRUPOS = 5
MAX_CAIDA_AUC = 0.03        # se acepta quitar variables/puntos si el AUC baja menos que esto
UMBRAL_CONSTRUIDA = 0.05    # fracción construida mínima para decir "aquí vive gente"
N_DIFICILES = 300           # negativos difíciles: donde vive gente y fuera de zonas INGEMMET
CORTES = (0.3, 0.6)         # bajo < 0,3 ≤ medio < 0,6 ≤ alto
UMBRAL_PNG = CORTES[0]      # en el PNG, transparente por debajo del corte de "bajo": solo se ve medio y alto
ANCHO_PNG = 1600
PARTES_PNG = 4              # el PNG se pide en 4 × 4 pedazos (uno solo de 1600 px tarda demasiado)
PALETA = ["22c55e", "f59e0b", "dc2626"]  # verde, ámbar, rojo (igual que el mapa)
# ----------------------------------------------------------------------------------

RIESGO_EXPLICACION = ("índice relativo de susceptibilidad del terreno (0-100), "
                      "no es la probabilidad de que ocurra un huaico")

SIN_FRAC = [b for b in BANDAS if b != "frac_construida"]
VERSIONES = {  # clave: (nombre, variables, ¿entrena con puntos de Sentinel?)
    "a": ("Todas las variables y todos los puntos", BANDAS, True),
    "b": ("Sin los puntos de Sentinel-1 y Sentinel-2", BANDAS, False),
    "c": ("Sin la variable frac_construida", SIN_FRAC, True),
    "d": ("Sin Sentinel y sin frac_construida", SIN_FRAC, False),
}
ORDEN_PREFERENCIA = ["d", "c", "b"]  # la primera que cumpla la regla; si ninguna, "a"

# Si dos puntos caen en el mismo píxel, se queda el de la fuente más confiable
PRIORIDAD_FUENTE = {"INGEMMET inventario": 0, "INGEMMET zonas": 1, "Sentinel-2": 2,
                    "Sentinel-1": 3, "aleatorio": 4}

LIMITACIONES = [
    "El modelo mide qué tan propenso es el terreno a huaicos e inundaciones (susceptibilidad). "
    "No predice cuándo ocurrirá uno: eso depende de la lluvia de cada día y de los avisos del SENAMHI.",
    "El índice de riesgo es relativo: compara zonas del distrito entre sí. No es la probabilidad de que "
    "ocurra un huaico, porque en los ejemplos de entrenamiento casi la mitad son positivos, mucho más que en la realidad.",
    "El radar (Sentinel-1) ve mal el agua en quebradas angostas y laderas empinadas; por eso sus ejemplos "
    "se limitaron a zonas planas junto al río.",
    "Los ejemplos detectados por satélite (Sentinel-1 y Sentinel-2) son automáticos y pueden tener errores; "
    "los del INGEMMET (mapas de geólogos) son más confiables.",
    "Los ejemplos negativos se eligieron a más de 300 m de cualquier positivo, así que el modelo no vio casos "
    "difíciles en el borde de las zonas de peligro: sus métricas son algo optimistas, incluso con validación espacial.",
    "Los mapas del INGEMMET (2022) muestran dónde ya se estudió el peligro; una zona poco estudiada puede salir "
    "con riesgo bajo aunque no lo tenga.",
    "Los datos tienen píxeles de 30 m o más: el modelo no ve muros, canales ni defensas ribereñas recientes.",
    "La población (GHSL 2020) y la zona construida son estimaciones por satélite, no un censo.",
    "VIGÍA no reemplaza las alertas oficiales del SENAMHI, INDECI ni de la municipalidad.",
]


# --------------------------------- utilidades ---------------------------------

def leer_puntos():
    """Lee la tabla del día 2 y deja un solo punto por píxel."""
    with open(DATA / "entrenamiento.csv", encoding="utf-8") as fh:
        filas = list(csv.DictReader(fh))
    filas.sort(key=lambda f: PRIORIDAD_FUENTE.get(f["fuente"], 9))
    vistos, puntos = set(), []
    for f in filas:
        clave = (f["lon"], f["lat"])
        if clave in vistos:
            continue
        vistos.add(clave)
        p = {"lon": float(f["lon"]), "lat": float(f["lat"]), "clase": int(f["clase"]),
             "tipo": f["tipo"], "fuente": f["fuente"], "evento": f["evento"]}
        p.update({b: float(f[b]) for b in BANDAS})
        puntos.append(p)
    print(f"Puntos: {len(filas)} en la tabla, {len(filas) - len(puntos)} repetidos quitados -> {len(puntos)}")
    for i, p in enumerate(puntos):
        p["i"] = i
        p["es_sentinel"] = int(p["fuente"].startswith("Sentinel"))
        p["evalua"] = int(p["fuente"].startswith("INGEMMET") or p["fuente"] == "aleatorio")
    return puntos


def asignar_grupos(puntos):
    """Grupo espacial (bloques de ~2 km) y grupo al azar para cada punto."""
    lat0 = float(np.mean([p["lat"] for p in puntos]))
    paso_lat = BLOQUE_KM / 110.574
    paso_lon = BLOQUE_KM / (111.320 * math.cos(math.radians(lat0)))
    bloques = [f'{math.floor(p["lon"] / paso_lon)}_{math.floor(p["lat"] / paso_lat)}' for p in puntos]
    y = [p["clase"] for p in puntos]
    sgkf = StratifiedGroupKFold(n_splits=GRUPOS, shuffle=True, random_state=SEMILLA)
    for k, (_, prueba) in enumerate(sgkf.split(puntos, y, groups=bloques)):
        for j in prueba:
            puntos[j]["grupo_esp"] = k
    skf = StratifiedKFold(n_splits=GRUPOS, shuffle=True, random_state=SEMILLA)
    for k, (_, prueba) in enumerate(skf.split(puntos, y)):
        for j in prueba:
            puntos[j]["grupo_azar"] = k
    print(f"Validación espacial: {len(set(bloques))} bloques de {BLOQUE_KM} km en {GRUPOS} grupos")


def a_earth_engine(puntos):
    """Sube los puntos como tabla (sin geometría: el modelo solo usa las variables)."""
    campos = ["i", "clase", "es_sentinel", "evalua", "grupo_esp", "grupo_azar"] + BANDAS
    return ee.FeatureCollection([ee.Feature(None, {c: p[c] for c in campos}) for p in puntos])


def bosque():
    return (ee.Classifier.smileRandomForest(numberOfTrees=ARBOLES, minLeafPopulation=MIN_HOJA, seed=SEMILLA)
            .setOutputMode("PROBABILITY"))


def probabilidades_cv(fc, bandas, con_sentinel, campo_grupo, extra=None):
    """Entrena con 4 grupos y prueba con el otro, los 5 en una sola consulta a Earth Engine.

    Devuelve {i: probabilidad} de cada punto evaluable, predicho por el modelo que NO lo vio.
    'extra' son puntos adicionales solo para probar (nunca para entrenar), con su grupo asignado.
    """
    resultados = []
    for k in range(GRUPOS):
        entrena = fc.filter(ee.Filter.neq(campo_grupo, k))
        if not con_sentinel:
            entrena = entrena.filter(ee.Filter.eq("es_sentinel", 0))
        prueba = fc.filter(ee.Filter.And(ee.Filter.eq(campo_grupo, k), ee.Filter.eq("evalua", 1)))
        if extra is not None:
            prueba = prueba.merge(extra.filter(ee.Filter.eq(campo_grupo, k)))
        modelo = bosque().train(features=entrena, classProperty="clase", inputProperties=bandas)
        resultados.append(prueba.classify(modelo, "prob"))
    filas = (ee.FeatureCollection(resultados).flatten()
             .reduceColumns(ee.Reducer.toList(2), ["i", "prob"]).get("list").getInfo())
    return {int(i): pr for i, pr in filas}


def validar(fc, puntos, bandas, con_sentinel, campo_grupo):
    prob = probabilidades_cv(fc, bandas, con_sentinel, campo_grupo)
    por_grupo = []
    for k in range(GRUPOS):
        ids = [p["i"] for p in puntos if p[campo_grupo] == k and p["evalua"]]
        y = np.array([puntos[i]["clase"] for i in ids])
        pr = np.array([prob[i] for i in ids])
        por_grupo.append(metricas(y, pr) | {"grupo": k})
    return resumir(por_grupo)


def metricas(y, pr):
    pred = (pr >= 0.5).astype(int)
    return {
        "auc": float(roc_auc_score(y, pr)) if len(set(y)) > 1 else None,
        "exactitud": float(accuracy_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "exhaustividad": float(recall_score(y, pred, zero_division=0)),
        "n": int(len(y)), "n_positivos": int(y.sum()),
    }


def resumir(por_grupo):
    claves = ["auc", "exactitud", "precision", "exhaustividad"]
    media, desv = {}, {}
    for c in claves:
        v = np.array([g[c] for g in por_grupo if g[c] is not None])
        media[c], desv[c] = round(float(v.mean()), 4), round(float(v.std()), 4)
    return {"por_grupo": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in g.items()}
                          for g in por_grupo], "promedio": media, "desviacion": desv}


def negativos_dificiles(var, aoi, puntos):
    """Puntos al azar donde vive gente (frac_construida > 0,05), fuera de las zonas de huaico e
    inundación del INGEMMET y a más de 300 m de cualquier positivo. Son más difíciles que los
    negativos del entrenamiento, que muchas veces caen en cerros sin casas."""
    procesos = leer("ingemmet/procesos")
    zonas = [shape(f["geometry"]).buffer(0) for f in procesos["features"]
             if f["properties"].get("tipo") in TIPOS_INGEMMET]
    radio = RADIO_EXCLUSION_M / 111_000  # metros a grados, aprox.
    cerca = [Point(p["lon"], p["lat"]).buffer(radio) for p in puntos if p["clase"] == 1]
    prohibido = prep(unary_union(zonas + cerca))

    construida = var.select("frac_construida").gt(UMBRAL_CONSTRUIDA)
    muestra = (var.addBands(construida.toByte().rename("m")).updateMask(construida)
               .stratifiedSample(numPoints=N_DIFICILES * 10, classBand="m", region=aoi, scale=ESCALA,
                                 seed=SEMILLA, geometries=True, tileScale=4).getInfo())
    candidatos = []
    for f in muestra["features"]:
        lon, lat = f["geometry"]["coordinates"]
        if not prohibido.contains(Point(lon, lat)):
            candidatos.append({"lon": lon, "lat": lat, **{b: f["properties"][b] for b in BANDAS}})
    rng = random.Random(SEMILLA)
    duros = rng.sample(candidatos, min(N_DIFICILES, len(candidatos)))
    print(f"   {len(muestra['features'])} píxeles construidos al azar → {len(candidatos)} cumplen las "
          f"condiciones → se usan {len(duros)}")

    # Grupo espacial: el del punto de entrenamiento más cercano (así lo prueba el modelo que no vio esa zona)
    xy = np.array([[p["lon"], p["lat"]] for p in puntos])
    escala = np.array([math.cos(math.radians(xy[:, 1].mean())), 1.0])
    for j, d in enumerate(duros):
        cercano = int(np.argmin((((xy - [d["lon"], d["lat"]]) * escala) ** 2).sum(axis=1)))
        d["grupo_esp"] = puntos[cercano]["grupo_esp"]
        d["i"] = 100_000 + j
    return duros


def probar_dificiles(fc, puntos, bandas, con_sentinel, duros):
    """Positivos del INGEMMET (predichos en validación espacial) contra los negativos difíciles."""
    extra = ee.FeatureCollection([ee.Feature(None, {"i": d["i"], "grupo_esp": d["grupo_esp"],
                                                    **{b: d[b] for b in BANDAS}}) for d in duros])
    prob = probabilidades_cv(fc, bandas, con_sentinel, "grupo_esp", extra)
    pos = [prob[p["i"]] for p in puntos if p["clase"] == 1 and p["evalua"]]
    neg_normales = [prob[p["i"]] for p in puntos if p["clase"] == 0 and p["evalua"]]
    neg_duros = [prob[d["i"]] for d in duros]
    y = np.array([1] * len(pos) + [0] * len(neg_duros))
    pr = np.array(pos + neg_duros)
    pred = (pr >= 0.5).astype(int)
    r = {
        "auc": round(float(roc_auc_score(y, pr)), 4),
        "exactitud": round(float(accuracy_score(y, pred)), 4),
        "pct_dificiles_marcados_riesgo": round(100 * float(np.mean(np.array(neg_duros) >= 0.5)), 1),
        "pct_negativos_normales_marcados_riesgo": round(100 * float(np.mean(np.array(neg_normales) >= 0.5)), 1),
        "pct_positivos_marcados_riesgo": round(100 * float(np.mean(np.array(pos) >= 0.5)), 1),
        "n_positivos_ingemmet": len(pos), "n_negativos_dificiles": len(neg_duros),
    }
    r["que_significa"] = (
        f"Probamos el modelo en {len(neg_duros)} lugares donde vive gente y que el INGEMMET no marca como zona "
        f"de huaico o inundación. El modelo marcó como riesgo (≥ 0,5) el {r['pct_dificiles_marcados_riesgo']:.0f} % "
        f"de ellos (en los negativos del entrenamiento, el {r['pct_negativos_normales_marcados_riesgo']:.0f} %). "
        f"Al separarlos de los huaicos registrados del INGEMMET logra un AUC de {r['auc']:.2f} "
        "(1 = perfecto, 0,5 = al azar). Ojo: que el INGEMMET no haya mapeado un lugar no garantiza que sea seguro, "
        "así que algunos de estos 'negativos' podrían tener peligro real.")
    return r


def texto_metricas(r):
    m, d = r["promedio"], r["desviacion"]
    return (f"AUC {m['auc']:.3f} ± {d['auc']:.3f} · exactitud {m['exactitud']:.3f} ± {d['exactitud']:.3f} · "
            f"precisión {m['precision']:.3f} ± {d['precision']:.3f} · exhaustividad {m['exhaustividad']:.3f} ± {d['exhaustividad']:.3f}")


def elegir_version(comparacion):
    auc_a = comparacion["a"]["promedio"]["auc"]
    for clave in ORDEN_PREFERENCIA:
        auc = comparacion[clave]["promedio"]["auc"]
        caida = auc_a - auc
        if caida < MAX_CAIDA_AUC:
            cambio = (f"bajó solo {caida:.3f}" if caida > 0 else f"no bajó (cambió {-caida:+.3f})")
            por_que = (f"Se eligió la versión {clave} ({VERSIONES[clave][0].lower()}): frente a la versión a "
                       f"(AUC espacial {auc_a:.3f}), el AUC {cambio} y quedó en {auc:.3f}, dentro del máximo de "
                       f"{MAX_CAIDA_AUC} que aceptamos. Preferimos el modelo más sencillo y menos expuesto a atajos: "
                       "frac_construida puede enseñar al modelo dónde mapea el INGEMMET (donde vive gente) en vez de "
                       "dónde hay peligro, y los puntos de Sentinel son automáticos y menos confiables.")
            return clave, por_que
    return "a", (f"Se quedó la versión a (todo): quitar frac_construida o Sentinel bajaba el AUC espacial "
                 f"{MAX_CAIDA_AUC} o más frente a {auc_a:.3f}.")


# ------------------------------- PNG por pedazos -------------------------------

def _y_mercator(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def _lat_mercator(y):
    return math.degrees(2 * math.atan(math.exp(y)) - math.pi / 2)


def descargar_png(vis, oeste, sur, este, norte, ruta):
    """Descarga la imagen en PARTES_PNG × PARTES_PNG pedazos (EPSG:3857) y los une en un PNG.

    Los cortes se hacen en coordenadas Mercator para que los pedazos encajen exactos y el PNG
    se pueda poner sobre el mapa web solo con sus 4 esquinas.
    """
    ys, yn = _y_mercator(sur), _y_mercator(norte)
    alto_total = round(ANCHO_PNG * (yn - ys) / math.radians(este - oeste))
    w, h = ANCHO_PNG // PARTES_PNG, math.ceil(alto_total / PARTES_PNG)
    pedazos = []
    for fila in range(PARTES_PNG):          # fila 0 = norte
        for col in range(PARTES_PNG):
            o = oeste + (este - oeste) * col / PARTES_PNG
            e = oeste + (este - oeste) * (col + 1) / PARTES_PNG
            n = _lat_mercator(yn - (yn - ys) * fila / PARTES_PNG)
            s = _lat_mercator(yn - (yn - ys) * (fila + 1) / PARTES_PNG)
            pedazos.append((fila, col, [o, s, e, n]))

    def bajar(p):
        fila, col, rect = p
        url = vis.getThumbURL({"region": ee.Geometry.Rectangle(rect, None, False),
                               "dimensions": f"{w}x{h}", "format": "png", "crs": "EPSG:3857"})
        for intento in range(3):
            try:
                with urllib.request.urlopen(url, timeout=300) as r:
                    return fila, col, Image.open(BytesIO(r.read())).convert("RGBA")
            except OSError as err:  # incluye cortes de red y errores HTTP de Earth Engine
                print(f"   pedazo {fila},{col} falló ({err}); reintento {intento + 1}")
        raise SystemExit(f"No se pudo descargar el pedazo {fila},{col} del PNG")

    lienzo = Image.new("RGBA", (w * PARTES_PNG, h * PARTES_PNG))
    with ThreadPoolExecutor(max_workers=4) as hilos:
        for n, (fila, col, img) in enumerate(hilos.map(bajar, pedazos), 1):
            lienzo.paste(img.resize((w, h)), (col * w, fila * h))
            print(f"   pedazo {n}/{len(pedazos)}", end="\r")
    lienzo.save(ruta, optimize=True)
    print(f"   PNG de {lienzo.width} × {lienzo.height} px guardado")


# ------------------------------ factores por sector ------------------------------

def miles(v):
    return f"{v:,.0f}".replace(",", ".")


def a_10m(v):
    return int(round(v, -1))


def coma(v, decimales):
    """Número con coma decimal, como se escribe en Perú: 0,25."""
    return f"{v:.{decimales}f}".replace(".", ",")


def frase(var, v, alto):
    """Frase corta con el valor real del sector.

    Las palabras salen de valores fijos (p. ej. pendiente ≥ 15° = "ladera empinada"), no de la
    comparación con el distrito. 'alto' (mayor que el promedio de las zonas pobladas del distrito)
    solo se usa en las variables que no tienen un umbral natural (elevación, cuenca, lluvia...).
    """
    if var == "dist_quebrada":
        if v < 10:
            return "junto a una quebrada"
        return f"a {a_10m(v)} m de una quebrada" if v < 300 else f"lejos de quebradas ({a_10m(v)} m)"
    if var == "altura_sobre_cauce":
        if v < 2:
            return "terreno bajo, casi al nivel del cauce"
        return (f"terreno bajo, a {v:.0f} m sobre el cauce" if v < 15
                else f"terreno elevado, a {v:.0f} m sobre el cauce más cercano")
    if var == "pendiente":
        return (f"terreno plano ({v:.0f}°)" if v < 5 else f"pendiente moderada ({v:.0f}°)" if v < 15
                else f"ladera empinada ({v:.0f}°)")
    if var == "log_area_drenaje":
        km2 = 10 ** v
        valor = coma(km2, 2 if km2 < 1 else 1)
        return (f"recibe más agua de las laderas que la mayoría de zonas pobladas (cuenca media de {valor} km²)"
                if alto else f"le llega poca agua desde arriba (cuenca media de {valor} km²)")
    if var == "dist_rio":
        return f"a {a_10m(v)} m del río" if v < 1000 else f"lejos del río ({coma(v / 1000, 1)} km)"
    if var == "elevacion":
        return (f"más arriba que la mayoría de zonas pobladas del distrito ({miles(v)} m s. n. m.)" if alto
                else f"más abajo que la mayoría de zonas pobladas del distrito ({miles(v)} m s. n. m.)")
    if var == "frac_construida":
        return f"zona muy construida ({v * 100:.0f} % del suelo)" if alto else f"poca zona construida ({v * 100:.0f} % del suelo)"
    if var == "agua_historica":
        return (f"zona que el agua ha cubierto antes ({v:.0f} % del tiempo)" if v >= 1
                else "el agua casi nunca ha cubierto esta zona")
    if var == "lluvia_ene_mar":
        return (f"más lluvia de verano que el promedio del distrito ({v:.0f} mm de enero a marzo)" if alto
                else f"menos lluvia de verano que el promedio del distrito ({v:.0f} mm de enero a marzo)")
    return var


def factores(valores, prob_sector, base):
    """Hasta 3 variables que más explican el riesgo del sector frente al resto del distrito.

    Para cada variable que usa el modelo (con importancia > 0):
    puntaje = importancia × (sector − distrito) / desviación del distrito × dirección del riesgo.
    La dirección sale de los ejemplos: +1 si los positivos tienen valores más altos, −1 si más bajos.
    Si el sector está por encima del riesgo promedio de las zonas pobladas, se muestran las que lo
    suben; si está por debajo, las que lo bajan. No se rellena con factores de la otra dirección.
    """
    distrito, importancia, signo = base["distrito"], base["importancia"], base["signo"]
    puntajes = []
    for b in base["bandas"]:
        v, media, desv = valores.get(b), distrito[f"{b}_mean"], distrito[f"{b}_stdDev"]
        if v is None or not desv or not importancia.get(b):
            continue
        puntajes.append((importancia[b] * (v - media) / desv * signo[b], b, v, v > media))
    sube = prob_sector >= distrito["prob_mean"]
    elegidos = sorted([p for p in puntajes if (p[0] > 0) == sube], key=lambda p: -abs(p[0]))[:3]
    if not elegidos and puntajes:  # caso raro: ninguna en la dirección esperada
        elegidos = sorted(puntajes, key=lambda p: -abs(p[0]))[:1]
    return [frase(b, v, alto) for _, b, v, alto in elegidos]


def armar_factores(sectores, base):
    """Escribe los factores de cada sector a partir de los valores guardados (sin Earth Engine)."""
    for f in sectores["features"]:
        p = f["properties"]
        valores = base["valores_sector"].get(p["id"], {})
        p["factores"] = [] if p.get("riesgo") is None else factores(valores, p["riesgo"], base)


# ------------------------------------ niveles ------------------------------------

def nivel(r, cortes=CORTES):
    if r is None:
        return None
    return "bajo" if r < cortes[0] else "medio" if r < cortes[1] else "alto"


def distribucion(riesgos, cortes=CORTES):
    r = np.array([x for x in riesgos if x is not None])
    q = np.percentile(r, [0, 25, 50, 75, 100])
    t = np.quantile(r, [1 / 3, 2 / 3])
    cuenta = Counter(nivel(x, cortes) for x in r)
    cuenta_t = Counter(nivel(x, tuple(t)) for x in r)
    return {
        "sectores": int(len(r)),
        "minimo": round(float(q[0]), 3), "cuartil_1": round(float(q[1]), 3), "mediana": round(float(q[2]), 3),
        "cuartil_3": round(float(q[3]), 3), "maximo": round(float(q[4]), 3),
        "cortes": list(cortes),
        "por_nivel": {n: cuenta.get(n, 0) for n in ["bajo", "medio", "alto"]},
        "cortes_terciles": [round(float(x), 3) for x in t],
        "por_nivel_terciles": {n: cuenta_t.get(n, 0) for n in ["bajo", "medio", "alto"]},
    }


def imprimir_distribucion(d):
    print(f"\nDistribución del riesgo en {d['sectores']} sectores:")
    print(f"   mínimo {d['minimo']:.3f} · Q1 {d['cuartil_1']:.3f} · mediana {d['mediana']:.3f} · "
          f"Q3 {d['cuartil_3']:.3f} · máximo {d['maximo']:.3f}")
    print(f"   cortes {d['cortes'][0]} / {d['cortes'][1]}: {d['por_nivel']}")
    print(f"   (por terciles serían {d['cortes_terciles'][0]} / {d['cortes_terciles'][1]}: {d['por_nivel_terciles']})")


def guardar_niveles(sectores, metricas_json):
    for f in sectores["features"]:
        f["properties"]["nivel"] = nivel(f["properties"].get("riesgo"))
    d = distribucion([f["properties"].get("riesgo") for f in sectores["features"]])
    metricas_json["niveles"] = d
    (DATA / "sectores.geojson").write_text(json.dumps(sectores, ensure_ascii=False), encoding="utf-8")
    (DATA / "modelo_metricas.json").write_text(json.dumps(metricas_json, ensure_ascii=False, indent=2),
                                               encoding="utf-8")
    imprimir_distribucion(d)


def solo_niveles():
    """Vuelve a calcular niveles y factores con lo guardado, sin usar Earth Engine."""
    sectores, ruta = leer("sectores"), DATA / "modelo_metricas.json"
    if not ruta.exists():
        raise SystemExit("Primero corre el script completo (falta data/modelo_metricas.json).")
    metricas_json = json.loads(ruta.read_text(encoding="utf-8"))
    if "factores_base" in metricas_json:
        armar_factores(sectores, metricas_json["factores_base"])
    guardar_niveles(sectores, metricas_json)
    print("✔ niveles y factores actualizados en data/sectores.geojson y data/modelo_metricas.json")


# ------------------------------------- main -------------------------------------

def main():
    ee.Initialize(project=os.getenv("EE_PROJECT"))
    puntos = leer_puntos()
    asignar_grupos(puntos)
    fc = a_earth_engine(puntos)

    # 2-3) Comparar versiones con validación espacial
    comparacion = {}
    for clave, (nombre, bandas, con_sentinel) in VERSIONES.items():
        print(f"\nVersión {clave}: {nombre} (validación espacial)...")
        comparacion[clave] = validar(fc, puntos, bandas, con_sentinel, "grupo_esp")
        print(f"   {texto_metricas(comparacion[clave])}")
    elegida, por_que = elegir_version(comparacion)
    nombre, bandas, con_sentinel = VERSIONES[elegida]
    print(f"\n→ {por_que}")

    print(f"\nValidación al azar de la versión {elegida} (solo para comparar)...")
    azar = validar(fc, puntos, bandas, con_sentinel, "grupo_azar")
    print(f"   {texto_metricas(azar)}")

    # 4) Modelo final con todos los puntos de la versión elegida
    entrena = fc if con_sentinel else fc.filter(ee.Filter.eq("es_sentinel", 0))
    modelo = bosque().train(features=entrena, classProperty="clase", inputProperties=bandas)
    bruta = modelo.explain().getInfo()["importance"]
    total = sum(bruta.values())
    importancia = {b: round(100 * v / total, 1) for b, v in sorted(bruta.items(), key=lambda x: -x[1])}
    print("\nImportancia de las variables (%):")
    for b, v in importancia.items():
        print(f"   {b:20} {v:5.1f}")

    # Dirección del riesgo de cada variable: ¿los positivos tienen valores más altos o más bajos?
    usados = [p for p in puntos if con_sentinel or not p["es_sentinel"]]
    signo = {b: (1 if np.mean([p[b] for p in usados if p["clase"] == 1])
                 >= np.mean([p[b] for p in usados if p["clase"] == 0]) else -1) for b in BANDAS}

    limite = leer("limite")
    aoi = ee.Geometry(limite["features"][0]["geometry"])
    var = variables(aoi)

    # Prueba extra: ¿distingue bien también donde vive gente? (sin reentrenar con estos puntos)
    print(f"\nPrueba con negativos difíciles (versión {elegida})...")
    duros = negativos_dificiles(var, aoi, puntos)
    dificiles = probar_dificiles(fc, puntos, bandas, con_sentinel, duros)
    print(f"   AUC {dificiles['auc']:.3f} · exactitud {dificiles['exactitud']:.3f} · "
          f"negativos difíciles con riesgo ≥ 0,5: {dificiles['pct_dificiles_marcados_riesgo']:.1f} % "
          f"(negativos normales: {dificiles['pct_negativos_normales_marcados_riesgo']:.1f} %, "
          f"positivos INGEMMET: {dificiles['pct_positivos_marcados_riesgo']:.1f} %)")

    # Límites que dependen de los datos de esta corrida
    distintos_lluvia = len({round(p["lluvia_ene_mar"], 3) for p in puntos})
    limitaciones = LIMITACIONES + [
        f"La lluvia (CHIRPS) pesa {importancia.get('lluvia_ene_mar', 0):.0f} % en el modelo, pero viene en cuadros "
        f"de unos 5 km y solo tiene {distintos_lluvia} valores distintos en el distrito: más que lluvia, puede estar "
        "marcando la ubicación (qué parte del distrito es).",
        f"La variable agua_historica (agua vista por satélite desde 1984) no aporta: pesa "
        f"{importancia.get('agua_historica', 0):.0f} % porque casi no varía en los lugares de ejemplo.",
    ]

    # 5) Probabilidad por píxel y riesgo por sector
    prob = var.select(bandas).classify(modelo).rename("prob")
    construida = var.select("frac_construida").gt(UMBRAL_CONSTRUIDA)
    img = prob.addBands(var.select(BANDAS))

    print("\nCalculando el riesgo por sector...")
    distrito = img.updateMask(construida).reduceRegion(
        reducer=ee.Reducer.mean().combine(ee.Reducer.stdDev(), sharedInputs=True),
        geometry=aoi, scale=ESCALA, maxPixels=1e9, tileScale=4).getInfo()
    sectores = leer("sectores")
    fc_sect = ee.FeatureCollection([ee.Feature(ee.Geometry(f["geometry"]), {"id": f["properties"]["id"]})
                                    for f in sectores["features"]])
    en_construida = img.updateMask(construida).reduceRegions(
        collection=fc_sect, reducer=ee.Reducer.mean(), scale=ESCALA, tileScale=4).getInfo()
    en_todo = img.reduceRegions(collection=fc_sect, reducer=ee.Reducer.mean(), scale=ESCALA, tileScale=4).getInfo()
    valores_c = {f["properties"]["id"]: f["properties"] for f in en_construida["features"]}
    valores_t = {f["properties"]["id"]: f["properties"] for f in en_todo["features"]}
    valores_sector = {}
    for f in sectores["features"]:
        p = f["properties"]
        valores = valores_c.get(p["id"], {})
        p["riesgo_sin_zona_construida"] = valores.get("prob") is None
        if p["riesgo_sin_zona_construida"]:
            valores = valores_t.get(p["id"], {})
        r = valores.get("prob")
        p["riesgo"] = None if r is None else round(r, 3)
        valores_sector[p["id"]] = {b: valores.get(b) for b in ["prob"] + BANDAS}
    # Lo necesario para rehacer los factores sin Earth Engine (--solo-niveles)
    factores_base = {"bandas": bandas, "importancia": importancia, "signo": signo,
                     "distrito": distrito, "valores_sector": valores_sector}
    armar_factores(sectores, factores_base)

    # Mapa de probabilidad en PNG (EPSG:3857, el mismo sistema del mapa web)
    print("Descargando el mapa de probabilidad (PNG)...")
    oeste, sur, este, norte = shape(limite["features"][0]["geometry"]).bounds
    vis = prob.updateMask(prob.gte(UMBRAL_PNG)).clip(aoi).visualize(min=0, max=1, palette=PALETA)
    descargar_png(vis, oeste, sur, este, norte, DATA / "riesgo.png")
    png_limites = [round(x, 6) for x in (oeste, sur, este, norte)]

    # 6) Métricas para la página "Cómo funciona la IA"
    metricas_json = {
        "fecha": datetime.now().isoformat(timespec="minutes"),
        "modelo": {"algoritmo": "Random Forest (ee.Classifier.smileRandomForest en Google Earth Engine)",
                   "arboles": ARBOLES, "min_puntos_por_hoja": MIN_HOJA, "semilla": SEMILLA,
                   "pixel_m": ESCALA, "salida": "probabilidad de la clase 1 (fracción de árboles que votan 'huaico/inundación')"},
        "version_elegida": {"clave": elegida, "nombre": nombre, "variables": bandas,
                            "entrena_con_sentinel": con_sentinel, "por_que": por_que},
        "validacion_espacial": {"bloque_km": BLOQUE_KM, "grupos": GRUPOS,
                                "se_mide_con": "positivos del INGEMMET y negativos al azar (no puntos de Sentinel)",
                                **comparacion[elegida]},
        "validacion_al_azar": {"nota": "Puntos repartidos al azar: puntos vecinos quedan en entrenamiento y prueba, "
                                       "por eso sale más alta. Solo sirve para mostrar la diferencia.", **azar},
        "comparacion_versiones": {c: {"nombre": VERSIONES[c][0], "variables": VERSIONES[c][1],
                                      "entrena_con_sentinel": VERSIONES[c][2], **comparacion[c]}
                                  for c in VERSIONES},
        "prueba_negativos_dificiles": dificiles,
        "importancia_variables": importancia,
        "puntos": {
            "total": len(puntos),
            "por_clase": {str(k): v for k, v in sorted(Counter(p["clase"] for p in puntos).items())},
            "por_fuente": dict(Counter(p["fuente"] for p in puntos)),
            "usados_en_modelo_final": len(usados),
        },
        "riesgo_sector": {"como": f"promedio de la probabilidad en los píxeles con más de "
                                  f"{UMBRAL_CONSTRUIDA * 100:.0f} % de zona construida (donde vive gente); "
                                  "si el sector no tiene, promedio de todo el sector",
                          "riesgo_explicacion": RIESGO_EXPLICACION,
                          "promedio_distrito_zona_construida": round(distrito["prob_mean"], 3)},
        "png": {"archivo": "riesgo.png", "limites": png_limites, "crs": "EPSG:3857",
                "transparente_bajo": UMBRAL_PNG},
        "limites": limitaciones,
        "factores_base": factores_base,
    }
    guardar_niveles(sectores, metricas_json)  # también escribe sectores.geojson y modelo_metricas.json

    print("\nLos 5 sectores con más riesgo:")
    top = sorted([f["properties"] for f in sectores["features"] if f["properties"]["riesgo"] is not None],
                 key=lambda p: -p["riesgo"])[:5]
    for p in top:
        print(f"   {p['nombre']:28} índice {round(p['riesgo'] * 100):3}/100 ({p['nivel']}) · "
              f"{p.get('poblacion', 0):,} pers. · {'; '.join(p['factores'])}")
    sin = [f["properties"]["nombre"] for f in sectores["features"] if f["properties"]["riesgo_sin_zona_construida"]]
    print(f"\nSectores sin zona construida (riesgo de todo el sector): {sin or 'ninguno'}")
    print("✔ data/sectores.geojson, data/riesgo.png y data/modelo_metricas.json")


if __name__ == "__main__":
    if "--solo-niveles" in sys.argv:
        solo_niveles()
    else:
        main()

"""Red de quebradas del distrito y sectores aguas abajo de cada una (para "la quebrada avisa").

Genera en data/:
    cauces_osm.geojson  cauces de OpenStreetMap (solo se bajan si el archivo no existe)
    quebradas.geojson   una línea por quebrada o río, dibujada de arriba (cabecera) hacia abajo
    aguas_abajo.json    para cada quebrada, los sectores que cruza o que están a menos de 250 m
                        del cauce, ordenados de arriba hacia abajo, y en qué cauce desemboca

Cómo se hace:
  1. Se baja de Earth Engine la dirección de flujo, el área de drenaje y la elevación de MERIT Hydro
     (píxeles de unos 90 m) y se sigue el agua píxel por píxel en esta PC.
  2. Es cauce todo píxel con 0,25 km² o más de cuenca. En cada unión, la quebrada sigue hacia
     arriba por el brazo con más cuenca; el otro brazo es un afluente, con su propia línea.
  3. Donde OpenStreetMap tiene dibujado el mismo cauce, se usa ese trazo (hecho sobre imágenes
     de satélite) en vez del de MERIT: en los conos planos donde vive la gente, el cauce que sale
     de un modelo de elevación de 90 m se desvía cientos de metros (en Pedregal, unos 500 m).
  4. Un cauce queda "confirmado" si tiene otro respaldo además del modelo de elevación: el trazo de
     OpenStreetMap, un nombre, o pasar por una zona de flujo de detritos mapeada por el INGEMMET.
     Los demás se guardan con "confirmado": false: en las zonas planas y urbanizadas (Huachipa,
     Carapongo) el modelo de elevación dibuja caminos de escurrimiento que no son quebradas. No se
     muestran en el mapa ni se les asignan reportes.
  5. Los nombres vienen de OpenStreetMap (cauces con nombre) y de los puntos del INGEMMET
     ("Qda. Quirio", "Quebrada Carossio"...). La mayoría de las quebradas chicas no tiene nombre.

Ojo: el umbral de 0,25 km² es más bajo que el del modelo de riesgo (0,5 km²) a propósito: con 0,5
no salen quebradas conocidas como Carossio (0,31 km²) ni La Libertad (0,44 km²). Las que tienen
menos de 0,25 km² (Señor de los Milagros, Virgen del Rosario) no se pueden trazar con píxeles de 90 m.

Correr desde la raíz del repo:
    uv run python scripts/ee_quebradas.py
"""
import json
import math
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import ee
import numpy as np
import shapely
from dotenv import load_dotenv
from shapely.geometry import LineString, MultiLineString, Point, shape
from shapely.ops import linemerge, nearest_points, substring

from descargar_osm import overpass

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
load_dotenv(RAIZ / ".env")
sys.stdout.reconfigure(encoding="utf-8")

# ----------------------------- parámetros ajustables -----------------------------
UMBRAL_QUEBRADA_KM2 = 0.25   # cuenca mínima para que un píxel sea cauce (ver el "Ojo" de arriba)
UMBRAL_RIO_KM2 = 1000        # desde aquí el cauce es un río (Rímac y Santa Eulalia); el Huaycoloro queda como quebrada
MARGEN_GRADOS = 0.03         # se baja el distrito más unos 3 km alrededor
MIN_PIXELES = 4              # las quebradas sin afluentes más cortas que esto (unos 300 m) se descartan
MIN_DENTRO_M = 200           # se guardan los cauces con más de esto dentro del distrito...
MIN_EN_ZONA_M = 200          # confirma un cauce: esta longitud dentro de zonas de flujo de detritos del INGEMMET...
MIN_PARTE_EN_ZONA = 0.3      # ...o esta parte de su largo
DIST_SECTOR_M = 250          # PROVISIONAL: un sector está "junto al cauce" si está a menos de esto
                             # (...y los cauces por donde siguen hacia abajo mientras pasen a esta distancia del distrito)
DIST_OSM_M = 120             # un cauce de OSM es "el mismo" si acompaña al de MERIT a menos de esto...
MIN_PARTE_OSM = 0.3          # ...en al menos esta parte de su largo (y en 5 vértices o más)
DIST_OSM_LLEGA_M = 150       # el trazo de OSM vale hasta abajo si termina a menos de esto del cauce donde desemboca
PASO_M = 50                  # las líneas se miden con un punto cada 50 m
DIST_NOMBRE_PUNTO_M = 150    # un punto del INGEMMET nombra la quebrada más cercana si está a menos de esto
# ----------------------------------------------------------------------------------

# MERIT Hydro, banda "dir": hacia dónde corre el agua de cada píxel (fila, columna)
MOVIMIENTO = {1: (0, 1), 2: (1, 1), 4: (1, 0), 8: (1, -1), 16: (0, -1), 32: (-1, -1), 64: (-1, 0), 128: (-1, 1)}

# Formas distintas de escribir el mismo nombre. Esta equivalencia la decidimos nosotros:
# el INGEMMET escribe "Rayito de Sol" y "Rayo del Sol" y la prensa "Rayos de Sol".
MISMO_NOMBRE = {"rayito de sol": "Rayos de Sol", "rayo del sol": "Rayos de Sol", "rayo de sol": "Rayos de Sol",
                "casorio": "Carossio", "carosio": "Carossio", "el pedregal": "Pedregal", "la canuta": "La Cantuta",
                "viscachera i": "Vizcachera", "vizcahera vallecito sector 12": "Vizcachera"}

LAT0 = -11.95  # latitud media del distrito, para pasar grados a metros
M_POR_GRADO_LON = 111_320 * math.cos(math.radians(LAT0))
M_POR_GRADO_LAT = 110_574


def leer(nombre):
    return json.loads((DATA / f"{nombre}.geojson").read_text(encoding="utf-8"))


def a_metros(geom):
    """Pasa una geometría de grados a metros (aproximación plana, suficiente para un distrito)."""
    return shapely.transform(geom, lambda xy: xy * [M_POR_GRADO_LON, M_POR_GRADO_LAT])


def sin_tildes(texto):
    t = unicodedata.normalize("NFD", str(texto).lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).split())


def nombre_limpio(texto):
    """'Qda. Casorio' -> 'Carossio', 'HUAYCOloro' -> 'Huaycoloro'"""
    texto = re.sub(r"\s+Chosica$", "", " ".join(str(texto).split()).strip(" ."))
    if texto.isupper() or re.search(r"[A-Z]{3}", texto):
        texto = texto.title().replace(" De ", " de ").replace(" Del ", " del ").replace(" La ", " la ")
    return MISMO_NOMBRE.get(sin_tildes(texto), texto)


# ------------------------------ 1. MERIT Hydro ------------------------------

def bajar_merit(limite):
    """Dirección de flujo, área de drenaje y elevación en la cuadrícula original de MERIT Hydro."""
    merit = ee.Image("MERIT/Hydro/v1_0_1")
    t = merit.select("dir").projection().getInfo()["transform"]  # [ancho, 0, oeste, 0, -alto, norte]
    paso_x, oeste0, paso_y, norte0 = t[0], t[2], t[4], t[5]
    o, s, e, n = limite.bounds
    col0, col1 = math.floor((o - MARGEN_GRADOS - oeste0) / paso_x), math.ceil((e + MARGEN_GRADOS - oeste0) / paso_x)
    fil0, fil1 = math.floor((n + MARGEN_GRADOS - norte0) / paso_y), math.ceil((s - MARGEN_GRADOS - norte0) / paso_y)
    oeste, norte = oeste0 + col0 * paso_x, norte0 + fil0 * paso_y
    # Se pide alineado a los píxeles originales: la dirección de flujo no se puede interpolar
    datos = ee.data.computePixels({
        "expression": merit.select(["dir", "upa", "elv"]), "fileFormat": "NUMPY_NDARRAY",
        "grid": {"dimensions": {"width": col1 - col0, "height": fil1 - fil0}, "crsCode": "EPSG:4326",
                 "affineTransform": {"scaleX": paso_x, "shearX": 0, "translateX": oeste,
                                     "shearY": 0, "scaleY": paso_y, "translateY": norte}}})

    def centro(fila, col):  # coordenadas del centro de un píxel
        return oeste + (col + 0.5) * paso_x, norte + (fila + 0.5) * paso_y

    def elevacion(x_m, y_m):  # elevación del píxel donde cae un punto dado en metros
        fila = int((y_m / M_POR_GRADO_LAT - norte) / paso_y)
        col = int((x_m / M_POR_GRADO_LON - oeste) / paso_x)
        fila, col = min(max(fila, 0), datos.shape[0] - 1), min(max(col, 0), datos.shape[1] - 1)
        return float(datos["elv"][fila, col])

    return datos["dir"], datos["upa"], centro, elevacion


# ------------------------------ 2. red de cauces ------------------------------

def trazar_red(direccion, cuenca):
    """Parte los cauces en tramos: cada uno va de su cabecera a su desembocadura."""
    filas, cols = direccion.shape
    entran = defaultdict(list)  # píxel -> píxeles de cauce que le echan su agua
    salidas = []                # píxeles de cauce cuya agua sale del área descargada
    for f, c in zip(*np.nonzero(cuenca >= UMBRAL_QUEBRADA_KM2)):
        f, c = int(f), int(c)
        mov = MOVIMIENTO.get(int(direccion[f, c]))
        abajo = (f + mov[0], c + mov[1]) if mov else None
        if abajo and 0 <= abajo[0] < filas and 0 <= abajo[1] < cols:
            entran[abajo].append((f, c))
        else:
            salidas.append((f, c))

    tramos = []
    pendientes = [(p, None) for p in sorted(salidas, key=lambda p: cuenca[p])]
    while pendientes:
        boca, padre = pendientes.pop()
        yo, pixeles = len(tramos), [boca]
        while True:
            arriba = sorted(entran.get(pixeles[-1], []), key=lambda p: -cuenca[p])
            if not arriba:
                break
            pendientes += [(otro, yo) for otro in arriba[1:]]  # los brazos menores son afluentes
            pixeles.append(arriba[0])                          # se sigue por el de más cuenca
        pixeles.reverse()  # de arriba hacia abajo
        en_borde = min(pixeles[0][0], pixeles[0][1], filas - 1 - pixeles[0][0], cols - 1 - pixeles[0][1]) == 0
        cuenca_km2 = float(cuenca[boca])
        tramos.append({"pixeles": pixeles, "padre": padre, "hijos": [], "cuenca_km2": cuenca_km2,
                       "tipo": "río" if cuenca_km2 >= UMBRAL_RIO_KM2 else "quebrada", "nace_fuera": en_borde})
    for i, t in enumerate(tramos):
        if t["padre"] is not None:
            tramos[t["padre"]]["hijos"].append(i)
    return tramos


def suavizar(puntos):
    """Promedio de cada punto con sus dos vecinos: quita el zigzag de los píxeles sin mover los extremos."""
    p = np.array(puntos, dtype=float)
    if len(p) > 2:
        p[1:-1] = (p[:-2] + p[1:-1] + p[2:]) / 3
    return p


# ------------------------------ 3. trazo de OpenStreetMap ------------------------------

def cauces_osm(limite):
    """Cauces de OpenStreetMap del área, en metros: (los que tienen nombre, todos unidos en líneas largas).

    La descarga se guarda en data/cauces_osm.geojson y se reutiliza (Overpass falla seguido).
    Para bajarlos de nuevo, borra ese archivo.
    """
    ruta = DATA / "cauces_osm.geojson"
    if not ruta.exists():
        print("Bajando cauces de OpenStreetMap...")
        o, s, e, n = limite.bounds
        caja = f"{s - MARGEN_GRADOS},{o - MARGEN_GRADOS},{n + MARGEN_GRADOS},{e + MARGEN_GRADOS}"
        vias = overpass(f'way["waterway"~"^(river|stream)$"]({caja});', "out geom tags;")["elements"]
        ruta.write_text(json.dumps({
            "type": "FeatureCollection", "fuente": "© OpenStreetMap contributors (waterway = river o stream)",
            "descargado": datetime.now().astimezone().isoformat(timespec="minutes"),
            "features": [{"type": "Feature",
                          "properties": {"osm_id": f"way/{v['id']}", "nombre": v["tags"].get("name"),
                                         "waterway": v["tags"].get("waterway")},
                          "geometry": {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in v["geometry"]]}}
                         for v in vias if len(v.get("geometry", [])) > 1]}, ensure_ascii=False), encoding="utf-8")
    con_nombre, todas = defaultdict(list), []
    for f in leer("cauces_osm")["features"]:
        linea = a_metros(shape(f["geometry"]))
        todas.append(linea)
        nombre = f["properties"]["nombre"]
        if nombre:
            nombre = re.sub(r"^(Qu\w*brada|R[ií]o)\s+", "", nombre.replace("_", " "))
            con_nombre[nombre_limpio(nombre)].append(linea)
    unidas = linemerge(MultiLineString(todas))  # OSM guarda cada cauce en varios pedazos: se pegan
    unidas = list(unidas.geoms) if unidas.geom_type == "MultiLineString" else [unidas]
    return {n: MultiLineString(ls) for n, ls in con_nombre.items()}, unidas


def seguir_osm(puntos, osm, libres, linea_padre):
    """Si un cauce de OSM acompaña a este tramo, devuelve el tramo siguiendo ese trazo; si no, None.

    También devuelve a cuántos metros quedaba cada vértice de MERIT del cauce de OSM (para medir el error).
    """
    vertices = shapely.points(puntos)
    mejor = None
    for k in libres:
        junto = np.nonzero(shapely.distance(vertices, osm[k]) <= DIST_OSM_M)[0]
        if len(junto) >= max(5, MIN_PARTE_OSM * len(vertices)) and (mejor is None or len(junto) > len(mejor[1])):
            mejor = (osm[k], junto)
    if mejor is None:
        return None, []
    linea, junto = mejor
    desde, hasta = linea.project(vertices[junto[0]]), linea.project(vertices[junto[-1]])
    if desde == hasta:
        return None, []
    parte = substring(linea, desde, linea.length if hasta > desde else 0)  # desde donde se juntan, hacia abajo
    fin = Point(parte.coords[-1])
    if linea_padre is not None and fin.distance(linea_padre) <= DIST_OSM_LLEGA_M:
        resto, ultimo = puntos[:0], len(puntos) - 1   # el trazo de OSM llega hasta el cauce donde desemboca
    else:
        ultimo = int(np.argmin(shapely.distance(vertices, fin)))
        if vertices[ultimo].distance(fin) > DIST_OSM_LLEGA_M or ultimo <= junto[0]:
            return None, []                           # el trazo de OSM se va para otro lado: no se usa
        resto = puntos[ultimo + 1:]                   # OSM se acaba antes: se sigue con MERIT
    desfase = shapely.distance(vertices[junto[0]:ultimo + 1], linea).tolist()
    return np.vstack([puntos[:junto[0]], np.array(parte.coords), resto]), desfase


def armar_lineas(tramos, centro, osm):
    """Línea de cada tramo, en metros, de arriba hacia abajo. Devuelve el desfase medido entre MERIT y OSM."""
    libres, desfases = set(range(len(osm))), []
    # De mayor a menor cuenca: así el cauce donde desemboca cada tramo ya está armado
    for i in sorted(range(len(tramos)), key=lambda i: -tramos[i]["cuenca_km2"]):
        t = tramos[i]
        puntos = suavizar([centro(*p) for p in t["pixeles"]]) * [M_POR_GRADO_LON, M_POR_GRADO_LAT]
        propia = LineString(puntos) if len(puntos) > 1 else Point(puntos[0])
        padre = tramos[t["padre"]]["linea_m"] if t["padre"] is not None else None
        t["trazo"] = "MERIT Hydro"
        if len(puntos) > 1:
            con_osm, desfase = seguir_osm(puntos, osm, libres, padre)
            if con_osm is not None and t["tipo"] == "quebrada":  # los ríos se dejan como salen de MERIT
                puntos, t["trazo"] = con_osm, "OpenStreetMap y MERIT Hydro"
                desfases += desfase
        # Los cauces de OSM que van pegados a este tramo ya no sirven para sus afluentes
        for k in list(libres):
            muestras = shapely.points([osm[k].interpolate(d).coords[0] for d in np.arange(0, osm[k].length, PASO_M)])
            if len(muestras) and (shapely.distance(muestras, propia) <= DIST_OSM_LLEGA_M).mean() >= 0.5:
                libres.discard(k)
        if padre is not None:  # la línea termina encima del cauce donde desemboca
            puntos = np.vstack([puntos, padre.interpolate(padre.project(Point(puntos[-1]))).coords[0]])
        if len(puntos) == 1:   # un solo píxel suelto en el borde: se descarta después por corto
            puntos = np.vstack([puntos, puntos])
        t["linea_m"] = LineString(puntos)
        t["desemboca_km"] = padre.project(Point(puntos[-1])) / 1000 if padre is not None else None
    return desfases


def elegir_tramos(tramos, limite_m):
    """Se quedan los cauces que corren dentro del distrito y los cauces por donde siguen hacia abajo.

    Los que solo lo rozan (laderas que bajan hacia otro valle, quebradas de la otra orilla del Rímac) se descartan.
    """
    guardar = [False] * len(tramos)
    for i, t in enumerate(tramos):
        corto = len(t["pixeles"]) < MIN_PIXELES and not t["hijos"]
        rio_del_borde = t["tipo"] == "río" and t["linea_m"].distance(limite_m) <= DIST_SECTOR_M  # el Santa Eulalia
        if rio_del_borde or (not corto and t["linea_m"].intersection(limite_m).length > MIN_DENTRO_M):
            guardar[i] = True
            i = t["padre"]  # hacia abajo, mientras el cauce siga junto al distrito (ríos del borde)
            while i is not None and not guardar[i] and tramos[i]["linea_m"].distance(limite_m) <= DIST_SECTOR_M:
                guardar[i] = True
                i = tramos[i]["padre"]
    return guardar


def zonas_huaico():
    """Zonas de flujo de detritos mapeadas por el INGEMMET (polígonos), unidas y en metros."""
    return shapely.union_all([a_metros(shape(f["geometry"]).buffer(0)) for f in leer("ingemmet/procesos")["features"]
                              if f["properties"].get("tipo") == "Flujo de detritos"])


def respaldo(t, zonas_m):
    """Qué confirma que el cauce existe, además del modelo de elevación."""
    lista = []
    if t["trazo"] != "MERIT Hydro":
        lista.append("trazo de OpenStreetMap")
    en_zona = t["linea_m"].intersection(zonas_m).length
    if en_zona >= MIN_EN_ZONA_M or en_zona >= MIN_PARTE_EN_ZONA * t["linea_m"].length:
        lista.append("zona de flujo de detritos del INGEMMET")
    return lista + [f"nombre en {fuente}" for fuente in t["nombre_fuente"]]


# ------------------------------ 4. nombres ------------------------------

def puntos_ingemmet():
    """Puntos del INGEMMET que dicen el nombre de una quebrada: (nombre, punto en metros)."""
    patron = re.compile(r"(?:Qda\.|Quebrada)\s+([^;,/]+)", re.IGNORECASE)
    hallados = []
    for archivo, campos in (("ingemmet/zonas_criticas", ["paraje"]), ("ingemmet/inventario", ["sector", "nombre"])):
        for f in leer(archivo)["features"]:
            if f["geometry"]["type"] != "Point":
                continue
            for campo in campos:
                m = patron.search(f["properties"].get(campo) or "")
                if m:
                    hallados.append((nombre_limpio(m.group(1)), a_metros(Point(f["geometry"]["coordinates"][:2]))))
                    break
    return hallados


def poner_nombres(tramos, osm_con_nombre, ingemmet):
    """Reparte los nombres: cada uno queda en un solo tramo, el que junta más votos."""
    votos = defaultdict(Counter)   # tramo -> nombre (sin tildes) -> votos
    escrito = defaultdict(Counter)  # nombre sin tildes -> formas de escribirlo
    origen = defaultdict(set)      # (tramo, nombre) -> de dónde salió
    for i, t in enumerate(tramos):
        for nombre, lineas in osm_con_nombre.items():
            juntos = int((shapely.distance(t["puntos"], lineas) <= DIST_OSM_M).sum())
            if juntos >= 10 or (juntos >= 5 and juntos >= MIN_PARTE_OSM * len(t["puntos"])):
                votos[i][sin_tildes(nombre)] += 3 + juntos / 1000  # OSM vale más que un punto suelto
                escrito[sin_tildes(nombre)][nombre] += 3
                origen[(i, sin_tildes(nombre))].add("OpenStreetMap")
    quebradas = [i for i, t in enumerate(tramos) if t["tipo"] == "quebrada"]
    for nombre, punto in ingemmet:
        escrito[sin_tildes(nombre)][nombre] += 1
        for i in quebradas:  # vota por todas las que tiene cerca: junto a una unión no se sabe cuál es
            if tramos[i]["linea_m"].distance(punto) <= DIST_NOMBRE_PUNTO_M:
                votos[i][sin_tildes(nombre)] += 1
                origen[(i, sin_tildes(nombre))].add("INGEMMET")

    # Cada tramo pide su nombre más votado; si otro tramo lo tiene con más votos, pide el siguiente.
    # Si empatan, se lo queda el de mayor cuenca (el cauce principal y no su afluente).
    dueno, elegido = {}, {}
    cambio = True
    while cambio:
        cambio = False
        for i in sorted(votos, key=lambda i: -tramos[i]["cuenca_km2"]):
            if i in elegido:
                continue
            for nombre, n in votos[i].most_common():
                if nombre not in dueno or n > votos[dueno[nombre]][nombre]:
                    if nombre in dueno:
                        del elegido[dueno[nombre]]
                    dueno[nombre], elegido[i], cambio = i, nombre, True
                    break

    def forma(nombre):  # la forma más usada; si empatan, la que lleva tildes
        return max(escrito[nombre], key=lambda e: (escrito[nombre][e], e != sin_tildes(e).title(), e))

    for i, t in enumerate(tramos):
        t["nombre"] = forma(elegido[i]) if i in elegido else None
        t["nombre_fuente"] = sorted(origen[(i, elegido[i])]) if i in elegido else []
        t["otros_nombres"] = [forma(n) for n, _ in votos[i].most_common() if n not in dueno] if i in elegido else []


def nombre_completo(t):
    if not t["nombre"]:
        return None
    return ("Río " if t["tipo"] == "río" else "Quebrada ") + t["nombre"]


# ------------------------------ 5. sectores aguas abajo ------------------------------

def sectores_junto_al_cauce(t, sectores_m, elevacion, rios_m):
    """Sectores que el cauce cruza o tiene a menos de DIST_SECTOR_M, de arriba hacia abajo.

    "otra_orilla" marca los sectores que quedan cerca de una quebrada solo porque están frente a su
    desembocadura, con el río de por medio: el huaico de esa quebrada no baja por ahí.
    """
    lista = []
    for props, geom in sectores_m:
        dist = shapely.distance(t["puntos"], geom)
        cerca = np.nonzero(dist <= DIST_SECTOR_M)[0]
        if len(cerca):
            entra = t["puntos"][cerca[0]]
            mas_cerca = LineString(nearest_points(t["linea_m"], geom))  # del cauce al borde del sector
            lista.append({"id": props["id"], "nombre": props["nombre"],
                          "km_entra": round(float(t["km"][cerca[0]]), 2), "km_sale": round(float(t["km"][cerca[-1]]), 2),
                          "elev_entra_m": round(elevacion(entra.x, entra.y)), "cruza": bool((dist[cerca] == 0).any()),
                          "dist_min_m": round(float(dist.min())),
                          "otra_orilla": bool(t["tipo"] == "quebrada" and mas_cerca.length > 1
                                              and mas_cerca.crosses(rios_m))})
    return sorted(lista, key=lambda s: (s["km_entra"], s["km_sale"]))


def main():
    ee.Initialize(project=os.getenv("EE_PROJECT"))
    limite = shape(leer("limite")["features"][0]["geometry"])
    sectores_m = [(f["properties"], a_metros(shape(f["geometry"]))) for f in leer("sectores")["features"]]

    print("Bajando MERIT Hydro de Earth Engine...")
    direccion, cuenca, centro, elevacion = bajar_merit(limite)
    osm_con_nombre, osm = cauces_osm(limite)
    tramos = trazar_red(direccion, cuenca)
    desfases = armar_lineas(tramos, centro, osm)
    guardar = elegir_tramos(tramos, a_metros(limite))
    print(f"  {direccion.shape[1]} × {direccion.shape[0]} píxeles, {len(tramos)} tramos de cauce, "
          f"{sum(guardar)} dentro del distrito")

    # Se numeran: primero los ríos, luego las quebradas de mayor a menor cuenca
    orden = sorted((i for i in range(len(tramos)) if guardar[i]),
                   key=lambda i: (tramos[i]["tipo"] != "río", -tramos[i]["cuenca_km2"]))
    for n, i in enumerate(orden, 1):
        tramos[i]["id"] = f"Q{n:03d}"
    elegidos = [tramos[i] for i in orden]
    for t in elegidos:
        # None si no desemboca en ningún cauce guardado (sale del distrito o del área descargada)
        t["desemboca_en"] = tramos[t["padre"]].get("id") if t["padre"] is not None else None
        # Un punto cada 50 m, con los kilómetros recorridos desde la cabecera
        medida = shapely.segmentize(t["linea_m"], PASO_M)
        coords = np.array(medida.coords)
        t["puntos"] = shapely.points(coords)
        t["km"] = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(coords, axis=0).T))]) / 1000
    poner_nombres(elegidos, osm_con_nombre, puntos_ingemmet())
    zonas_m = zonas_huaico()
    for t in elegidos:
        t["respaldo"] = respaldo(t, zonas_m)
        t["confirmado"] = t["tipo"] == "río" or bool(t["respaldo"])

    por_id = {t["id"]: t for t in elegidos}
    rios_m = MultiLineString([t["linea_m"] for t in elegidos if t["tipo"] == "río"])
    features, aguas_abajo = [], {}
    for t in elegidos:
        padre = por_id.get(t["desemboca_en"])
        coords = np.array(t["linea_m"].coords)
        props = {
            "id": t["id"], "nombre": nombre_completo(t), "otros_nombres": t["otros_nombres"],
            "nombre_fuente": t["nombre_fuente"], "tipo": t["tipo"], "trazo": t["trazo"],
            "confirmado": t["confirmado"], "respaldo": t["respaldo"],
            "largo_km": round(t["linea_m"].length / 1000, 2), "cuenca_km2": round(t["cuenca_km2"], 2),
            "elev_arriba_m": round(elevacion(*coords[0])), "elev_abajo_m": round(elevacion(*coords[-1])),
            "nace_fuera": t["nace_fuera"],  # el cauce viene de más arriba del área descargada
            "desemboca_en": t["desemboca_en"],
            "desemboca_en_nombre": (nombre_completo(padre) or f"quebrada sin nombre ({padre['id']})") if padre else None,
            "desemboca_km": round(t["desemboca_km"], 2) if padre else None,
        }
        grados = coords / [M_POR_GRADO_LON, M_POR_GRADO_LAT]
        features.append({"type": "Feature", "properties": props, "geometry": {
            "type": "LineString", "coordinates": [[round(x, 6), round(y, 6)] for x, y in grados]}})
        aguas_abajo[t["id"]] = {**{k: props[k] for k in ("nombre", "tipo", "confirmado", "largo_km", "desemboca_en",
                                                         "desemboca_km")},
                                "sectores": sectores_junto_al_cauce(t, sectores_m, elevacion, rios_m)}

    largo = sum(t["linea_m"].length for t in elegidos) / 1000
    largo_osm = sum(t["linea_m"].length for t in elegidos if t["trazo"] != "MERIT Hydro") / 1000
    desfase = {"vertices_comparados": len(desfases), "mediana_m": round(float(np.median(desfases))),
               "percentil_90_m": round(float(np.percentile(desfases, 90))), "maximo_m": round(max(desfases))}
    fuente = ("Cauces trazados con MERIT Hydro v1.0.1 (Yamazaki et al., 2019; píxeles de 90 m) en Google Earth Engine "
              "y corregidos con los cauces de OpenStreetMap (© OpenStreetMap contributors); nombres de OpenStreetMap "
              "y de los puntos de peligros geológicos del INGEMMET")
    quebradas = [t for t in elegidos if t["tipo"] == "quebrada"]
    dudosas = [t for t in quebradas if not t["confirmado"]]
    limites = (f"Las quebradas de esta zona son cauces secos casi todo el año: llevan agua y lodo solo cuando llueve "
               f"fuerte en los cerros. De {len(quebradas)} quebradas trazadas, {len(quebradas) - len(dudosas)} están "
               f"confirmadas por otra fuente (trazo de OpenStreetMap, nombre, o una zona de flujo de detritos mapeada por "
               f"el INGEMMET); las otras {len(dudosas)} salen solo del modelo de elevación, no se muestran en el mapa y no "
               f"reciben reportes. De {largo:.0f} km de cauce, {largo_osm:.0f} km están en tramos que siguen el trazo de "
               f"OpenStreetMap; el resto sale de un modelo de elevación de 90 m. Donde se pudo comparar, el cauce del modelo de "
               f"elevación quedaba a {desfase['mediana_m']} m del de OpenStreetMap (mediana), a más de "
               f"{desfase['percentil_90_m']} m en 1 de cada 10 puntos y hasta a {desfase['maximo_m']} m en los conos "
               f"planos: ese es el error esperable en los tramos sin corregir. No se trazan quebradas con menos de "
               f"{str(UMBRAL_QUEBRADA_KM2).replace('.', ',')} km² de cuenca. La mayoría de las quebradas chicas no tiene nombre.")
    generado = datetime.now().astimezone().isoformat(timespec="minutes")
    parametros = {"cuenca_minima_cauce_km2": UMBRAL_QUEBRADA_KM2, "cuenca_minima_rio_km2": UMBRAL_RIO_KM2,
                  "dist_sector_m": DIST_SECTOR_M, "dist_sector_nota": "provisional, elegida por el equipo"}
    (DATA / "quebradas.geojson").write_text(json.dumps(
        {"type": "FeatureCollection", "fuente": fuente, "generado": generado, "limites": limites,
         "desfase_merit_osm": desfase, "features": features}, ensure_ascii=False), encoding="utf-8")
    (DATA / "aguas_abajo.json").write_text(json.dumps(
        {"fuente": fuente, "generado": generado, "limites": limites, "parametros": parametros,
         "quebradas": aguas_abajo}, ensure_ascii=False, indent=1), encoding="utf-8")

    rios = [t for t in elegidos if t["tipo"] == "río"]
    con_nombre = [t for t in elegidos if t["nombre"] and t["tipo"] == "quebrada"]
    print(f"✔ data/quebradas.geojson: {len(rios)} ríos y {len(elegidos) - len(rios)} quebradas "
          f"({len(con_nombre)} con nombre), {largo:.0f} km de cauce, {largo_osm:.0f} km en tramos que siguen a OpenStreetMap")
    print(f"   quebradas confirmadas: {len(quebradas) - len(dudosas)} "
          f"({sum('trazo de OpenStreetMap' in t['respaldo'] for t in quebradas)} con trazo de OpenStreetMap, "
          f"{sum('zona de flujo de detritos del INGEMMET' in t['respaldo'] for t in quebradas)} en zona de huaico del "
          f"INGEMMET); sin confirmar: {len(dudosas)} ({sum(t['linea_m'].length for t in dudosas) / 1000:.0f} km)")
    print(f"✔ data/aguas_abajo.json: {sum(1 for q in aguas_abajo.values() if q['sectores'])} cauces con sectores al lado")
    print(f"   MERIT frente a OpenStreetMap donde hay los dos: mediana {desfase['mediana_m']} m, percentil 90 "
          f"{desfase['percentil_90_m']} m, máximo {desfase['maximo_m']} m ({desfase['vertices_comparados']} vértices)")
    print("   con nombre:")
    for t in rios + con_nombre:
        q, p = aguas_abajo[t["id"]], features[elegidos.index(t)]["properties"]
        otros = f" (también: {', '.join(t['otros_nombres'])})" if t["otros_nombres"] else ""
        print(f"   {t['id']} {nombre_completo(t)}{otros} [{', '.join(t['nombre_fuente'])}] · trazo: {t['trazo']} · "
              f"{q['largo_km']} km · {t['cuenca_km2']:.2f} km² → {p['desemboca_en_nombre'] or 'sale del área'}"
              f"\n        sectores: {' → '.join(s['nombre'] for s in q['sectores'] if not s['otra_orilla']) or '(ninguno)'}")
        if any(s["otra_orilla"] for s in q["sectores"]):
            print(f"        al otro lado del río: {', '.join(s['nombre'] for s in q['sectores'] if s['otra_orilla'])}")


if __name__ == "__main__":
    main()

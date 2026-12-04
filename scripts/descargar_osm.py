"""Descarga de OpenStreetMap (Overpass) los datos base de Lurigancho-Chosica.

Genera en data/:
    limite.geojson    límite del distrito (polígono)
    barrios.geojson   barrios, asentamientos y anexos (puntos)
    colegios.geojson  colegios e institutos (puntos)
    salud.geojson     hospitales, postas y clínicas (puntos)
    refugios.geojson  puntos de reunión y refugios (puntos)

Correr desde la raíz del repo:
    uv run python scripts/descargar_osm.py
"""
import json
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path

import truststore

# Certificados de Windows: con los que trae Python, overpass-api.de sale como "certificado vencido"
CERTIFICADOS = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)

SERVIDORES = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

# "^Lurigancho" evita confundirlo con San Juan de Lurigancho.
AREA = 'area["boundary"="administrative"]["admin_level"="8"]["name"~"^Lurigancho"]->.d;'

CONSULTAS = {
    "barrios": AREA + 'nwr["place"~"^(neighbourhood|suburb|quarter|village|hamlet|locality)$"](area.d);',
    "colegios": AREA + 'nwr["amenity"~"^(school|kindergarten|college|university)$"](area.d);',
    "salud": AREA + '(nwr["amenity"~"^(hospital|clinic|doctors)$"](area.d);'
                    'nwr["healthcare"~"^(hospital|clinic|centre|doctor)$"](area.d););',
    "refugios": AREA + '(nwr["emergency"="assembly_point"](area.d);'
                       'nwr["amenity"="shelter"](area.d);'
                       'nwr["social_facility"="shelter"](area.d););',
}


def overpass(cuerpo: str, salida: str = "out center tags;") -> dict:
    q = f"[out:json][timeout:180];{cuerpo}{salida}"
    datos = urllib.parse.urlencode({"data": q}).encode()
    ultimo_error = None
    for url in SERVIDORES:
        for intento in range(2):
            try:
                req = urllib.request.Request(url, data=datos, headers={"User-Agent": "VIGIA-hackathon/0.1"})
                with urllib.request.urlopen(req, timeout=200, context=CERTIFICADOS) as r:
                    return json.loads(r.read().decode("utf-8"))
            except Exception as e:  # servidor ocupado: reintentar
                ultimo_error = e
                print(f"  ...{url} falló ({e}); reintentando")
                time.sleep(5)
    raise SystemExit(f"Overpass no respondió: {ultimo_error}")


def a_puntos(elementos: list) -> dict:
    feats = []
    for el in elementos:
        if "lat" in el:
            lon, lat = el["lon"], el["lat"]
        elif "center" in el:
            lon, lat = el["center"]["lon"], el["center"]["lat"]
        else:
            continue
        tags = el.get("tags", {})
        props = {"osm_id": f'{el["type"]}/{el["id"]}', "nombre": tags.get("name"), **tags}
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                      "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def unir_anillos(segmentos: list) -> list:
    """Une los tramos 'outer' de una relación en anillos cerrados."""
    segs = [s[:] for s in segmentos if len(s) > 1]
    anillos = []
    while segs:
        anillo = segs.pop(0)
        cambio = True
        while anillo[0] != anillo[-1] and cambio:
            cambio = False
            for i, s in enumerate(segs):
                if s[0] == anillo[-1]:
                    anillo += s[1:]
                elif s[-1] == anillo[-1]:
                    anillo += s[::-1][1:]
                elif s[-1] == anillo[0]:
                    anillo = s[:-1] + anillo
                elif s[0] == anillo[0]:
                    anillo = s[::-1][:-1] + anillo
                else:
                    continue
                segs.pop(i)
                cambio = True
                break
        if anillo[0] != anillo[-1]:
            anillo.append(anillo[0])
        if len(anillo) >= 4:
            anillos.append(anillo)
    return anillos


def limite() -> dict:
    res = overpass('rel["boundary"="administrative"]["admin_level"="8"]["name"~"^Lurigancho"];', "out geom;")
    rels = res.get("elements", [])
    if not rels:
        raise SystemExit("No se encontró el límite de Lurigancho en OSM.")
    rel = rels[0]
    outer = [[[p["lon"], p["lat"]] for p in m["geometry"]]
             for m in rel.get("members", []) if m.get("role") == "outer" and "geometry" in m]
    anillos = unir_anillos(outer)
    geom = ({"type": "Polygon", "coordinates": [anillos[0]]} if len(anillos) == 1
            else {"type": "MultiPolygon", "coordinates": [[a] for a in anillos]})
    print(f"  límite: {rel['tags'].get('name')} (relation/{rel['id']}), {len(anillos)} anillo(s)")
    return {"type": "FeatureCollection", "features": [{
        "type": "Feature", "geometry": geom,
        "properties": {"nombre": rel["tags"].get("name"), "osm_id": f"relation/{rel['id']}"}}]}


def guardar(nombre: str, fc: dict):
    ruta = DATA / f"{nombre}.geojson"
    ruta.write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
    print(f"  ✔ {ruta.relative_to(DATA.parent)}: {len(fc['features'])} elementos")


if __name__ == "__main__":
    print("Descargando límite del distrito...")
    guardar("limite", limite())
    for nombre, cuerpo in CONSULTAS.items():
        print(f"Descargando {nombre}...")
        guardar(nombre, a_puntos(overpass(cuerpo)["elements"]))
        time.sleep(2)  # ser amables con el servidor público
    print("Listo. Ahora corre: uv run python scripts/crear_sectores.py")

"""Crea data/sectores.geojson: un polígono por barrio, recortado al distrito.

Usa un diagrama de Voronoi a partir de los puntos de barrios de OSM. Si hay
muy pocos barrios con nombre, usa una cuadrícula de ~1.5 km.
Cuenta colegios y establecimientos de salud dentro de cada sector.

Correr después de descargar_osm.py:
    uv run python scripts/crear_sectores.py
"""
import json
from pathlib import Path

from shapely.geometry import MultiPoint, Point, box, mapping, shape
from shapely.ops import unary_union, voronoi_diagram

DATA = Path(__file__).resolve().parent.parent / "data"


def cargar(nombre):
    ruta = DATA / f"{nombre}.geojson"
    if not ruta.exists():
        raise SystemExit(f"Falta {ruta}. Corre primero scripts/descargar_osm.py")
    return json.loads(ruta.read_text(encoding="utf-8"))["features"]


distrito = unary_union([shape(f["geometry"]) for f in cargar("limite")]).buffer(0)

# Barrios con nombre y dentro del distrito; sin duplicados de nombre.
barrios, vistos = [], set()
for f in cargar("barrios"):
    nombre = (f["properties"].get("nombre") or "").strip()
    pt = shape(f["geometry"])
    if nombre and nombre.lower() not in vistos and distrito.contains(pt):
        vistos.add(nombre.lower())
        barrios.append((nombre, f["properties"].get("place"), pt))

celdas = []
if len(barrios) >= 8:
    print(f"Voronoi con {len(barrios)} barrios")
    vor = voronoi_diagram(MultiPoint([b[2] for b in barrios]), envelope=distrito.envelope.buffer(0.05))
    for poly in vor.geoms:
        recorte = poly.intersection(distrito)
        if recorte.is_empty:
            continue
        dueño = next((b for b in barrios if poly.contains(b[2])), None)
        if dueño:
            celdas.append((dueño[0], dueño[1], recorte))
else:
    print(f"Solo {len(barrios)} barrios con nombre: uso cuadrícula de ~1.5 km")
    paso = 0.0135  # ~1.5 km
    minx, miny, maxx, maxy = distrito.bounds
    fila, y = 0, miny
    while y < maxy:
        col, x = 0, minx
        while x < maxx:
            c = box(x, y, x + paso, y + paso).intersection(distrito)
            if not c.is_empty and c.area > (paso * paso) * 0.1:
                celdas.append((f"Sector {chr(65 + fila % 26)}{col + 1}", "grid", c))
            x += paso
            col += 1
        y += paso
        fila += 1

colegios = [shape(f["geometry"]) for f in cargar("colegios")]
salud = [shape(f["geometry"]) for f in cargar("salud")]

feats = []
for i, (nombre, tipo, geom) in enumerate(sorted(celdas, key=lambda c: c[0]), start=1):
    feats.append({
        "type": "Feature",
        "geometry": mapping(geom.simplify(0.0002, preserve_topology=True)),
        "properties": {
            "id": f"S{i:03d}",
            "nombre": nombre,
            "tipo_osm": tipo,
            "colegios": sum(geom.contains(p) for p in colegios),
            "salud": sum(geom.contains(p) for p in salud),
            "riesgo": None,      # día 3: probabilidad del Random Forest
            "poblacion": None,   # día 2-3: GHSL
        },
    })

salida = DATA / "sectores.geojson"
salida.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False),
                  encoding="utf-8")
print(f"✔ {salida.relative_to(DATA.parent)}: {len(feats)} sectores")

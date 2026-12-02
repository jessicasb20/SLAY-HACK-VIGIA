"""Avisos meteorológicos de lluvia del SENAMHI durante el ciclón Yaku (marzo de 2023).

Para el modo Repetición. Baja el índice de avisos de 2023 y el mapa de cada día, cruza sus
polígonos con el distrito (data/limite.geojson) y guarda data/senamhi/avisos_marzo_2023.json
con el nivel del aviso en Lurigancho-Chosica día por día.

Ojo: NO es el "aviso de activación de quebradas" que se muestra en el modo Ahora. De ese
producto el SENAMHI no guarda archivo de 2023 (su capa histórica está vacía). Lo que sí se
conserva son los avisos meteorológicos numerados (lluvia), con un mapa por día.

Usa dos librerías solo para este script (leer los mapas en formato PMTiles), así que se corre así:
    uv run --with pmtiles --with mapbox-vector-tile python scripts/descargar_avisos_2023.py
Los mapas bajados quedan en data/raw/ (no se suben a git).
"""
import gzip
import json
import math
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import mapbox_vector_tile
import numpy as np
import shapely
from pmtiles.reader import MmapSource, Reader
from shapely.geometry import box, shape
from shapely.ops import unary_union

DATA = Path(__file__).resolve().parent.parent / "data"
CRUDO = DATA / "raw" / "senamhi_2023"
BASE = "https://servicios.senamhi.gob.pe/api/tiles/avisos/meteorologicos/"
DESDE, HASTA = "2023-03-08", "2023-03-21"     # días que cubre la repetición
COLORES = {1: "sin aviso (blanco)", 2: "amarillo", 3: "naranja", 4: "rojo"}
sys.stdout.reconfigure(encoding="utf-8")


def bajar(nombre: str) -> Path:
    ruta = CRUDO / nombre
    if not ruta.exists():
        req = urllib.request.Request(BASE + nombre, headers={"User-Agent": "VIGIA-hackathon/0.1"})
        with urllib.request.urlopen(req, timeout=120) as r:
            ruta.write_bytes(r.read())
    return ruta


def tesela_de(lon, lat, z):
    n = 2 ** z
    return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)


def a_lonlat(tx, ty, z, extension):
    """Función que pasa las coordenadas internas de una tesela (0..extension, y hacia abajo) a lon/lat."""
    n = 2 ** z

    def convertir(xy):
        lon = (tx + xy[:, 0] / extension) / n * 360 - 180
        lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (ty + xy[:, 1] / extension) / n))))
        return np.column_stack([lon, lat])
    return convertir


def area_por_nivel(ruta: Path, distrito) -> dict:
    """Fracción del distrito cubierta por cada nivel del aviso en el mapa de ese día.

    Si dos polígonos se superponen, cuenta el de nivel más alto (así la suma nunca pasa de 100 %).
    """
    zonas = {}
    oeste, sur, este, norte = distrito.bounds
    with open(ruta, "rb") as fh:
        lector = Reader(MmapSource(fh))
        z = lector.header()["max_zoom"]
        (x0, y0), (x1, y1) = tesela_de(oeste, norte, z), tesela_de(este, sur, z)
        for tx in range(x0, x1 + 1):
            for ty in range(y0, y1 + 1):
                datos = lector.get(z, tx, ty)
                if datos is None:
                    continue
                if datos[:2] == b"\x1f\x8b":
                    datos = gzip.decompress(datos)
                for capa in mapbox_vector_tile.decode(datos, default_options={"y_coord_down": True}).values():
                    ext = capa["extent"]
                    conv = a_lonlat(tx, ty, z, ext)
                    for f in capa["features"]:
                        # se recorta al cuadro de la tesela para no contar dos veces los bordes
                        geom = shapely.transform(shape(f["geometry"]).buffer(0).intersection(box(0, 0, ext, ext)), conv)
                        parte = geom.intersection(distrito)
                        if not parte.is_empty:
                            zonas.setdefault(int(f["properties"]["nivel"]), []).append(parte)
    fraccion, cubierto = {}, None
    for nivel in sorted(zonas, reverse=True):          # del nivel más alto al más bajo
        zona = unary_union(zonas[nivel])
        propia = zona if cubierto is None else zona.difference(cubierto)
        cubierto = zona if cubierto is None else cubierto.union(zona)
        if propia.area / distrito.area >= 0.0005:      # se ignoran astillas de borde
            fraccion[nivel] = propia.area / distrito.area
    return dict(sorted(fraccion.items()))


def main():
    CRUDO.mkdir(parents=True, exist_ok=True)
    distrito = shape(json.loads((DATA / "limite.geojson").read_text(encoding="utf-8"))["features"][0]["geometry"]).buffer(0)
    indice = json.loads(bajar("indice-2023.json").read_text(encoding="utf-8"))

    # Un registro por día, con los avisos de lluvia que ese día tocan el distrito con nivel amarillo o más
    por_dia = {(date.fromisoformat(DESDE) + timedelta(days=i)).isoformat(): []
               for i in range((date.fromisoformat(HASTA) - date.fromisoformat(DESDE)).days + 1)}
    for aviso in sorted(indice["avisos"], key=lambda a: a["aviso"]):
        if not any(p in aviso["fenomeno"].lower() for p in ("precipit", "lluvia")):
            continue
        for mapa in aviso["mapas"]:
            dia = mapa["inicio"][:10]
            if dia not in por_dia:
                continue
            fraccion = area_por_nivel(bajar(mapa["archivo"]), distrito)
            if not fraccion or max(fraccion) < 2:
                continue
            por_dia[dia].append({
                "aviso": aviso["aviso"], "fenomeno": aviso["fenomeno"], "emitido": aviso["emision"],
                "nivel": max(fraccion), "color": COLORES[max(fraccion)],
                "pct_del_distrito_por_nivel": {COLORES[n]: round(100 * f, 1) for n, f in fraccion.items()},
                "vigencia_del_aviso": [aviso["inicio"], aviso["fin"]],
                "mapa": BASE + mapa["archivo"],
            })
    dias = []
    for dia, avisos in por_dia.items():
        nivel = max((a["nivel"] for a in avisos), default=1)
        dias.append({"fecha": dia, "nivel": nivel, "color": COLORES[nivel], "avisos": avisos})

    salida = {
        "fuente": "SENAMHI, avisos meteorológicos de 2023",
        "url": "https://www.senamhi.gob.pe/?p=aviso-meteorologico&anio=2023&dp=lima",
        "indice": BASE + "indice-2023.json",
        "descargado": date.today().isoformat(),
        "que_es": "Aviso meteorológico de lluvia (no es el aviso de activación de quebradas, del que el SENAMHI "
                  "no conserva archivo de 2023).",
        "como": "Se cruzan los polígonos del mapa de cada día con el límite del distrito. 'nivel' es el más alto "
                "que toca Lurigancho-Chosica.",
        "niveles": {str(n): c for n, c in COLORES.items()},
        "dias": dias,
    }
    ruta = DATA / "senamhi" / "avisos_marzo_2023.json"
    ruta.write_text(json.dumps(salida, ensure_ascii=False, indent=2), encoding="utf-8")
    for d in dias:
        detalle = "; ".join(f"aviso {a['aviso']}: {a['pct_del_distrito_por_nivel']}" for a in d["avisos"])
        print(f"  {d['fecha']}  {d['color']:20} {detalle}")
    print(f"✔ {ruta.relative_to(DATA.parent)}: {len(dias)} días")


if __name__ == "__main__":
    main()

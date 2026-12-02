"""Evalúa qué espacios abiertos sirven como punto seguro (para la función punto_seguro).

Lee data/espacios_abiertos.geojson (parques, losas, plazas de OpenStreetMap) y data/refugios.geojson,
mira en Earth Engine el riesgo alrededor de cada uno y guarda data/puntos_seguros.geojson.

Un espacio es "apto" si:
  - el riesgo promedio en 100 m a la redonda es bajo (menor que el corte de "bajo" del modelo),
  - ningún píxel en ese radio es inundable, y
  - está a 100 m o más de una quebrada.
De los demás se guardan igual sus valores: punto_seguro() los ofrece como "menos expuestos"
cuando no hay ninguno apto cerca, diciendo claramente que no cumplen el criterio.

Ojo: no son puntos de evacuación oficiales. OpenStreetMap casi no tiene puntos oficiales en el
distrito, así que VIGÍA sugiere el espacio abierto apto más cercano y pide confirmarlo con la
municipalidad. Tampoco se revisa si para llegar hay que cruzar una quebrada o el río.

Correr desde la raíz del repo, después de scripts/ee_modelo_riesgo.py:
    uv run python scripts/ee_espacios.py
"""
import json
import os
from collections import Counter

import ee

from ee_modelo_riesgo import CORTES, DATA, ESCALA, imagen_riesgo, leer

RADIO_M = 100            # se mira el terreno en este radio alrededor del punto
MIN_DIST_QUEBRADA_M = 100


def main():
    ee.Initialize(project=os.getenv("EE_PROJECT"))
    metricas = json.loads((DATA / "modelo_metricas.json").read_text(encoding="utf-8"))
    aoi = ee.Geometry(leer("limite")["features"][0]["geometry"])
    img = imagen_riesgo(aoi, metricas["version_elegida"]["clave"]).select(
        ["riesgo", "inundable", "dist_quebrada", "altura_sobre_cauce"])

    lugares = []
    for capa, oficial in (("espacios_abiertos", False), ("refugios", True)):
        for f in (leer(capa) or {"features": []})["features"]:
            p = f["properties"]
            tipo = p.get("emergency") or p.get("leisure") or p.get("place") or p.get("amenity") or "espacio abierto"
            lugares.append({"type": "Feature", "geometry": f["geometry"], "properties": {
                "id": p.get("osm_id"), "nombre": p.get("nombre"), "tipo_osm": tipo,
                "punto_de_reunion_en_osm": oficial or p.get("emergency") == "assembly_point"}})
    # Un mismo lugar puede venir en las dos capas: se queda una sola vez
    unicos = {f["properties"]["id"]: f for f in lugares}
    lugares = sorted(unicos.values(), key=lambda f: str(f["properties"]["id"]))

    fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point(f["geometry"]["coordinates"]).buffer(RADIO_M),
                                          {"id": f["properties"]["id"]}) for f in lugares])
    reductor = ee.Reducer.mean().combine(ee.Reducer.max(), sharedInputs=True)
    leido = img.reduceRegions(collection=fc, reducer=reductor, scale=ESCALA, tileScale=4).getInfo()
    valores = {f["properties"]["id"]: f["properties"] for f in leido["features"]}

    for f in lugares:
        p, v = f["properties"], valores.get(f["properties"]["id"], {})
        riesgo, inundable, dist = v.get("riesgo_mean"), v.get("inundable_max"), v.get("dist_quebrada_mean")
        if riesgo is None or dist is None:
            p.update({"apto": False, "motivo": "fuera del área del modelo"})
            continue
        p["riesgo"] = round(riesgo * 100)                    # índice 0-100, promedio en 100 m a la redonda
        p["inundable"] = bool(inundable)                     # algún píxel inundable en ese radio
        p["dist_quebrada_m"] = round(dist)
        p["altura_sobre_cauce_m"] = round(v.get("altura_sobre_cauce_mean") or 0)
        motivos = ([f"riesgo {p['riesgo']}/100 alrededor"] if riesgo >= CORTES[0] else []) + \
                  (["terreno inundable cerca"] if inundable else []) + \
                  ([f"quebrada a {round(dist)} m"] if dist < MIN_DIST_QUEBRADA_M else [])
        p["apto"] = not motivos
        p["motivo"] = "riesgo bajo, no inundable y lejos de quebradas" if p["apto"] else "; ".join(motivos)

    salida = {"type": "FeatureCollection",
              "fuente": "Espacios abiertos y refugios de OpenStreetMap, evaluados con el modelo de riesgo de VIGÍA",
              "modelo_fecha": metricas["fecha"],
              "criterio": f"apto = riesgo promedio < {round(CORTES[0] * 100)}/100, sin píxeles inundables y sin quebradas "
                          f"a menos de {MIN_DIST_QUEBRADA_M} m, todo en {RADIO_M} m a la redonda",
              "aviso": "No son puntos de evacuación oficiales: confírmalos con la municipalidad o Defensa Civil.",
              "features": lugares}
    (DATA / "puntos_seguros.geojson").write_text(json.dumps(salida, ensure_ascii=False), encoding="utf-8")
    aptos = [f["properties"] for f in lugares if f["properties"]["apto"]]
    print(f"✔ data/puntos_seguros.geojson: {len(lugares)} lugares, {len(aptos)} aptos")
    print("   no aptos por:", dict(Counter(m.split(" ")[0] for f in lugares if not f["properties"]["apto"]
                                          for m in f["properties"]["motivo"].split("; "))))
    print("   aptos con nombre:", len([p for p in aptos if p["nombre"]]))
    fuera_del_agua = [f["properties"] for f in lugares if f["properties"].get("inundable") is False
                      and f["properties"]["dist_quebrada_m"] >= MIN_DIST_QUEBRADA_M]
    print(f"   no inundables y a ≥ {MIN_DIST_QUEBRADA_M} m de una quebrada (aunque el riesgo no sea bajo): {len(fuera_del_agua)}")


if __name__ == "__main__":
    main()

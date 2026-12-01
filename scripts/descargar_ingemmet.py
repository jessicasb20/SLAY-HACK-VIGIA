"""Descarga del INGEMMET (GEOCATMIN) los peligros geológicos mapeados en Lurigancho-Chosica.

Son los ejemplos de huaicos para entrenar el modelo de riesgo. Genera en data/ingemmet/:
    procesos.geojson        zonas de huaico, inundación, erosión y caída de rocas (polígonos, mapa de jun 2022)
    inventario.geojson      inventario de peligros geológicos (puntos)
    zonas_criticas.geojson  zonas críticas, con lo que está expuesto y la recomendación (puntos)

Ojo: son zonas mapeadas por el INGEMMET, no eventos con fecha. Sirven para aprender
qué terreno es propenso a huaicos, no para saber qué pasó en marzo de 2017 o de 2023.

Correr desde la raíz del repo (antes debe existir data/limite.geojson):
    uv run python scripts/descargar_ingemmet.py
"""
import json
import ssl
import time
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import httpx2
import truststore
from shapely.geometry import shape

DATA = Path(__file__).resolve().parent.parent / "data"
SALIDA = DATA / "ingemmet"
BASE = "https://geocatmin.ingemmet.gob.pe/arcgis/rest/services"
FUENTE = "INGEMMET, GEOCATMIN (https://geocatmin.ingemmet.gob.pe)"

# El servidor del INGEMMET no envía su certificado intermedio y Python lo rechaza.
# truststore usa los certificados de Windows, que sí lo completan (no se desactiva la verificación).
cliente = httpx2.Client(timeout=90, verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
                        headers={"User-Agent": "VIGIA-hackathon/0.1"})


def pedir(url: str, params: dict) -> dict:
    for intento in range(3):
        try:
            r = cliente.get(url, params=params)
            r.raise_for_status()
            datos = r.json()
        except (httpx2.HTTPError, json.JSONDecodeError) as e:  # servidor ocupado: reintentar
            print(f"  ...falló ({type(e).__name__}); reintentando")
            time.sleep(5)
            continue
        if "error" in datos:
            raise SystemExit(f"El INGEMMET rechazó la consulta a {url}: {datos['error']}")
        return datos
    raise SystemExit(f"El INGEMMET no respondió: {url}")


def descargar(servicio: str, capa: int, limite) -> tuple[list, dict]:
    """Devuelve los elementos de la capa que tocan el distrito y el significado de sus códigos."""
    url = f"{BASE}/{servicio}/MapServer/{capa}"
    meta = pedir(url, {"f": "json"})
    codigos = {c["name"]: {v["code"]: v["name"] for v in c["domain"]["codedValues"]}
               for c in meta["fields"] if (c.get("domain") or {}).get("codedValues")}
    oeste, sur, este, norte = limite.bounds
    feats = pedir(url + "/query", {
        "where": "1=1", "geometry": f"{oeste},{sur},{este},{norte}", "geometryType": "esriGeometryEnvelope",
        "inSR": 4326, "outSR": 4326, "spatialRel": "esriSpatialRelIntersects",
        "outFields": "*", "geometryPrecision": 6, "f": "geojson",
    })["features"]
    if len(feats) >= meta["maxRecordCount"]:  # el servidor corta la respuesta en ese número
        raise SystemExit(f"{meta['name']}: la respuesta llegó cortada ({len(feats)} elementos).")
    dentro = [f for f in feats if f.get("geometry") and shape(f["geometry"]).intersects(limite)]
    print(f"  {meta['name']}: {len(dentro)} dentro del distrito")
    return dentro, codigos


def texto(valor):
    """Quita espacios y saltos de línea sobrantes; lo vacío queda como None."""
    if valor is None:
        return None
    limpio = " / ".join(parte.strip() for parte in str(valor).splitlines() if parte.strip())
    return limpio or None


def fecha(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date().isoformat() if ms else None


def procesos(limite) -> list:
    feats, _ = descargar("SERV_PELIGROS_GEOLOGICOS", 7, limite)
    return [{"type": "Feature", "geometry": f["geometry"], "properties": {
        "id": f["properties"]["OBJECTID"],
        "tipo": texto(f["properties"]["PELIGRO_ES"]),       # Flujo de detritos = huaico
        "grupo": texto(f["properties"]["PELIGRO"]),
        "estado": texto(f["properties"]["EAM"]),            # Activo, Inactivo-latente...
        "grado": texto(f["properties"]["GPELIGRO"]),        # Medio, Alto, Muy alto
        "metodo": texto(f["properties"]["FUENTE"]),
        "mapa": texto(f["properties"]["TITULO"]),
        "fecha_mapa": texto(f["properties"]["FECHA_EVAL"]),
    }} for f in feats]


def inventario(limite) -> list:
    salida = []
    for capa in (0, 1):  # 0: movimientos en masa; 1: erosión e inundación
        feats, codigos = descargar("SERV_PELIGROS_GEOLOGICOS", capa, limite)
        for f in feats:
            p = f["properties"]
            tipo = codigos.get("NOM_PELIGRO", {}).get(p["NOM_PELIGRO"]) or codigos.get("TIP_PELIGRO", {}).get(p["TIP_PELIGRO"])
            salida.append({"type": "Feature", "geometry": f["geometry"], "properties": {
                "id": p["COD_INV"],
                "tipo": tipo,                               # Flujo de detritos = huaico
                "grupo": codigos.get("COD_PELIGRO", {}).get(p["COD_PELIGRO"]),
                "nombre": texto(p["DENOMINACION"]),
                "sector": texto(p["NM_SECTOR"]),
                "fecha_registro": fecha(p["FECHA"]),        # cuándo se registró, no cuándo ocurrió
                "estudio": texto(p["TIESTU_ANO"]),
                "medidas": texto(p["DES_MEADOP"]),
            }})
    return salida


def zonas_criticas(limite) -> list:
    feats, _ = descargar("SERV_PERU_ALERTA", 1, limite)
    return [{"type": "Feature", "geometry": f["geometry"], "properties": {
        "id": f["properties"]["CODIGO"],
        "tipo": texto(f["properties"]["PELIGROS_G"]),
        "paraje": texto(f["properties"]["PARAJE"]),
        "expuesto": texto(f["properties"]["ELEMENTO"]),
        "recomendacion": texto(f["properties"]["RECOMEND"]),
        "informe": texto(f["properties"]["BOLETIN"]),
        "url_informe": texto(f["properties"]["URL_BOLETIN"]),
        "anio": texto(f["properties"]["ANIO"]),
    }} for f in feats]


def guardar(nombre: str, feats: list):
    feats = sorted(feats, key=lambda f: str(f["properties"]["id"]))  # mismo orden en las dos PCs
    fc = {"type": "FeatureCollection", "fuente": FUENTE, "descargado": date.today().isoformat(), "features": feats}
    ruta = SALIDA / f"{nombre}.geojson"
    ruta.write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
    print(f"  ✔ {ruta.relative_to(DATA.parent)}: {len(feats)} elementos")
    for tipo, n in Counter(f["properties"]["tipo"] for f in feats).most_common(6):
        print(f"      {n:4}  {tipo}")


if __name__ == "__main__":
    ruta_limite = DATA / "limite.geojson"
    if not ruta_limite.exists():
        raise SystemExit("Falta data/limite.geojson. Corre antes: uv run python scripts/descargar_osm.py")
    distrito = shape(json.loads(ruta_limite.read_text(encoding="utf-8"))["features"][0]["geometry"])
    SALIDA.mkdir(exist_ok=True)
    for nombre, funcion in [("procesos", procesos), ("inventario", inventario), ("zonas_criticas", zonas_criticas)]:
        print(f"Descargando {nombre}...")
        guardar(nombre, funcion(distrito))
        time.sleep(2)  # ser amables con el servidor público
    print("Listo. Los huaicos son los elementos con tipo 'Flujo de detritos'.")

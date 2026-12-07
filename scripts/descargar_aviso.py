"""Baja el aviso de hoy del SENAMHI ante posible activación de quebradas y lo guarda en data/senamhi/aviso_hoy.json.

    uv run python scripts/descargar_aviso.py

El SENAMHI publica el aviso cada día (cerca del mediodía) como polígonos con su nivel ("Nivel 2", "Nivel 3",
"Nivel 4") en su servidor de mapas. Este script pide los polígonos que caen cerca del distrito y anota:
  - qué parte de Lurigancho-Chosica cubren y qué sectores tocan,
  - qué distritos vecinos tienen aviso (Santa Eulalia y Ricardo Palma están aguas arriba, sobre el Rímac).

Ojo con los bordes: los polígonos siguen los límites de distrito del SENAMHI, que no calzan exactos con el
límite de OpenStreetMap que usa VIGÍA. Un aviso para un distrito vecino suele dejar tiras delgadas dentro de
Lurigancho-Chosica. Por eso el aviso solo cuenta como "cubre el distrito" si tapa al menos MIN_PCT_DISTRITO;
por debajo de eso se guarda como aviso en el borde y no cambia el nivel de alerta. PROVISIONAL: ese mínimo lo
elegimos nosotros.

El servidor del SENAMHI a veces no responde: el script reintenta y, si no lo logra, NO toca el archivo.
"""
import json
import ssl
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx2
import truststore
from shapely.geometry import shape
from shapely.ops import unary_union

DATA = Path(__file__).resolve().parent.parent / "data"
SALIDA = DATA / "senamhi" / "aviso_hoy.json"
SERVIDOR = "https://idesep.senamhi.gob.pe/geoserver/g_acti_quebrada/ows"
CAPA = "g_acti_quebrada:view_av_activ_qdra"
PAGINA = "https://www.senamhi.gob.pe/mapas/mapa-quebradas/index.php"
FUENTE = "SENAMHI - Aviso de corto plazo ante posible activación de quebradas"

MIN_PCT_DISTRITO = 1.0   # PROVISIONAL: por debajo de este % del distrito, el aviso se considera "en el borde"
MIN_KM2_VECINO = 1.0     # los distritos vecinos se anotan si su zona con aviso mide al menos esto
INTENTOS = 4
LIMA = timezone(timedelta(hours=-5))
# Grados a km² a la latitud del distrito (aproximación plana, suficiente para porcentajes)
KM2_POR_GRADO2 = 111.32 * 0.9784 * 110.574


def pedir(cliente, params):
    """Pide al servidor con reintentos. Devuelve la lista de polígonos o lanza SystemExit sin tocar nada."""
    for intento in range(INTENTOS):
        try:
            r = cliente.get(SERVIDOR, params=params)
            if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
                return r.json()["features"]
            motivo = f"respuesta {r.status_code} ({r.headers.get('content-type')})"
        except httpx2.TransportError as e:
            motivo = type(e).__name__
        print(f"  intento {intento + 1} de {INTENTOS}: {motivo}")
        time.sleep(5)
    raise SystemExit(f"El servidor del SENAMHI no respondió. No se cambió {SALIDA.name}. Revisa a mano: {PAGINA}")


def numero(nivel: str) -> int:
    """'Nivel 3' -> 3"""
    return int("".join(c for c in str(nivel) if c.isdigit()) or 0)


def main():
    limite = json.loads((DATA / "limite.geojson").read_text(encoding="utf-8"))
    distrito = unary_union([shape(f["geometry"]) for f in limite["features"]])
    sectores = [(f["properties"]["nombre"], shape(f["geometry"]))
                for f in json.loads((DATA / "sectores.geojson").read_text(encoding="utf-8"))["features"]]
    oeste, sur, este, norte = distrito.bounds

    cliente = httpx2.Client(timeout=60, verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    base = {"service": "WFS", "version": "1.0.0", "request": "GetFeature", "typeName": CAPA,
            "outputFormat": "application/json"}
    print("Pidiendo el aviso de hoy al SENAMHI...")
    zonas = pedir(cliente, {**base, "BBOX": f"{oeste},{sur},{este},{norte}"})
    # Para saber de qué día es el aviso aunque no haya zonas cerca del distrito
    muestra = zonas or pedir(cliente, {**base, "maxFeatures": 1})
    fecha_aviso = str(muestra[0]["properties"]["fecha"]).rstrip("Z") if muestra else None

    dentro, vecinos = [], {}
    for f in zonas:
        p, g = f["properties"], shape(f["geometry"]).buffer(0)
        parte = g.intersection(distrito)
        if p["nombdist"] == "LURIGANCHO" and parte.area > 0:
            dentro.append({"nivel": p["nivel"], "km2": round(parte.area * KM2_POR_GRADO2, 2), "geom": parte,
                           "descripcion": p.get("descripcion"), "recomendacion": p.get("recomendacion")})
        elif p["nombdist"] != "LURIGANCHO" and g.area * KM2_POR_GRADO2 >= MIN_KM2_VECINO:
            clave = (p["nombdist"].title(), p["nombprov"].title())
            vecinos[clave] = max(vecinos.get(clave, "Nivel 0"), p["nivel"], key=numero)

    cubierto = unary_union([z["geom"] for z in dentro]) if dentro else None
    pct = round(100 * cubierto.area / distrito.area, 1) if dentro else 0.0
    cubre = pct >= MIN_PCT_DISTRITO
    mayor = max(dentro, key=lambda z: numero(z["nivel"]), default=None)
    toca = sorted(nombre for nombre, g in sectores if dentro and g.intersects(cubierto))
    lista_vecinos = [{"distrito": d, "provincia": pr, "nivel": n} for (d, pr), n in sorted(vecinos.items())]

    ahora = datetime.now(LIMA)
    if cubre:
        nota = (f"El aviso del {fecha_aviso} cubre el {pct} % de Lurigancho-Chosica ({mayor['nivel']} como máximo).")
    elif dentro:
        nota = (f"El aviso del {fecha_aviso} solo toca el borde de Lurigancho-Chosica ({pct} % del distrito, "
                f"{mayor['nivel']}), junto a: {', '.join(toca) or 'ningún sector'}. No se cuenta como aviso para el "
                f"distrito (mínimo {MIN_PCT_DISTRITO} %, valor provisional).")
    else:
        nota = f"El aviso del {fecha_aviso} no incluye ninguna zona de Lurigancho-Chosica."
    if lista_vecinos:
        nota += " Distritos vecinos con aviso: " + ", ".join(f"{v['distrito']} ({v['nivel']})" for v in lista_vecinos) + "."

    aviso = {
        "vigente": cubre, "cubre_lurigancho": cubre,
        "fecha_consulta": ahora.isoformat(timespec="minutes"), "fecha_aviso": fecha_aviso,
        "nivel": mayor["nivel"] if cubre else None,
        "inicio": fecha_aviso if cubre else None, "fin": None,   # el servidor solo da el día del aviso, no la hora de fin
        "pct_distrito": pct, "minimo_pct_para_contar": MIN_PCT_DISTRITO,
        "nivel_en_el_borde": mayor["nivel"] if dentro and not cubre else None,
        "sectores_que_toca": toca,
        "distritos_vecinos": lista_vecinos,
        "descripcion": mayor["descripcion"] if mayor else None,
        "recomendacion": mayor["recomendacion"] if mayor else None,
        "fuente": FUENTE, "url": PAGINA, "servicio": f"{SERVIDOR} (capa {CAPA})",
        "archivo": None, "nota": nota,
    }
    SALIDA.write_text(json.dumps(aviso, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(nota)
    print(f"✔ {SALIDA.relative_to(DATA.parent)} (consulta: {aviso['fecha_consulta']})")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # la consola de Windows no siempre muestra tildes ni "✔"
    main()

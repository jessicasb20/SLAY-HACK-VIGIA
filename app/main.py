"""Servidor local de VIGÍA: sirve la web y los datos de data/.

Correr desde la raíz del repo:
    uv run uvicorn app.main:app --reload
y abrir http://127.0.0.1:8000
"""
import json
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from app import herramientas

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
WEB = RAIZ / "web"

load_dotenv(RAIZ / ".env")

app = FastAPI(title="VIGÍA", version="0.1.0")

# Solo estas capas se pueden pedir desde la web (evita leer archivos arbitrarios).
CAPAS = {nombre: f"{nombre}.geojson" for nombre in
         ["limite", "sectores", "barrios", "colegios", "salud", "refugios",
          "espacios_abiertos", "entrenamiento", "quebradas"]}
CAPAS |= {"ingemmet_inventario": "ingemmet/inventario.geojson",
          "ingemmet_zonas": "ingemmet/procesos.geojson"}


def leer_geojson(nombre: str) -> dict:
    ruta = DATA / CAPAS.get(nombre, f"{nombre}.geojson")
    if not ruta.exists():
        return {"type": "FeatureCollection", "features": []}
    return json.loads(ruta.read_text(encoding="utf-8"))


@app.get("/")
def inicio():
    return FileResponse(WEB / "index.html")


@app.get("/api/salud")
def salud():
    return {"ok": True, "capas": sorted(p.stem for p in DATA.glob("*.geojson"))}


@app.get("/api/capas/{nombre}")
def capa(nombre: str):
    if nombre not in CAPAS:
        raise HTTPException(404, "Capa no disponible")
    return JSONResponse(leer_geojson(nombre))


RIESGO_EXPLICACION = herramientas.RIESGO_EXPLICACION


# Herramientas del asistente (app/herramientas.py). "ubicacion" es un nombre de sector o lugar,
# un id de sector o "latitud, longitud". Ejemplo: /api/alerta?ubicacion=Pedregal Alto

@app.get("/api/riesgo")
def riesgo(ubicacion: str):
    return herramientas.riesgo_sector(ubicacion)


def fecha_simulada(modo: str, fecha: str) -> str:
    """Modo Repetición: ?modo=repeticion_2023&fecha=2023-03-13 (sin fecha se usa el día inicial)."""
    if modo and modo != "repeticion_2023":
        raise HTTPException(400, "Modo desconocido. El único es repeticion_2023.")
    return fecha or (herramientas.REPETICION_FECHA_INICIAL if modo else "")


@app.get("/api/repeticion")
def repeticion():
    """Días de marzo de 2023 que se pueden repetir, con el aviso, la lluvia y si hubo huaicos."""
    return herramientas.repeticion()


@app.get("/api/aviso_vigente")
def aviso_vigente(modo: str = "", fecha: str = ""):
    return herramientas.aviso_vigente(fecha=fecha_simulada(modo, fecha))


@app.get("/api/pronostico")
def pronostico(ubicacion: str = "", modo: str = "", fecha: str = ""):
    return herramientas.pronostico_lluvia(ubicacion, fecha_simulada(modo, fecha))


@app.get("/api/punto_seguro")
def punto_seguro(ubicacion: str):
    return herramientas.punto_seguro(ubicacion)


@app.get("/api/que_hacer")
def que_hacer(nivel: str = "normal", peligro: str = "huaico"):
    return herramientas.que_hacer(nivel, peligro)


@app.get("/api/alerta")
def alerta(ubicacion: str, modo: str = "", fecha: str = ""):
    return herramientas.alerta(ubicacion, fecha_simulada(modo, fecha))


@app.get("/api/aguas_abajo")
def aguas_abajo(ubicacion: str, recorrido: bool = False):
    """ubicacion = "latitud, longitud" o el nombre de una quebrada. Con recorrido=true trae la línea para el mapa."""
    return herramientas.aguas_abajo(ubicacion, con_recorrido=recorrido)


@app.get("/api/sectores")
def sectores():
    """Lista lateral: nombre del sector, lo que hay dentro y su riesgo según el modelo."""
    fc = leer_geojson("sectores")
    filas = []
    for f in fc["features"]:
        p = f.get("properties", {})
        r = p.get("riesgo")  # en el GeoJSON va de 0 a 1; aquí se da como índice de 0 a 100
        filas.append({
            "id": p.get("id"),
            "nombre": p.get("nombre"),
            "colegios": p.get("colegios", 0),
            "salud": p.get("salud", 0),
            "poblacion": p.get("poblacion"),
            "riesgo": None if r is None else round(r * 100),
            "nivel": p.get("nivel"),
            "peligro_principal": p.get("peligro_principal"),
            "pct_inundable": p.get("pct_inundable"),
            "factores": p.get("factores", []),
            "riesgo_sin_zona_construida": p.get("riesgo_sin_zona_construida", False),
            "riesgo_explicacion": RIESGO_EXPLICACION,
        })
    return sorted(filas, key=lambda r: (r["nombre"] or ""))


@app.get("/api/modelo")
def modelo():
    """Métricas, importancia de variables y limitaciones del modelo (página "Cómo funciona la IA")."""
    ruta = DATA / "modelo_metricas.json"
    if not ruta.exists():
        raise HTTPException(404, "Modelo aún no entrenado: corre scripts/ee_modelo_riesgo.py")
    return json.loads(ruta.read_text(encoding="utf-8"))


@app.get("/api/riesgo.png")
def riesgo_png():
    """Mapa de probabilidad del modelo (sus límites están en /api/modelo → png.limites)."""
    ruta = DATA / "riesgo.png"
    if not ruta.exists():
        raise HTTPException(404, "Falta data/riesgo.png")
    return FileResponse(ruta, media_type="image/png")


@app.get("/api/cambios")
def cambios():
    """Imágenes de satélite de antes y después de 2017 y 2023: fechas, esquinas y límites (scripts/ee_cambios.py)."""
    ruta = DATA / "cambios.json"
    if not ruta.exists():
        raise HTTPException(404, "Faltan las imágenes de satélite: corre scripts/ee_cambios.py")
    return json.loads(ruta.read_text(encoding="utf-8"))


@app.get("/api/cambios/{archivo}")
def cambios_imagen(archivo: str):
    """Una de las imágenes listadas en data/cambios.json (solo esas: evita leer archivos arbitrarios)."""
    ruta = DATA / "cambios.json"
    capas = json.loads(ruta.read_text(encoding="utf-8"))["capas"] if ruta.exists() else {}
    permitidos = {Path(c["archivo"]).name for c in capas.values()}
    if archivo not in permitidos or not (DATA / "cambios" / archivo).exists():
        raise HTTPException(404, "Imagen no disponible")
    return FileResponse(DATA / "cambios" / archivo)


@app.get("/api/aviso")
def aviso():
    """Aviso del SENAMHI guardado a mano en data/senamhi/aviso_hoy.json."""
    ruta = DATA / "senamhi" / "aviso_hoy.json"
    if not ruta.exists():
        return {"vigente": False, "nota": "Sin aviso guardado"}
    return json.loads(ruta.read_text(encoding="utf-8"))

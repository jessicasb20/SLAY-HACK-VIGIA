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

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
WEB = RAIZ / "web"

load_dotenv(RAIZ / ".env")

app = FastAPI(title="VIGÍA", version="0.1.0")

# Solo estas capas se pueden pedir desde la web (evita leer archivos arbitrarios).
CAPAS = {nombre: f"{nombre}.geojson" for nombre in
         ["limite", "sectores", "barrios", "colegios", "salud", "refugios",
          "espacios_abiertos", "entrenamiento"]}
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


@app.get("/api/sectores")
def sectores():
    """Lista lateral: nombre del sector y lo que hay dentro."""
    fc = leer_geojson("sectores")
    filas = []
    for f in fc["features"]:
        p = f.get("properties", {})
        filas.append({
            "id": p.get("id"),
            "nombre": p.get("nombre"),
            "colegios": p.get("colegios", 0),
            "salud": p.get("salud", 0),
            "poblacion": p.get("poblacion"),
            "riesgo": p.get("riesgo"),  # lo llenará el modelo el día 3
        })
    return sorted(filas, key=lambda r: (r["nombre"] or ""))


@app.get("/api/aviso")
def aviso():
    """Aviso del SENAMHI guardado a mano en data/senamhi/aviso_hoy.json."""
    ruta = DATA / "senamhi" / "aviso_hoy.json"
    if not ruta.exists():
        return {"vigente": False, "nota": "Sin aviso guardado"}
    return json.loads(ruta.read_text(encoding="utf-8"))

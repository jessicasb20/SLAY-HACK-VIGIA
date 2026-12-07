"""Servidor local de VIGÍA: sirve la web y los datos de data/.

Correr desde la raíz del repo:
    uv run uvicorn app.main:app --reload
y abrir http://127.0.0.1:8000
"""
import json
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app import actualizar, asistente, db, herramientas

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
    actualizar.en_segundo_plano()   # si el aviso o la lluvia están viejos, se bajan mientras carga la página
    return FileResponse(WEB / "index.html")


@app.get("/api/datos")
def datos():
    """Qué tan viejos están el aviso del SENAMHI y el pronóstico, y si se están bajando ahora mismo.

    La web lo consulta al abrir: si "actualizando" es true, espera y vuelve a pedir el aviso y la alerta.
    """
    arranco = actualizar.en_segundo_plano()
    return {"actualizando": arranco or actualizar.ocupado(),
            "horas_de_antiguedad": {dato: (None if (horas := actualizar.horas_de_antiguedad(dato)) is None else round(horas, 1))
                                    for dato in actualizar.DATOS},
            "pendientes": actualizar.pendientes()}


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


class Mensaje(BaseModel):
    rol: Literal["usuario", "asistente"]
    texto: str = Field(max_length=4000)


class Chat(BaseModel):
    mensajes: list[Mensaje] = Field(min_length=1, max_length=40)
    modo: str = ""
    fecha: str = ""


# Límite sencillo por dirección IP para que nadie agote la cuota gratuita de Gemini.
# Ojo al publicar la web: detrás de un proxy hay que correr uvicorn con --proxy-headers para ver la IP real.
CHAT_MAX_POR_MINUTO = 12
_pedidos_chat = defaultdict(deque)   # ip -> horas (time.time()) de sus últimos pedidos


@app.post("/api/chat")
def chat(datos: Chat, request: Request):
    """Asistente VIGÍA. Recibe la conversación ([{rol: "usuario" | "asistente", texto}]) y responde al último mensaje.

    Devuelve el texto, las fuentes con la hora de cada dato, las herramientas usadas y qué dibujar en el mapa.
    Con modo=repeticion_2023 (y fecha opcional) responde como en ese día de marzo de 2023.
    """
    ip = request.client.host if request.client else "?"
    ahora, pedidos = time.time(), _pedidos_chat[ip]
    while pedidos and pedidos[0] < ahora - 60:
        pedidos.popleft()
    if len(pedidos) >= CHAT_MAX_POR_MINUTO:
        raise HTTPException(429, "Demasiadas preguntas seguidas. Espera un minuto y vuelve a intentar.")
    pedidos.append(ahora)
    return asistente.responder([m.model_dump() for m in datos.mensajes], fecha_simulada(datos.modo, datos.fecha))


# Privacidad: el punto de un reporte se publica redondeado a 3 decimales (unos 100 m), nunca exacto,
# y nunca sale el chat de quien lo mandó.
DECIMALES_PUNTO = 3


def _punto_publico(fila: dict) -> dict:
    if fila.get("lat") is None or fila.get("lon") is None:
        return {"lat": None, "lon": None}
    return {"lat": round(fila["lat"], DECIMALES_PUNTO), "lon": round(fila["lon"], DECIMALES_PUNTO)}


@app.get("/api/reportes")
def reportes(horas: float = 24, modo: str = "", fecha: str = ""):
    """Reportes con foto de los vecinos (huaico o inundación) de las últimas horas. Todos son "no verificado"."""
    fecha = fecha_simulada(modo, fecha)
    filas = db.reportes_recientes(min(max(horas, 1), 24 * 7), fecha)
    return {
        "reportes": [{"id": r["id"], "hora": r["creado"], "tipo": r["tipo"], "gravedad": r["gravedad"],
                      "confianza": r["confianza"], "descripcion": r["descripcion"], "sector": r["sector"],
                      "quebrada": r["quebrada"], "sectores_aguas_abajo": r["sectores_abajo"],
                      "aviso": r["nivel"], "motivo": r["motivo"],
                      "estado": "no verificado", **_punto_publico(r)} for r in filas],
        "nota": "Fotos enviadas por vecinos por Telegram y clasificadas automáticamente con IA (Gemini). Ninguna "
                "está verificada. El punto se muestra aproximado (unos 100 m) para cuidar a quien reportó.",
        "repeticion": bool(fecha), "fecha_simulada": fecha or None, "aviso_legal": herramientas.AVISO_LEGAL,
    }


@app.get("/api/reportes/{reporte_id}/recorrido")
def recorrido_de_reporte(reporte_id: int):
    """Por dónde sigue el cauce aguas abajo de un reporte, para dibujarlo en el mapa.

    Se calcula con el punto exacto (redondeado podría caer en otro cauce), pero el punto que se devuelve es
    el aproximado. La línea empieza en el cauce, a la altura del reporte, no donde estaba la persona.
    """
    fila = db.reporte(reporte_id)
    if not fila or fila["estado"] != "aceptado" or fila["lat"] is None:
        raise HTTPException(404, "Reporte no disponible")
    r = herramientas.aguas_abajo(f"{fila['lat']}, {fila['lon']}", con_recorrido=True)
    if r.get("punto"):
        r["punto"] = {**_punto_publico(fila), "sector": r["punto"].get("sector")}
    return r


@app.get("/api/alertas")
def alertas(horas: float = 48, modo: str = "", fecha: str = ""):
    """Línea de tiempo de los avisos que VIGÍA envió a los suscriptores (por reportes o porque subió el nivel)."""
    fecha = fecha_simulada(modo, fecha)
    filas = db.alertas_recientes(min(max(horas, 1), 24 * 7), fecha)
    return {
        "alertas": [{"id": a["id"], "hora": a["creado"], "origen": a["origen"], "nivel": a["nivel"],
                     "quebrada": a["quebrada"], "sectores": a["sectores"], "motivo": a["motivo"],
                     "suscriptores_avisados": a["enviados"] if a["enviados"] is not None else a["destinatarios"],
                     "reporte": ({"id": a["reporte_id"], "tipo": a["tipo"], "gravedad": a["gravedad"],
                                  "descripcion": a["descripcion"], **_punto_publico(a)} if a["reporte_id"] else None)}
                    for a in filas],
        "reglas": "Aviso de vecino: un reporte de huaico o inundación con gravedad media o alta. Alerta comunitaria: "
                  "dos reportes de personas distintas en la misma quebrada en 30 minutos, o un reporte con aviso del "
                  "SENAMHI vigente. Ningún aviso está confirmado por una autoridad.",
        "repeticion": bool(fecha), "fecha_simulada": fecha or None, "aviso_legal": herramientas.AVISO_LEGAL,
    }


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
    """Aviso del SENAMHI tal como lo guardó scripts/descargar_aviso.py en data/senamhi/aviso_hoy.json."""
    ruta = DATA / "senamhi" / "aviso_hoy.json"
    if not ruta.exists():
        return {"vigente": False, "nota": "Sin aviso guardado"}
    # Además de lo que dice el SENAMHI, la regla de VIGÍA: el aviso sube la alerta desde el Nivel 3
    return {**json.loads(ruta.read_text(encoding="utf-8")),
            "sube_la_alerta": herramientas.aviso_vigente().get("sube_la_alerta"),
            "nivel_minimo_para_alerta": herramientas.AVISO_NIVEL_MINIMO}

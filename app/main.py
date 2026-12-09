"""Servidor local de VIGÍA: sirve la web y los datos de data/.

Correr desde la raíz del repo:
    uv run uvicorn app.main:app --reload
y abrir http://127.0.0.1:8000
"""
import io
import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

import segno
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import actualizar, asistente, avisos, db, herramientas, reportes_web, telegram

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
WEB = RAIZ / "web"

load_dotenv(RAIZ / ".env")

app = FastAPI(title="VIGÍA", version="0.1.0")
# Los archivos de la web que no son la página principal (comun.js, reportar.js...) se piden como /static/nombre
app.mount("/static", StaticFiles(directory=WEB), name="static")
# Reportar con foto desde la web (POST /api/reportar, con sesión de Google): está en app/reportes_web.py
app.include_router(reportes_web.router)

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


@app.get("/como-funciona")
@app.get("/how-it-works")
def como_funciona():
    """Página "Cómo funciona la IA": qué hace cada parte, qué tan bien funciona, sus límites y los créditos."""
    return FileResponse(WEB / "como-funciona.html")


@app.get("/api/config")
def config():
    """Lo que la web necesita saber de la instalación. Nada de esto es secreto.

    google_client_id: identificador público para "Iniciar sesión con Google" (None = sin configurar).
    telegram_bot: usuario del bot, para el enlace y el código QR (None = no hay token o Telegram no respondió).
    """
    bot = telegram.nombre_del_bot()
    cliente = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()
    return {"google_client_id": cliente if cliente and not cliente.startswith("pega_") else None,
            "telegram_bot": bot, "telegram_enlace": f"https://t.me/{bot}" if bot else None}


@app.get("/api/telegram/qr.svg")
def telegram_qr(sector: str = ""):
    """Código QR que abre el bot de Telegram. Con ?sector=S012 abre el bot y suscribe a ese sector."""
    bot = telegram.nombre_del_bot()
    if not bot:
        raise HTTPException(404, "No se sabe el nombre del bot de Telegram.")
    enlace = f"https://t.me/{bot}"
    if sector:
        if not any(f["properties"].get("id") == sector for f in leer_geojson("sectores")["features"]):
            raise HTTPException(404, "Sector desconocido")
        enlace += f"?start=s_{sector}"
    imagen = io.BytesIO()
    segno.make(enlace, error="m").save(imagen, kind="svg", scale=8, border=2, dark="#06202b", light="#ffffff",
                                       xmldecl=False, nl=False)
    return Response(imagen.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "max-age=3600"})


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
        "nota": "Fotos enviadas por vecinos por Telegram o desde la web y clasificadas automáticamente con IA (Gemini). "
                "Ninguna está verificada. El punto se muestra aproximado (unos 100 m) para cuidar a quien reportó.",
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


@app.get("/api/resumen")
def resumen(modo: str = "", fecha: str = ""):
    """Cómo está hoy todo el distrito: si hay detonante, cuántos sectores y personas hay en cada nivel de alerta.

    El detonante (aviso del SENAMHI o lluvia pronosticada) es el mismo para todo el distrito; lo que cambia de un
    sector a otro es el riesgo del terreno. Con fecha o modo responde como en ese día de marzo de 2023.
    """
    fecha = fecha_simulada(modo, fecha)
    sectores_ = [f["properties"] for f in leer_geojson("sectores")["features"] if f["properties"].get("nivel")]
    a = herramientas.alerta(sectores_[0]["id"], fecha) if sectores_ else {}
    if not a.get("encontrado") or "nivel_alerta" not in a:
        return {"hay_dato": False, "mensaje": a.get("mensaje") or "Faltan los datos de sectores.",
                "aviso_legal": herramientas.AVISO_LEGAL}
    por_nivel = {n: {"sectores": 0, "personas": 0} for n in herramientas.NIVELES_ALERTA}
    por_riesgo = {n: {"sectores": 0, "personas": 0} for n in herramientas.NIVEL_ALERTA_POR_RIESGO}
    for p in sectores_:
        nivel = herramientas.NIVEL_ALERTA_POR_RIESGO[p["nivel"]] if a["hay_detonante"] else "normal"
        for cuenta in (por_nivel[nivel], por_riesgo[p["nivel"]]):
            cuenta["sectores"] += 1
            cuenta["personas"] += p.get("poblacion") or 0
    aviso_, lluvia = a["aviso"], a["lluvia"]
    return {
        "hay_dato": True, "hay_detonante": a["hay_detonante"], "razones": a["razones"],
        "datos_que_faltan": a["datos_que_faltan"],
        "sectores": len(sectores_), "personas": sum(p.get("poblacion") or 0 for p in sectores_),
        "por_nivel_de_alerta": por_nivel, "por_riesgo_del_terreno": por_riesgo,
        "aviso": {k: aviso_.get(k) for k in ("hay_dato", "vigente_en_lurigancho", "sube_la_alerta", "nivel",
                                             "desactualizado", "hora_dato", "fuente", "url")},
        "lluvia": {k: lluvia.get(k) for k in ("hay_dato", "mm_distrito_maximo", "umbral_mm", "supera_umbral",
                                              "desactualizado", "horas", "hora_dato", "fuente")},
        "hubo_huaicos_en_el_distrito": a.get("hubo_huaicos_en_el_distrito"),
        "reportes_48_h": len(db.reportes_recientes(48, fecha)), "avisos_48_h": len(db.alertas_recientes(48, fecha)),
        "nota": "\"Normal\" no significa sin riesgo: es el riesgo del terreno sin lluvia ni aviso que lo active.",
        "repeticion": bool(fecha), "fecha_simulada": fecha or None, "aviso_legal": herramientas.AVISO_LEGAL,
    }


@app.get("/api/reglas")
def reglas():
    """Los números con los que VIGÍA decide, tal como están en el código (para mostrarlos sin copiarlos a mano).

    Todos los eligió el equipo; ninguno está calibrado con eventos pasados.
    """
    umbrales = json.loads(ruta.read_text(encoding="utf-8")) if (ruta := DATA / "umbral_lluvia.json").exists() else {}
    return {
        "lluvia": {"umbral_mm": herramientas.UMBRAL_LLUVIA_MM, "horas": 48,
                   "pct_dias_sobre_umbral": (umbrales.get("pct_dias_sobre_umbral") or {}).get(str(herramientas.UMBRAL_LLUVIA_MM)),
                   "dias_medidos": umbrales.get("dias_en_total")},
        "aviso_senamhi": {"nivel_minimo": herramientas.AVISO_NIVEL_MINIMO, "horas_valido": herramientas.AVISO_HORAS_VALIDO},
        "repeticion": {"nivel_minimo": herramientas.REPETICION_NIVEL_MINIMO},
        "niveles_de_alerta": herramientas.NIVELES_ALERTA, "nivel_de_alerta_por_riesgo": herramientas.NIVEL_ALERTA_POR_RIESGO,
        "reportes": {"max_por_persona_por_hora": avisos.MAX_REPORTES_POR_HORA,
                     "minutos_segundo_reporte": avisos.MINUTOS_SEGUNDO_REPORTE,
                     "minutos_sin_repetir": avisos.MINUTOS_SIN_REPETIR,
                     "gravedades_que_avisan": list(avisos.GRAVEDADES_QUE_AVISAN),
                     "max_dist_a_cauce_m": herramientas.MAX_DIST_REPORTE_M,
                     "horas_visibles": herramientas.HORAS_REPORTES, "niveles": avisos.NIVELES},
        "asistente": {"max_rondas_de_herramientas": asistente.MAX_RONDAS, "mensajes_que_se_envian": asistente.MAX_MENSAJES,
                      "preguntas_por_minuto": CHAT_MAX_POR_MINUTO, "herramientas": sorted(asistente.FUNCIONES)},
        "punto_seguro": {"max_dist_m": herramientas.MAX_DIST_PUNTO_M, "min_dist_a_quebrada_m": herramientas.MIN_DIST_QUEBRADA_M},
        "nota": "Valores elegidos por el equipo, sin calibrar con eventos pasados.",
    }


@app.get("/api/asistente_pruebas")
def asistente_pruebas():
    """Resultado de la última corrida de las 30 preguntas de prueba (scripts/probar_asistente.py, con Gemini de verdad)."""
    ruta = DATA / "asistente_pruebas.json"
    if not ruta.exists():
        return {"hay_dato": False, "mensaje": "Todavía no se corrieron las preguntas de prueba."}
    return {"hay_dato": True, **json.loads(ruta.read_text(encoding="utf-8"))}


@app.get("/api/modelo")
def modelo():
    """Métricas, importancia de variables y limitaciones del modelo (página "Cómo funciona la IA")."""
    ruta = DATA / "modelo_metricas.json"
    if not ruta.exists():
        raise HTTPException(404, "Modelo aún no entrenado: corre scripts/ee_modelo_riesgo.py")
    return json.loads(ruta.read_text(encoding="utf-8"))


@app.get("/api/modelo/resumen")
def modelo_resumen():
    """Qué tan bien funciona el modelo de riesgo, en pocos números (el detalle completo está en /api/modelo).

    Todos los números salen de la validación espacial por bloques de 2 km, que es la exigente: el modelo se prueba
    en zonas del distrito que no vio al entrenar.
    """
    m, dificil = modelo(), modelo()["prueba_negativos_dificiles"]
    solo, con_regla = m["validacion_espacial"], m["validacion_espacial_con_inundacion"]
    return {
        "fecha": m["fecha"], "algoritmo": m["modelo"]["algoritmo"], "arboles": m["modelo"]["arboles"],
        "puntos_de_ejemplo": m["puntos"]["usados_en_modelo_final"], "bloque_km": solo["bloque_km"], "grupos": solo["grupos"],
        # Lo que se ve en el mapa es el modelo más la regla de inundación
        "en_el_mapa": {"auc": con_regla["promedio"]["auc"], "auc_desviacion": con_regla["desviacion"]["auc"],
                       "exhaustividad": con_regla["promedio"]["exhaustividad"], "precision": con_regla["promedio"]["precision"]},
        "modelo_solo": {"auc": solo["promedio"]["auc"], "auc_desviacion": solo["desviacion"]["auc"],
                        "exhaustividad": solo["promedio"]["exhaustividad"], "precision": solo["promedio"]["precision"]},
        "al_azar": {"auc": m["validacion_al_azar"]["promedio"]["auc"]},
        # La prueba difícil: lugares donde vive gente y el INGEMMET no mapeó peligro
        "donde_vive_gente": {"auc": dificil["auc"], "auc_desviacion": dificil["auc_desviacion"],
                             "modelo_solo_auc": dificil["modelo_solo"]["auc"],
                             "modelo_solo_auc_desviacion": dificil["modelo_solo"]["auc_desviacion"],
                             "pct_huaicos_ingemmet_marcados": dificil["pct_huaicos_ingemmet_marcados"],
                             "pct_inundaciones_ingemmet_marcadas": dificil["pct_inundaciones_ingemmet_marcadas"],
                             "pct_lugares_sin_peligro_mapeado_marcados": dificil["pct_dificiles_marcados_riesgo"],
                             "lugares_probados": dificil["n_negativos_dificiles"]},
        "importancia_variables": m["importancia_variables"], "niveles": m["niveles"]["por_nivel"],
        "cortes": m["niveles"]["cortes"],
        "que_mide": "Qué tan propenso es el terreno (dónde), no cuándo ocurrirá un huaico. El índice es relativo: "
                    "no es una probabilidad.",
        "limites": m["limites"],
    }


@app.get("/api/riesgo.png")
def riesgo_png():
    """Mapa del índice del modelo por píxel (sus límites están en /api/modelo → png.limites)."""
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

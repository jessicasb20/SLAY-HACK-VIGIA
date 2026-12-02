"""Herramientas de VIGÍA: funciones que responden solo con lo que hay en data/.

Las usan los endpoints de app/main.py y, desde el día 4, el asistente (Gemini las llama
como funciones). Ninguna inventa datos: si algo no está, devuelve "encontrado": False o
dice que el dato falta. Cada respuesta trae "fuente" y "hora_dato" para poder citarlas.

    riesgo_sector(ubicacion)      nivel de riesgo del sector y los factores que lo explican
    aviso_vigente(ubicacion)      aviso de activación de quebradas del SENAMHI
    pronostico_lluvia(ubicacion)  lluvia esperada en 48 horas (GFS)
    punto_seguro(ubicacion)       espacios abiertos aptos más cercanos
    que_hacer(nivel, peligro)     recomendaciones oficiales (texto fijo)
    alerta(ubicacion)             junta todo en un nivel de alerta de 4 escalones

"ubicacion" puede ser el nombre de un sector o lugar ("Pedregal Alto", "Quirio"),
el id de un sector ("S012") o coordenadas "latitud, longitud".
"""
import difflib
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from shapely.geometry import Point, shape

DATA = Path(__file__).resolve().parent.parent / "data"

# ----------------------------- parámetros ajustables -----------------------------
UMBRAL_LLUVIA_MM = 10        # PROVISIONAL: lluvia en 48 h desde la que se considera que hay detonante
MAX_PUNTOS_SEGUROS = 3
MAX_DIST_PUNTO_M = 2000      # no se sugieren puntos seguros más lejos que esto (en línea recta)
MIN_DIST_QUEBRADA_M = 100    # igual que en scripts/ee_espacios.py
NIVELES_ALERTA = ["normal", "atención", "alerta", "alerta alta"]
# ----------------------------------------------------------------------------------

AVISO_LEGAL = ("VIGÍA no reemplaza las alertas oficiales del SENAMHI, INDECI ni de la municipalidad. "
               "En una emergencia llama al 115 (Defensa Civil), 116 (Bomberos) o 105 (Policía).")
RIESGO_EXPLICACION = ("índice relativo de susceptibilidad del terreno (0-100), "
                      "no es la probabilidad de que ocurra un huaico")
FUENTE_MODELO = ("Modelo de riesgo de VIGÍA: Random Forest entrenado con zonas de huaico del INGEMMET y variables "
                 "del terreno, más una regla fija de inundación junto al Rímac y al Huaycoloro")
TIPOS_LUGAR = {"park": "parque", "pitch": "losa deportiva", "stadium": "estadio", "sports_centre": "complejo deportivo",
               "playground": "juegos infantiles", "square": "plaza", "assembly_point": "punto de reunión",
               "shelter": "refugio"}

RELLENO = {"vivo", "estoy", "en", "el", "la", "los", "las", "de", "del", "mi", "casa", "zona", "sector", "barrio",
           "por", "cerca", "a"}

_cache = {}


def _leer(nombre: str):
    """Lee un archivo JSON de data/ (se vuelve a leer solo si cambió). Devuelve None si no existe."""
    ruta = DATA / nombre
    if not ruta.exists():
        return None
    marca = ruta.stat().st_mtime
    if _cache.get(nombre, (None, None))[0] != marca:
        _cache[nombre] = (marca, json.loads(ruta.read_text(encoding="utf-8")))
    return _cache[nombre][1]


def _normalizar(texto: str) -> str:
    """minúsculas, sin tildes ni signos: 'Ñaña, Chosica' -> 'nana chosica'"""
    sin_tildes = unicodedata.normalize("NFD", str(texto).lower())
    sin_tildes = "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", sin_tildes).split())


def _metros(lon1, lat1, lon2, lat2) -> float:
    """Distancia en línea recta entre dos puntos (fórmula del haversine)."""
    f1, f2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((f2 - f1) / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(a))


# ------------------------------ buscar la ubicación ------------------------------

def _sectores():
    fc = _leer("sectores.geojson") or {"features": []}
    return [(f["properties"], shape(f["geometry"])) for f in fc["features"]]


def _sector_de_punto(lon, lat):
    for props, geom in _sectores():
        if geom.contains(Point(lon, lat)):
            return props
    return None


def _lugares():
    """Nombres de lugares del INGEMMET (parajes y huaicos con nombre) y el sector donde caen."""
    lista = []
    for archivo, campo in (("ingemmet/zonas_criticas.geojson", "paraje"), ("ingemmet/inventario.geojson", "nombre")):
        for f in (_leer(archivo) or {"features": []})["features"]:
            nombre = f["properties"].get(campo)
            if nombre and f["geometry"]["type"] == "Point":
                sector = _sector_de_punto(*f["geometry"]["coordinates"][:2])
                if sector:
                    lista.append((_normalizar(nombre), nombre, sector))
    return lista


def buscar_sector(ubicacion: str) -> dict:
    """Encuentra el sector de una ubicación. Si no está claro, devuelve sugerencias en vez de adivinar."""
    texto = str(ubicacion or "").strip()
    sectores = _sectores()
    if not texto or not sectores:
        return {"encontrado": False, "mensaje": "Falta la ubicación." if sectores else "Faltan los datos de sectores."}

    # 1) Coordenadas "lat, lon" (en Perú la longitud es la que pasa de 60 en valor absoluto)
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*", texto)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        lat, lon = (b, a) if abs(a) > 60 else (a, b)
        sector = _sector_de_punto(lon, lat)
        if not sector:
            return {"encontrado": False, "mensaje": "Esas coordenadas están fuera de Lurigancho-Chosica."}
        return {"encontrado": True, "sector": sector, "como": "coordenadas", "lon": lon, "lat": lat}

    q = _normalizar(texto)
    # "vivo en el pedregal" -> "pedregal": se quitan las palabras de relleno del inicio
    palabras = q.split()
    while len(palabras) > 1 and palabras[0] in RELLENO:
        palabras.pop(0)
    q = " ".join(palabras)
    por_id = [p for p, _ in sectores if _normalizar(p["id"]) == q]
    if por_id:
        return {"encontrado": True, "sector": por_id[0], "como": "id del sector"}

    # 2) Nombre de sector: igual, o contenido en la frase ("vivo en pedregal alto"), o al revés ("pedregal")
    nombres = {_normalizar(p["nombre"]): p for p, _ in sectores if p.get("nombre")}
    if q in nombres:
        return {"encontrado": True, "sector": nombres[q], "como": "nombre del sector"}
    dentro = [n for n in nombres if re.search(rf"\b{re.escape(n)}\b", q)]
    if dentro:  # el nombre más largo es el más específico
        return {"encontrado": True, "sector": nombres[max(dentro, key=len)], "como": "nombre del sector"}
    parecidos = [n for n in nombres if re.search(rf"\b{re.escape(q)}\b", n)]
    if len(parecidos) == 1:
        return {"encontrado": True, "sector": nombres[parecidos[0]], "como": "nombre del sector"}
    if len(parecidos) > 1:
        return {"encontrado": False, "mensaje": f"Hay varios sectores que coinciden con '{texto}'.",
                "sugerencias": sorted(nombres[n]["nombre"] for n in parecidos)}

    # 3) Lugares del INGEMMET (parajes, huaicos con nombre)
    hallados = [(nombre, s) for n, nombre, s in _lugares() if re.search(rf"\b{re.escape(q)}\b", n)]
    coincidencias = {s["id"]: (nombre, s) for nombre, s in hallados}
    veces = Counter(s["id"] for _, s in hallados).most_common(2)
    if len(veces) == 1 or (len(veces) == 2 and veces[0][1] > veces[1][1]):  # un solo sector, o uno con más registros
        nombre, sector = coincidencias[veces[0][0]]
        return {"encontrado": True, "sector": sector, "como": f"lugar registrado por el INGEMMET: {nombre}"}
    if len(coincidencias) > 1:
        return {"encontrado": False, "mensaje": f"'{texto}' aparece en varios sectores.",
                "sugerencias": sorted(s["nombre"] for _, s in coincidencias.values())}

    # 4) Nombre mal escrito
    cerca = difflib.get_close_matches(q, list(nombres), n=3, cutoff=0.6)
    if cerca and difflib.SequenceMatcher(None, q, cerca[0]).ratio() >= 0.85:
        return {"encontrado": True, "sector": nombres[cerca[0]], "como": "nombre parecido"}
    return {"encontrado": False, "mensaje": f"No encontré '{texto}' en Lurigancho-Chosica.",
            "sugerencias": [nombres[n]["nombre"] for n in cerca]}


# --------------------------------- herramientas ---------------------------------

def riesgo_sector(ubicacion: str) -> dict:
    """Nivel de riesgo del sector según el modelo y los factores que lo explican."""
    b = buscar_sector(ubicacion)
    if not b["encontrado"]:
        return b
    p = b["sector"]
    if p.get("riesgo") is None:
        return {"encontrado": True, "sector": p["nombre"], "nivel": None,
                "mensaje": "Este sector todavía no tiene riesgo calculado."}
    metricas = _leer("modelo_metricas.json") or {}
    return {
        "encontrado": True, "sector": p["nombre"], "id": p["id"], "ubicado_por": b["como"],
        "nivel": p.get("nivel"), "indice": round(p["riesgo"] * 100), "indice_explicacion": RIESGO_EXPLICACION,
        "peligro_principal": p.get("peligro_principal"), "pct_zona_poblada_inundable": p.get("pct_inundable"),
        "factores": p.get("factores", []),
        "poblacion": p.get("poblacion"), "colegios": p.get("colegios", 0), "centros_de_salud": p.get("salud", 0),
        "fuente": FUENTE_MODELO, "hora_dato": metricas.get("fecha"), "aviso_legal": AVISO_LEGAL,
    }


def aviso_vigente(ubicacion: str = "") -> dict:
    """Aviso de activación de quebradas del SENAMHI (se guarda a mano en data/senamhi/aviso_hoy.json)."""
    a = _leer("senamhi/aviso_hoy.json")
    if not a:
        return {"hay_dato": False, "mensaje": "No hay ningún aviso del SENAMHI guardado.", "aviso_legal": AVISO_LEGAL}
    vigente = bool(a.get("vigente") and a.get("cubre_lurigancho"))
    return {
        "hay_dato": True, "vigente_en_lurigancho": vigente, "nivel": a.get("nivel") if vigente else None,
        "inicio": a.get("inicio"), "fin": a.get("fin"), "nota": a.get("nota"),
        "alcance": "El aviso del SENAMHI es por distrito: vale igual para todos los sectores de Lurigancho-Chosica.",
        "fuente": a.get("fuente"), "url": a.get("url"), "hora_dato": a.get("fecha_consulta"),
        "aviso_legal": AVISO_LEGAL,
    }


def pronostico_lluvia(ubicacion: str = "") -> dict:
    """Lluvia esperada en 48 horas según el GFS (data/pronostico.json, lo genera scripts/ee_pronostico.py)."""
    pr = _leer("pronostico.json")
    if not pr:
        return {"hay_dato": False, "mensaje": "No hay pronóstico guardado. Corre scripts/ee_pronostico.py.",
                "aviso_legal": AVISO_LEGAL}
    hasta = datetime.fromisoformat(pr["hasta_utc"])
    r = {
        "hay_dato": True, "horas": pr["horas"],
        "mm_distrito_promedio": pr["distrito"]["promedio_mm"], "mm_distrito_maximo": pr["distrito"]["maximo_mm"],
        "mm_maximo_alrededores": pr["alrededores_maximo_mm"], "alrededores_km": pr["alrededores_km"],
        "umbral_mm": UMBRAL_LLUVIA_MM, "umbral_nota": "umbral provisional elegido por el equipo",
        "desactualizado": datetime.now(timezone.utc) > hasta,  # ya pasó el periodo que cubre
        "cubre_hasta_utc": pr["hasta_utc"], "limites": pr["limites"],
        "fuente": pr["fuente"], "hora_dato": pr["corrida_utc"], "aviso_legal": AVISO_LEGAL,
    }
    if ubicacion:
        b = buscar_sector(ubicacion)
        if not b["encontrado"]:
            return b
        r["sector"] = b["sector"]["nombre"]
        r["mm_sector"] = pr["sectores"].get(b["sector"]["id"])
    # Las quebradas se activan con la lluvia que cae cerro arriba: se compara el mayor de los valores
    mayor = max(v for v in (r.get("mm_sector"), r["mm_distrito_maximo"], r["mm_maximo_alrededores"]) if v is not None)
    r["supera_umbral"] = None if r["desactualizado"] else mayor >= UMBRAL_LLUVIA_MM
    return r


def punto_seguro(ubicacion: str) -> dict:
    """Los espacios abiertos aptos más cercanos (data/puntos_seguros.geojson, lo genera scripts/ee_espacios.py)."""
    b = buscar_sector(ubicacion)
    if not b["encontrado"]:
        return b
    fc = _leer("puntos_seguros.geojson")
    if not fc:
        return {"encontrado": True, "hay_dato": False, "mensaje": "Faltan los puntos seguros. Corre scripts/ee_espacios.py."}
    if "lon" in b:
        lon, lat, desde = b["lon"], b["lat"], "las coordenadas indicadas"
    else:
        geom = next(g for p, g in _sectores() if p["id"] == b["sector"]["id"])
        centro = geom.representative_point()
        lon, lat, desde = centro.x, centro.y, f"el centro del sector {b['sector']['nombre']}"
    aptos, menos_expuestos = [], []
    for f in fc["features"]:
        p = f["properties"]
        x, y = f["geometry"]["coordinates"][:2]
        distancia = _metros(lon, lat, x, y)
        if p.get("riesgo") is None or distancia > MAX_DIST_PUNTO_M:
            continue
        tipo = TIPOS_LUGAR.get(p.get("tipo_osm"), "espacio abierto")
        lugar = {"nombre": p.get("nombre") or f"{tipo} sin nombre", "tipo": tipo,
                 "distancia_m": round(distancia, -1), "lat": round(y, 5), "lon": round(x, 5),
                 "indice_riesgo_alrededor": p["riesgo"], "dist_quebrada_m": p.get("dist_quebrada_m"),
                 "punto_de_reunion_en_osm": p.get("punto_de_reunion_en_osm", False)}
        if p.get("apto"):
            aptos.append(lugar)
        elif not p.get("inundable") and (p.get("dist_quebrada_m") or 0) >= MIN_DIST_QUEBRADA_M:
            menos_expuestos.append(lugar)
    aptos.sort(key=lambda a: a["distancia_m"])
    menos_expuestos.sort(key=lambda a: (a["indice_riesgo_alrededor"], a["distancia_m"]))
    km = MAX_DIST_PUNTO_M / 1000
    r = {"encontrado": True, "hay_dato": True, "sector": b["sector"]["nombre"], "distancias_desde": desde,
         "puntos": aptos[:MAX_PUNTOS_SEGUROS]}
    if not aptos:
        # No se rellena con lugares que no cumplen: se dice que no hay y se dan aparte los menos expuestos
        r["mensaje"] = (f"No hay ningún espacio abierto con riesgo bajo a menos de {km:.0f} km. Pregunta a Defensa Civil "
                        "o a la municipalidad cuál es la zona segura oficial de tu sector.")
        r["menos_expuestos"] = menos_expuestos[:MAX_PUNTOS_SEGUROS]
        r["menos_expuestos_nota"] = ("Estos lugares NO cumplen el criterio de riesgo bajo. Solo son los espacios "
                                     "abiertos cercanos que no son inundables y están a 100 m o más de una quebrada, "
                                     "ordenados del menor al mayor índice de riesgo.")
    return {
        **r,
        "criterio": fc.get("criterio"),
        "advertencia": "No son puntos de evacuación oficiales: confírmalos con la municipalidad o Defensa Civil. "
                       "La distancia es en línea recta y no se revisó si el camino cruza una quebrada o el río: "
                       "nunca cruces un cauce para llegar.",
        "fuente": fc.get("fuente"), "hora_dato": fc.get("modelo_fecha"), "aviso_legal": AVISO_LEGAL,
    }


# Qué parte de las recomendaciones oficiales corresponde a cada nivel de alerta de VIGÍA
MOMENTOS_POR_NIVEL = {"normal": ["preparate"], "atención": ["preparate", "alerta"], "alerta": ["alerta"],
                      "alerta alta": ["alerta", "alarma"]}


def que_hacer(nivel: str = "normal", peligro: str = "huaico") -> dict:
    """Recomendaciones oficiales (texto fijo de gob.pe) para un nivel de alerta o un momento.

    nivel: "normal", "atención", "alerta", "alerta alta", o un momento: "preparate", "alerta", "alarma", "despues".
    peligro: "huaico" o "inundación".
    """
    guia = _leer("que_hacer.json")
    if not guia:
        return {"hay_dato": False, "mensaje": "Falta data/que_hacer.json."}
    clave = "inundación" if _normalizar(peligro).startswith("inund") else "huaico"
    parte = guia[clave]
    nivel_norm = {_normalizar(n): n for n in MOMENTOS_POR_NIVEL}.get(_normalizar(nivel))
    momentos = MOMENTOS_POR_NIVEL.get(nivel_norm) or [m for m in guia["momentos"] if m == _normalizar(nivel)]
    if not momentos:
        return {"hay_dato": False, "mensaje": f"Nivel desconocido: '{nivel}'.",
                "niveles": NIVELES_ALERTA, "momentos": list(guia["momentos"])}
    return {
        "hay_dato": True, "peligro": clave, "nivel": nivel_norm or momentos[0],
        "recomendaciones": [{"momento": guia["momentos"][m], "pasos": parte[m]} for m in momentos],
        "mochila": guia["mochila"]["texto"], "telefonos": guia["telefonos"]["numeros"],
        "nota": "Texto copiado de la fuente oficial, sin consejos propios.",
        "fuente": parte["fuente"], "url": parte["url"], "hora_dato": f"página actualizada el {parte['ultimo_cambio']}",
        "aviso_legal": AVISO_LEGAL,
    }


def alerta(ubicacion: str) -> dict:
    """Nivel de alerta de VIGÍA para un sector: junta el riesgo del terreno con lo que puede detonarlo.

    Hay detonante si el SENAMHI tiene un aviso vigente para el distrito o si el pronóstico supera el
    umbral de lluvia. Sin detonante el nivel es "normal". Con detonante depende del riesgo del sector:
    bajo → "atención", medio → "alerta", alto → "alerta alta".
    VIGÍA nunca emite una "alarma" (no sabe si un huaico ya está bajando): eso lo hacen las autoridades.
    """
    riesgo = riesgo_sector(ubicacion)
    if not riesgo["encontrado"] or riesgo.get("nivel") is None:
        return riesgo
    aviso, lluvia = aviso_vigente(ubicacion), pronostico_lluvia(ubicacion)
    razones, faltan = [], []
    if not aviso["hay_dato"]:
        faltan.append("aviso del SENAMHI")
    elif aviso["vigente_en_lurigancho"]:
        razones.append(f"aviso del SENAMHI vigente (nivel {aviso['nivel']}) hasta {aviso['fin']}")
    if not lluvia["hay_dato"] or lluvia["desactualizado"]:
        faltan.append("pronóstico de lluvia actualizado")
    elif lluvia["supera_umbral"]:
        razones.append(f"se esperan hasta {lluvia['mm_maximo_alrededores']} mm de lluvia en 48 horas en la zona "
                       f"(umbral provisional: {UMBRAL_LLUVIA_MM} mm)")
    if razones:
        nivel = {"bajo": "atención", "medio": "alerta", "alto": "alerta alta"}[riesgo["nivel"]]
    else:
        nivel = "normal"
    return {
        "encontrado": True, "sector": riesgo["sector"], "nivel_alerta": nivel, "niveles_posibles": NIVELES_ALERTA,
        "hay_detonante": bool(razones), "razones": razones,
        "datos_que_faltan": faltan,  # si falta alguno, el nivel "normal" no es seguro: hay que decirlo
        "riesgo": riesgo, "aviso": aviso, "lluvia": lluvia,
        "que_hacer": que_hacer(nivel, riesgo.get("peligro_principal") or "huaico"),
        "nota": "VIGÍA no emite alarmas: no sabe si un huaico ya está ocurriendo. Si ves o escuchas señales de "
                "huaico, evacúa y llama a emergencias.",
        "aviso_legal": AVISO_LEGAL,
    }

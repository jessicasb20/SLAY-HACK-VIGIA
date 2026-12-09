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
    aguas_abajo(ubicacion)        sectores por donde sigue la quebrada aguas abajo de un punto

Modo Repetición (marzo de 2023): aviso_vigente, pronostico_lluvia y alerta aceptan fecha="2023-03-13"
y responden con lo que se sabía ese día (días disponibles: repeticion()). Sin fecha, responden con lo de hoy.

"ubicacion" puede ser el nombre de un sector o lugar ("Pedregal Alto", "Quirio"),
el id de un sector ("S012") o coordenadas "latitud, longitud". En aguas_abajo es
"latitud, longitud" o el nombre de una quebrada.
"""
import difflib
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from shapely.geometry import LineString, Point, shape
from shapely.ops import substring

from app import db

DATA = Path(__file__).resolve().parent.parent / "data"
LIMA = timezone(timedelta(hours=-5))   # Perú no cambia de hora en el año

# ----------------------------- parámetros ajustables -----------------------------
# Lluvia pronosticada en 48 h (máximo dentro del distrito) desde la que se considera que hay detonante.
# Sale de data/umbral_lluvia.json (scripts/ee_pronostico_historico.py): de diciembre a abril, desde 2019,
# el pronóstico pasó de 15 mm el 6 % de los días; el 12, 13 y 14 de marzo de 2023 dio entre 21 y 25 mm.
# No detecta los huaicos del 15 al 18 de marzo de 2023 (6 a 12 mm): para eso está el aviso del SENAMHI.
UMBRAL_LLUVIA_MM = 15
MAX_PUNTOS_SEGUROS = 3
MAX_DIST_PUNTO_M = 2000      # no se sugieren puntos seguros más lejos que esto (en línea recta)
MIN_DIST_QUEBRADA_M = 100    # igual que en scripts/ee_espacios.py
MAX_DIST_REPORTE_M = 300     # PROVISIONAL: un punto se asigna a una quebrada si está a menos de esto del cauce
HORAS_REPORTES = 24          # los reportes de vecinos más viejos que esto ya no se muestran
AVISO_HORAS_VALIDO = 24      # el aviso de quebradas del SENAMHI sale cada día: una consulta más vieja ya no cuenta
# El aviso de quebradas del SENAMHI tiene "Nivel 2", "Nivel 3" y "Nivel 4". Sube el nivel de alerta de VIGÍA
# desde este nivel (decisión de Jessica, 6 dic 2026). Con Nivel 2 ("estar atentos a la información oficial")
# el aviso se informa igual, pero no es detonante: si lo fuera, los 25 sectores de riesgo alto pasarían a
# "alerta alta" con el aviso más bajo que existe. No está calibrado: el SENAMHI no guarda el histórico.
AVISO_NIVEL_MINIMO = 3
NIVELES_ALERTA = ["normal", "atención", "alerta", "alerta alta"]
# Con detonante (aviso o lluvia), el nivel de alerta depende del riesgo del terreno del sector. Sin detonante es "normal".
NIVEL_ALERTA_POR_RIESGO = {"bajo": "atención", "medio": "alerta", "alto": "alerta alta"}
# Modo Repetición: de marzo de 2023 solo queda el aviso METEOROLÓGICO de lluvia del SENAMHI (amarillo,
# naranja, rojo), no el de activación de quebradas. Cuenta como detonante desde este nivel (3 = naranja).
# PROVISIONAL: lo elegimos nosotros.
REPETICION_NIVEL_MINIMO = 3
REPETICION_FECHA_INICIAL = "2023-03-13"   # el día que se muestra si se pide la repetición sin fecha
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
# Nombres que abarcan todo el distrito o más: no se asignan a un sector (antes "Chosica" caía en San Antonio
# porque un registro del INGEMMET se llama "A. H. Libertad de Chosica").
DEMASIADO_AMPLIO = {"chosica", "lurigancho", "lurigancho chosica", "distrito", "lima", "lima este", "peru"}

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
    if q in DEMASIADO_AMPLIO:
        return {"encontrado": False, "mensaje": f"'{texto}' abarca muchos sectores. Hace falta el nombre del barrio "
                "o sector (por ejemplo: Pedregal, Quirio, Carapongo, Ñaña, Huachipa) o unas coordenadas."}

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

def ubicar(ubicacion: str) -> dict:
    """A qué sector corresponde un lugar (lo mismo que buscar_sector, sin los datos internos del sector)."""
    b = buscar_sector(ubicacion)
    if not b["encontrado"]:
        return b
    p = b["sector"]
    return {"encontrado": True, "sector": p["nombre"], "id": p["id"], "ubicado_por": b["como"],
            "nota": "Los sectores son los barrios de OpenStreetMap agrupados por VIGÍA: no son límites oficiales.",
            "fuente": "Sectores de VIGÍA, a partir de los barrios de OpenStreetMap y los lugares registrados por el INGEMMET"}


def reportes_cercanos(ubicacion: str, fecha: str = "", ahora=None) -> dict:
    """Reportes con foto que mandaron vecinos por Telegram en las últimas 24 horas, en el sector o aguas arriba.

    "Aguas arriba" = el reporte está en una quebrada que después pasa por este sector. Ninguno está
    verificado: son fotos clasificadas con IA (app/vision.py). Con fecha (modo Repetición) solo salen los
    reportes hechos en esa simulación.
    """
    b = buscar_sector(ubicacion)
    if not b["encontrado"]:
        return b
    sector = b["sector"]
    ahora = (ahora or datetime.now(LIMA)).astimezone(LIMA)
    reportes = []
    for r in db.reportes_recientes(HORAS_REPORTES, fecha, ahora=ahora):
        if r["sector_id"] != sector["id"] and sector["id"] not in r["sectores_abajo"]:
            continue
        reportes.append({
            "hora": r["creado"], "hace_minutos": round((ahora.timestamp() - r["ts"]) / 60),
            "tipo": r["tipo"], "gravedad": r["gravedad"], "descripcion_de_la_foto": r["descripcion"],
            "quebrada": r["quebrada"], "sector_del_reporte": r["sector"],
            "donde": "en este sector" if r["sector_id"] == sector["id"] else "aguas arriba, en una quebrada que pasa por este sector",
            "aviso_enviado_a_los_vecinos": r["nivel"], "estado": "no verificado"})
    respuesta = {
        "encontrado": True, "hay_dato": True, "sector": sector["nombre"], "periodo": f"últimas {HORAS_REPORTES} horas",
        "cantidad": len(reportes), "reportes": reportes,
        "nota": "Son fotos enviadas por vecinos y clasificadas automáticamente con IA. Ninguna está verificada por "
                "una persona ni por una autoridad.",
        "fuente": "Reportes de vecinos por Telegram (VIGÍA), clasificados con IA; no verificados",
        "hora_dato": ahora.isoformat(timespec="minutes"), "aviso_legal": AVISO_LEGAL,
    }
    if not reportes:
        respuesta["mensaje"] = (f"No hay reportes de vecinos en las últimas {HORAS_REPORTES} horas en este sector ni "
                                "aguas arriba. Que no haya reportes no significa que no esté pasando nada: depende "
                                "de que algún vecino haya enviado una foto.")
    if fecha:
        respuesta |= {"repeticion": True, "fecha_simulada": fecha,
                      "repeticion_nota": "Solo se cuentan los reportes hechos en esta simulación."}
    return respuesta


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


# ------------------------------ modo Repetición ------------------------------

REPETICION_NOTA = ("SIMULACIÓN con los datos del {fecha}: es lo que VIGÍA habría respondido ese día. "
                   "No describe la situación actual.")


def _dia_repeticion(fecha: str) -> dict:
    """Los datos guardados de un día de marzo de 2023: {"aviso": ..., "lluvia": ...} o {"error": ...}."""
    avisos, lluvias = _leer("senamhi/avisos_marzo_2023.json"), _leer("pronostico_marzo_2023.json")
    if not avisos or not lluvias:
        return {"error": "Faltan los datos de marzo de 2023 (scripts/descargar_avisos_2023.py y "
                         "scripts/ee_pronostico_historico.py)."}
    aviso = next((d for d in avisos["dias"] if d["fecha"] == fecha), None)
    lluvia = next((d for d in lluvias["dias"] if d["fecha"] == fecha), None)
    if not aviso or not lluvia:
        dias = sorted({d["fecha"] for d in avisos["dias"]} & {d["fecha"] for d in lluvias["dias"]})
        return {"error": f"No hay datos guardados para '{fecha}'. La repetición va del {dias[0]} al {dias[-1]}."}
    return {"aviso": aviso, "lluvia": lluvia, "avisos": avisos, "lluvias": lluvias}


def repeticion() -> dict:
    """Los días que se pueden repetir (marzo de 2023), con el aviso, la lluvia pronosticada y si hubo huaicos."""
    avisos, lluvias = _leer("senamhi/avisos_marzo_2023.json"), _leer("pronostico_marzo_2023.json")
    if not avisos or not lluvias:
        return {"hay_dato": False, "mensaje": _dia_repeticion("")["error"]}
    por_fecha = {d["fecha"]: d for d in avisos["dias"]}
    dias = []
    for ll in lluvias["dias"]:
        a = por_fecha.get(ll["fecha"])
        if not a:
            continue
        por_aviso, por_lluvia = a["nivel"] >= REPETICION_NIVEL_MINIMO, ll["distrito"]["maximo_mm"] >= UMBRAL_LLUVIA_MM
        dias.append({"fecha": ll["fecha"], "aviso_senamhi": a["color"], "detonante_por_aviso": por_aviso,
                     "mm_distrito_maximo": ll["distrito"]["maximo_mm"], "detonante_por_lluvia": por_lluvia,
                     "hay_detonante": por_aviso or por_lluvia, "hubo_huaicos": ll["hubo_huaicos"]})
    return {
        "hay_dato": True, "modo": "repeticion_2023", "fecha_inicial": REPETICION_FECHA_INICIAL, "dias": dias,
        "que_es": "Repetición de marzo de 2023 (ciclón Yaku): lo que VIGÍA habría respondido cada día con el aviso "
                  "del SENAMHI y el pronóstico de lluvia de ese día. El mapa de riesgo es el actual.",
        "limites": [
            avisos["que_es"],
            lluvias["hubo_huaicos_nota"],
            f"El aviso cuenta como detonante desde el nivel naranja (regla provisional del equipo) y la lluvia "
            f"desde {UMBRAL_LLUVIA_MM} mm. Los días con huaicos sin detonante son los que VIGÍA no habría anticipado.",
        ],
        "fuente": [avisos["fuente"], lluvias["fuente"]], "aviso_legal": AVISO_LEGAL,
    }


def _aviso_desactualizado(fecha_consulta) -> bool:
    """True si el aviso guardado se consultó hace más de AVISO_HORAS_VALIDO horas (el SENAMHI saca uno cada día)."""
    try:
        consulta = datetime.fromisoformat(str(fecha_consulta))
    except ValueError:
        return False   # fecha escrita a mano en otro formato: no se puede saber
    if consulta.tzinfo is None:
        consulta = consulta.replace(tzinfo=LIMA)
    return (datetime.now(timezone.utc) - consulta).total_seconds() > AVISO_HORAS_VALIDO * 3600


def _numero_de_nivel(nivel):
    """'Nivel 3' -> 3; 3 -> 3; None o un texto sin número -> None."""
    m = re.search(r"\d+", str(nivel if nivel is not None else ""))
    return int(m.group()) if m else None


def aviso_vigente(ubicacion: str = "", fecha: str = "") -> dict:
    """Aviso de activación de quebradas del SENAMHI (data/senamhi/aviso_hoy.json, lo baja scripts/descargar_aviso.py).

    "vigente_en_lurigancho" dice si hay aviso para el distrito, del nivel que sea; "sube_la_alerta" dice si
    además cuenta como detonante para VIGÍA (desde AVISO_NIVEL_MINIMO).
    Con fecha (modo Repetición) devuelve el aviso meteorológico de lluvia de ese día de marzo de 2023; ahí
    "vigente_en_lurigancho" y "sube_la_alerta" valen lo mismo: aviso naranja o rojo.
    """
    if fecha:
        dia = _dia_repeticion(fecha)
        if "error" in dia:
            return {"hay_dato": False, "mensaje": dia["error"], "aviso_legal": AVISO_LEGAL}
        a, mayor = dia["aviso"], max(dia["aviso"]["avisos"], key=lambda x: x["nivel"], default=None)
        return {
            "hay_dato": True, "vigente_en_lurigancho": a["nivel"] >= REPETICION_NIVEL_MINIMO,
            "sube_la_alerta": a["nivel"] >= REPETICION_NIVEL_MINIMO,
            "nivel": a["color"] if a["nivel"] > 1 else None,
            "inicio": mayor["vigencia_del_aviso"][0] if mayor else None,
            "fin": mayor["vigencia_del_aviso"][1] if mayor else None,
            "numero_de_aviso": mayor["aviso"] if mayor else None,
            "nota": dia["avisos"]["que_es"] + " Cuenta como detonante desde el nivel naranja (regla provisional).",
            "alcance": "Nivel más alto del aviso dentro de Lurigancho-Chosica ese día.",
            "fuente": dia["avisos"]["fuente"], "url": dia["avisos"]["url"],
            "hora_dato": f"aviso emitido el {mayor['emitido']}" if mayor else fecha,
            "repeticion": True, "fecha_simulada": fecha, "repeticion_nota": REPETICION_NOTA.format(fecha=fecha),
            "aviso_legal": AVISO_LEGAL,
        }
    a = _leer("senamhi/aviso_hoy.json")
    if not a:
        return {"hay_dato": False, "mensaje": "No hay ningún aviso del SENAMHI guardado.", "aviso_legal": AVISO_LEGAL}
    viejo = _aviso_desactualizado(a.get("fecha_consulta"))
    vigente = bool(a.get("vigente") and a.get("cubre_lurigancho"))
    numero = _numero_de_nivel(a.get("nivel"))
    # Si hay aviso pero no se puede leer su nivel (el SENAMHI cambió el formato), cuenta: mejor avisar de más
    sube = vigente and (numero is None or numero >= AVISO_NIVEL_MINIMO)
    r = {
        "hay_dato": True,
        # Si la consulta es vieja no se sabe si hoy hay aviso: None, no False
        "vigente_en_lurigancho": None if viejo else vigente, "nivel": a.get("nivel") if vigente and not viejo else None,
        "sube_la_alerta": None if viejo else sube,
        "regla_de_alerta": f"El aviso de quebradas del SENAMHI sube el nivel de alerta de VIGÍA desde el Nivel "
                           f"{AVISO_NIVEL_MINIMO} (lo decidió el equipo; no está calibrado con eventos pasados). Un aviso "
                           f"de nivel menor se informa, pero no cambia el nivel de alerta.",
        "desactualizado": viejo,
        "inicio": a.get("inicio"), "fin": a.get("fin"), "nota": a.get("nota"),
        "alcance": "VIGÍA usa el aviso a nivel de distrito: si cubre Lurigancho-Chosica, vale igual para todos sus sectores.",
        "fuente": a.get("fuente"), "url": a.get("url"), "hora_dato": a.get("fecha_consulta"),
        "aviso_legal": AVISO_LEGAL,
    }
    if viejo:
        r["mensaje"] = (f"El aviso guardado se consultó hace más de {AVISO_HORAS_VALIDO} horas: no se sabe si hoy hay "
                        "aviso. VIGÍA lo vuelve a bajar solo al abrir la web o el bot; si sigue así, el servidor del "
                        "SENAMHI no está respondiendo: hay que mirar su página.")
    # Detalle que guarda scripts/descargar_aviso.py: qué parte del distrito cubre y qué pasa en los distritos vecinos
    for campo in ("fecha_aviso", "pct_distrito", "nivel_en_el_borde", "sectores_que_toca", "distritos_vecinos",
                  "descripcion", "recomendacion"):
        if a.get(campo) not in (None, [], ""):
            r[campo] = a[campo]
    return r


def _nota_umbral() -> str:
    """Explica de dónde sale el umbral de lluvia, con los números de data/umbral_lluvia.json si están."""
    nota = (f"Se compara el máximo pronosticado dentro del distrito con {UMBRAL_LLUVIA_MM} mm. Lo eligió el equipo; "
            "con un solo episodio conocido (marzo de 2023) no se puede medir cuántas veces acierta.")
    datos = _leer("umbral_lluvia.json")
    pct = ((datos or {}).get("pct_dias_sobre_umbral") or {}).get(str(UMBRAL_LLUVIA_MM))
    if pct is not None:
        nota += (f" De diciembre a abril, desde diciembre de 2019, el pronóstico pasó de ese valor el "
                 f"{str(pct).replace('.', ',')} % de los días.")
    return nota


def pronostico_lluvia(ubicacion: str = "", fecha: str = "") -> dict:
    """Lluvia esperada en 48 horas según el GFS (data/pronostico.json, lo genera scripts/ee_pronostico.py).

    Con fecha (modo Repetición) devuelve lo que pronosticaba el GFS ese día de marzo de 2023.
    """
    if fecha:
        dia = _dia_repeticion(fecha)
        if "error" in dia:
            return {"hay_dato": False, "mensaje": dia["error"], "aviso_legal": AVISO_LEGAL}
        # Los mismos campos que el pronóstico de hoy, con los datos generales del archivo de 2023
        pr = {**{k: dia["lluvias"][k] for k in ("horas", "alrededores_km", "limites", "fuente")}, **dia["lluvia"]}
    else:
        pr = _leer("pronostico.json")
    if not pr:
        return {"hay_dato": False, "mensaje": "Todavía no hay pronóstico de lluvia en esta PC. Se baja solo al abrir la "
                                              "web o el bot (necesita Earth Engine); a mano: scripts/ee_pronostico.py.",
                "aviso_legal": AVISO_LEGAL}
    hasta = datetime.fromisoformat(pr["hasta_utc"])
    r = {
        "hay_dato": True, "horas": pr["horas"],
        "mm_distrito_promedio": pr["distrito"]["promedio_mm"], "mm_distrito_maximo": pr["distrito"]["maximo_mm"],
        "mm_maximo_alrededores": pr["alrededores_maximo_mm"], "alrededores_km": pr["alrededores_km"],
        "umbral_mm": UMBRAL_LLUVIA_MM, "umbral_nota": _nota_umbral(),
        "desactualizado": not fecha and datetime.now(timezone.utc) > hasta,  # ya pasó el periodo que cubre
        "cubre_hasta_utc": pr["hasta_utc"], "limites": pr["limites"],
        "fuente": pr["fuente"], "hora_dato": pr["corrida_utc"], "aviso_legal": AVISO_LEGAL,
    }
    if ubicacion:
        b = buscar_sector(ubicacion)
        if not b["encontrado"]:
            return b
        r["sector"] = b["sector"]["nombre"]
        r["mm_sector"] = pr["sectores"].get(b["sector"]["id"])
    # Se compara el máximo dentro del distrito. El máximo en los alrededores no se usa para decidir:
    # incluye la sierra, donde llueve casi a diario, y pasaba del umbral la mayoría de los días.
    r["supera_umbral"] = None if r["desactualizado"] else r["mm_distrito_maximo"] >= UMBRAL_LLUVIA_MM
    if fecha:
        r.update({"repeticion": True, "fecha_simulada": fecha, "repeticion_nota": REPETICION_NOTA.format(fecha=fecha),
                  "que_es": dia["lluvias"]["que_es"]})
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


# ------------------------- quebradas y sectores aguas abajo -------------------------
# Para "la quebrada avisa": dónde está un punto respecto a su quebrada y por qué sectores sigue el cauce.
# Los datos los genera scripts/ee_quebradas.py (data/quebradas.geojson y data/aguas_abajo.json).

# Grados a metros (aproximación plana, igual que en scripts/ee_quebradas.py)
M_POR_GRADO_LON = 111_320 * math.cos(math.radians(-11.95))
M_POR_GRADO_LAT = 110_574


def _quebradas():
    """Cauces de data/quebradas.geojson con su línea en metros: {id: (propiedades, línea)}."""
    fc = _leer("quebradas.geojson")
    if not fc:
        return {}
    marca = (DATA / "quebradas.geojson").stat().st_mtime
    if _cache.get("quebradas en metros", (None, None))[0] != marca:
        lineas = {f["properties"]["id"]: (f["properties"], LineString(
            [(x * M_POR_GRADO_LON, y * M_POR_GRADO_LAT) for x, y in f["geometry"]["coordinates"]]))
            for f in fc["features"]}
        _cache["quebradas en metros"] = (marca, lineas)
    return _cache["quebradas en metros"][1]


def _nombre_cauce(p: dict) -> str:
    if p.get("nombre"):
        return p["nombre"]
    return "quebrada sin nombre" + (f" (afluente de {p['desemboca_en_nombre']})"
                                    if (p.get("desemboca_en_nombre") or "").startswith(("Quebrada", "Río")) else "")


def _sin_articulo(texto: str) -> str:
    return re.sub(r"^(el|la|los|las) ", "", texto)


def _buscar_quebrada(texto: str) -> dict:
    """Busca una quebrada o río por su id ("Q017") o por su nombre ("Pedregal", "quebrada Quirio", "Corrales")."""
    q = re.sub(r"^(la )?(quebrada|qda|rio|huaico|huayco)( de| del)? ", "", _normalizar(texto))
    nombres = {}  # nombre normalizado -> id
    for qid, (p, _) in _quebradas().items():
        if _normalizar(qid) == q:
            return {"encontrado": True, "id": qid}
        if p.get("nombre"):
            propio = re.sub(r"^(Quebrada|Río) ", "", p["nombre"])
            for n in [propio] + (p.get("otros_nombres") or []):
                nombres.setdefault(_sin_articulo(_normalizar(n)), qid)
    q = _sin_articulo(q)
    if q in nombres:
        return {"encontrado": True, "id": nombres[q]}
    parecidos = {nombres[n] for n in nombres if q and re.search(rf"\b{re.escape(q)}\b", n)}
    if len(parecidos) == 1:
        return {"encontrado": True, "id": parecidos.pop()}
    cerca = difflib.get_close_matches(q, list(nombres), n=3, cutoff=0.6)
    if not parecidos and cerca and difflib.SequenceMatcher(None, q, cerca[0]).ratio() >= 0.85:
        return {"encontrado": True, "id": nombres[cerca[0]]}
    todas = _quebradas()
    return {"encontrado": False, "mensaje": f"No encontré una quebrada llamada '{texto}'.",
            "sugerencias": sorted(todas[i][0]["nombre"] for i in parecidos or {nombres[n] for n in cerca}),
            "quebradas_con_nombre": sorted(p["nombre"] for p, _ in todas.values()
                                           if p.get("nombre") and p["tipo"] == "quebrada")}


def aguas_abajo(ubicacion: str, con_recorrido: bool = False) -> dict:
    """Sectores por donde sigue el cauce aguas abajo de un punto o de una quebrada.

    ubicacion: coordenadas "latitud, longitud" (por ejemplo, las de un reporte con foto) o el nombre
    o id de una quebrada ("Pedregal", "Q017"); con el nombre se toma la quebrada entera, desde arriba.
    El recorrido baja por la quebrada y por los cauces donde va desembocando, y se detiene al llegar
    a un río: los sectores que siguen río abajo se dan aparte.
    con_recorrido: agrega la línea del recorrido (GeoJSON) para dibujarla en el mapa.
    """
    cauces, datos = _quebradas(), _leer("aguas_abajo.json")
    if not cauces or not datos:
        return {"encontrado": False, "hay_dato": False, "aviso_legal": AVISO_LEGAL,
                "mensaje": "Faltan los datos de quebradas. Corre scripts/ee_quebradas.py."}
    texto = str(ubicacion or "").strip()
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*", texto)
    punto = None
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        lat, lon = (b, a) if abs(a) > 60 else (a, b)
        xy = Point(lon * M_POR_GRADO_LON, lat * M_POR_GRADO_LAT)
        # Solo cuentan los cauces confirmados por otra fuente (OpenStreetMap o INGEMMET): los que salen
        # solo del modelo de elevación pueden no existir, sobre todo en las zonas planas.
        distancia, qid = min((linea.distance(xy), qid) for qid, (p, linea) in cauces.items()
                             if p.get("confirmado", True))
        if distancia > MAX_DIST_REPORTE_M:
            return {"encontrado": False, "aviso_legal": AVISO_LEGAL,
                    "mensaje": f"Ese punto está a más de {MAX_DIST_REPORTE_M} m de una quebrada o río confirmado.",
                    "cauce_mas_cercano": {"nombre": _nombre_cauce(cauces[qid][0]), "distancia_m": round(distancia, -1)}}
        km = cauces[qid][1].project(xy) / 1000
        sector = _sector_de_punto(lon, lat)
        punto = {"lat": lat, "lon": lon, "distancia_al_cauce_m": round(distancia, -1),
                 "km_desde_la_cabecera": round(km, 1), "sector": sector["nombre"] if sector else None}
    else:
        b = _buscar_quebrada(texto)
        if not b["encontrado"]:
            return b
        qid, km = b["id"], 0.0

    inicio = cauces[qid][0]
    sectores, otra_orilla, nombres_cauces, tramos = [], [], [], []
    vistos, recorrido_km, rio = set(), 0.0, None
    while qid:
        p, linea = cauces[qid]
        if p["tipo"] == "río" and inicio["tipo"] != "río":  # la quebrada llegó al río: hasta aquí el recorrido
            rio = {"id": qid, "nombre": _nombre_cauce(p), "tipo": "río", "km_por_el_cauce": round(recorrido_km, 1),
                   "sectores_rio_abajo": [s["nombre"] for s in datos["quebradas"][qid]["sectores"]
                                          if s["km_sale"] >= km and s["id"] not in vistos]}
            break
        nombres_cauces.append(_nombre_cauce(p))
        tramos.append(substring(linea, km * 1000, linea.length))
        for s in datos["quebradas"][qid]["sectores"]:
            if s["km_sale"] < km or s["id"] in vistos:
                continue
            vistos.add(s["id"])
            if s.get("otra_orilla"):
                otra_orilla.append(s["nombre"])
                continue
            sectores.append({"orden": len(sectores) + 1, "id": s["id"], "nombre": s["nombre"], "cauce": _nombre_cauce(p),
                             "km_por_el_cauce": round(recorrido_km + max(0.0, s["km_entra"] - km), 1),
                             "el_cauce_lo_cruza": s["cruza"],
                             "cauce_confirmado": p.get("confirmado", True)})  # False: tramo solo del modelo de elevación
        recorrido_km += linea.length / 1000 - km
        qid, km = p.get("desemboca_en"), p.get("desemboca_km") or 0.0

    r = {
        "encontrado": True,
        "quebrada": {"id": inicio["id"], "nombre": _nombre_cauce(inicio), "tipo": inicio["tipo"],
                     "otros_nombres": inicio.get("otros_nombres", []), "trazo": inicio.get("trazo"),
                     "respaldo": inicio.get("respaldo", [])},
        "punto": punto, "desde": "el punto indicado" if punto else "la cabecera de la quebrada",
        "cauces_del_recorrido": nombres_cauces, "largo_del_recorrido_km": round(recorrido_km, 1),
        "sectores_aguas_abajo": sectores,
        "sectores_al_otro_lado_del_rio": otra_orilla,  # frente a la desembocadura; el huaico no baja por ahí
        "desemboca_en": rio,
        "criterio": f"Sectores que el cauce cruza o tiene a menos de {datos['parametros']['dist_sector_m']} m "
                    f"(distancia provisional), de arriba hacia abajo. Un punto se asigna a un cauce confirmado "
                    f"(por OpenStreetMap o el INGEMMET) si está a menos de {MAX_DIST_REPORTE_M} m (provisional).",
        "nota": "Los kilómetros son distancia a lo largo del cauce, no un tiempo de llegada: VIGÍA no calcula "
                "cuánto tarda un huaico. Que un sector esté aguas abajo no significa que el huaico vaya a llegar.",
        "limites": datos.get("limites"), "fuente": datos.get("fuente"), "hora_dato": datos.get("generado"),
        "aviso_legal": AVISO_LEGAL,
    }
    if con_recorrido:
        coords = [c for t in tramos if t.geom_type == "LineString" for c in t.coords]
        r["recorrido"] = {"type": "LineString", "coordinates": [
            [round(x / M_POR_GRADO_LON, 6), round(y / M_POR_GRADO_LAT, 6)] for x, y in coords]}
    return r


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
        "mochila": guia["mochila"]["texto"],
        # La lista de artículos no está copiada en data/: se da el enlace al documento oficial, no una lista propia
        "mochila_detalle": {"lista_completa_en": guia["mochila"].get("lista_completa"),
                            "nota": "VIGÍA no tiene copiada la lista de artículos: está en ese documento del INDECI.",
                            "fuente": guia["mochila"]["fuente"], "url": guia["mochila"]["url"],
                            "hora_dato": f"página actualizada el {guia['mochila']['ultimo_cambio']}"},
        "telefonos": guia["telefonos"]["numeros"],
        "nota": "Texto copiado de la fuente oficial, sin consejos propios.",
        "fuente": parte["fuente"], "url": parte["url"], "hora_dato": f"página actualizada el {parte['ultimo_cambio']}",
        "aviso_legal": AVISO_LEGAL,
    }


def alerta(ubicacion: str, fecha: str = "") -> dict:
    """Nivel de alerta de VIGÍA para un sector: junta el riesgo del terreno con lo que puede detonarlo.

    Hay detonante si el SENAMHI tiene un aviso vigente para el distrito de Nivel 3 o más (AVISO_NIVEL_MINIMO)
    o si el pronóstico supera el umbral de lluvia. Sin detonante el nivel es "normal". Con detonante depende del riesgo del sector:
    bajo → "atención", medio → "alerta", alto → "alerta alta".
    VIGÍA nunca emite una "alarma" (no sabe si un huaico ya está bajando): eso lo hacen las autoridades.
    Con fecha (modo Repetición) usa el aviso y el pronóstico de ese día de marzo de 2023.
    """
    riesgo = riesgo_sector(ubicacion)
    if not riesgo["encontrado"] or riesgo.get("nivel") is None:
        return riesgo
    aviso, lluvia = aviso_vigente(ubicacion, fecha), pronostico_lluvia(ubicacion, fecha)
    if fecha and not (aviso["hay_dato"] and lluvia["hay_dato"]):
        return {"encontrado": False, "mensaje": aviso.get("mensaje") or lluvia.get("mensaje"), "aviso_legal": AVISO_LEGAL}
    razones, faltan = [], []
    if not aviso["hay_dato"]:
        faltan.append("aviso del SENAMHI")
    elif aviso.get("desactualizado"):
        faltan.append("aviso del SENAMHI actualizado")
    elif aviso["sube_la_alerta"]:
        # El SENAMHI escribe "Nivel 3"; en la Repetición el nivel es un color ("rojo"): en los dos casos queda "nivel …"
        nivel_aviso = str(aviso["nivel"])
        nivel_aviso = nivel_aviso.replace("Nivel", "nivel") if "nivel" in nivel_aviso.lower() else f"nivel {nivel_aviso}"
        razones.append(f"aviso del SENAMHI vigente ({nivel_aviso})" + (f" hasta {aviso['fin']}" if aviso.get("fin") else ""))
    if not lluvia["hay_dato"] or lluvia["desactualizado"]:
        faltan.append("pronóstico de lluvia actualizado")
    elif lluvia["supera_umbral"]:
        razones.append(f"se esperan hasta {lluvia['mm_distrito_maximo']} mm de lluvia en 48 horas en el distrito "
                       f"(umbral: {UMBRAL_LLUVIA_MM} mm)")
    if razones:
        nivel = NIVEL_ALERTA_POR_RIESGO[riesgo["nivel"]]
    else:
        nivel = "normal"
    simulacion = {}
    if fecha:
        simulacion = {"repeticion": True, "fecha_simulada": fecha, "repeticion_nota": REPETICION_NOTA.format(fecha=fecha),
                      # Lo que pasó de verdad ese día, para comparar (no entra en el cálculo del nivel)
                      "hubo_huaicos_en_el_distrito": _dia_repeticion(fecha)["lluvia"]["hubo_huaicos"]}
    return {
        **simulacion,
        "encontrado": True, "sector": riesgo["sector"], "nivel_alerta": nivel, "niveles_posibles": NIVELES_ALERTA,
        "hay_detonante": bool(razones), "razones": razones,
        "datos_que_faltan": faltan,  # si falta alguno, el nivel "normal" no es seguro: hay que decirlo
        "riesgo": riesgo, "aviso": aviso, "lluvia": lluvia,
        "que_hacer": que_hacer(nivel, riesgo.get("peligro_principal") or "huaico"),
        "nota": "VIGÍA no emite alarmas: no sabe si un huaico ya está ocurriendo. Si ves o escuchas señales de "
                "huaico, evacúa y llama a emergencias.",
        "aviso_legal": AVISO_LEGAL,
    }

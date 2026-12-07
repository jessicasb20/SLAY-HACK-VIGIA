""""La quebrada avisa": decide qué pasa con el reporte de un vecino y a quién hay que avisarle.

Este archivo NO manda mensajes: devuelve los textos y a qué chats van. El que los envía es el bot
(bot/bot.py). Así las reglas se pueden probar sin Telegram (pruebas/test_avisos.py).

Reglas (las del plan; los números son decisiones del equipo, no de una norma oficial):

  Sin aviso            Gemini clasificó "nada", la gravedad es baja, o el punto está a más de 300 m de una
                       quebrada o río confirmado. Si se ve algo, el reporte queda en el mapa como "no verificado".
  Aviso de vecino      Un reporte de huaico o inundación con gravedad media o alta.
  Alerta comunitaria   Dos reportes de personas distintas en la misma quebrada en 30 minutos, o un reporte
                       cuando el SENAMHI tiene un aviso vigente para el distrito.

Salvaguardas:
  - Nunca dice "evacúa" ni promete tiempos de llegada. Cada mensaje aclara que es un reporte de vecinos
    sin confirmar y que no reemplaza al SISMATE ni a Defensa Civil.
  - Máximo 3 reportes por persona por hora. Una quebrada no repite el mismo nivel antes de 20 minutos.
  - Una foto que parece captura de pantalla o de noticiero se rechaza (las reenviadas y las que llegan
    sin ubicación las rechaza el bot antes de llegar aquí).
  - Si Gemini no pudo revisar la foto, no se avisa a nadie.
  - Un reporte hecho en modo Repetición solo avisa a quien también está en esa misma simulación.
  - Se avisa a los sectores aguas abajo por la misma quebrada, hasta que llega al río. No a los de río abajo.
  - Todo queda registrado en SQLite (app/db.py).
"""
from datetime import datetime

from app import db
from app import herramientas as h

MAX_REPORTES_POR_HORA = 3
MINUTOS_SEGUNDO_REPORTE = 30     # dos reportes de personas distintas en este tiempo = alerta comunitaria
MINUTOS_SIN_REPETIR = 20         # la misma quebrada no repite el mismo nivel antes de esto
GRAVEDADES_QUE_AVISAN = ("media", "alta")
SIN_AVISO, AVISO_VECINO, ALERTA_COMUNITARIA = "sin aviso", "aviso de vecino", "alerta comunitaria"
NIVELES = [SIN_AVISO, AVISO_VECINO, ALERTA_COMUNITARIA]

EMERGENCIAS = "Emergencias: 115 (Defensa Civil), 116 (Bomberos), 105 (Policía)."
NO_CONFIRMADO = ("Es un reporte de vecinos con una foto revisada por IA: ninguna autoridad lo ha confirmado. "
                 "VIGÍA no reemplaza al SISMATE ni a Defensa Civil.")
SI_ESTAS_CERCA = "Si estás cerca del cauce, aléjate hacia una zona alta. " + EMERGENCIAS
PELIGRO = {"huaico": "un posible huaico", "inundación": "una posible inundación"}


def _simulacion(fecha: str) -> str:
    """Encabezado de los mensajes hechos en modo Repetición ("" si es de verdad)."""
    return f"SIMULACIÓN · {fecha_corta(fecha)} (ejercicio: no está pasando ahora)\n\n" if fecha else ""


def fecha_corta(fecha: str) -> str:
    """'2023-03-13' -> '13 mar 2023'"""
    try:
        d = datetime.strptime(fecha, "%Y-%m-%d")
    except ValueError:
        return fecha
    return f"{d.day} {['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'][d.month - 1]} {d.year}"


def _en_el_cauce(nombre: str) -> str:
    """'Quebrada Pedregal' -> 'en la Quebrada Pedregal'; 'Río Rímac' -> 'en el Río Rímac'"""
    if nombre.startswith("Río"):
        return f"en el {nombre}"
    if nombre.startswith("quebrada sin nombre"):
        return f"en una {nombre}"
    return f"en la {nombre}"


def puede_reportar(chat_id: int, ahora=None) -> dict:
    """Límite por persona. Se revisa ANTES de mandar la foto a Gemini, para no gastar la cuota."""
    n = db.reportes_de_chat(chat_id, 60, ahora)
    if n >= MAX_REPORTES_POR_HORA:
        return {"puede": False, "mensaje": f"Ya enviaste {n} reportes en la última hora (el máximo es "
                f"{MAX_REPORTES_POR_HORA}). Espera un poco para enviar otro. " + SI_ESTAS_CERCA}
    return {"puede": True}


def _espacio_abierto(sector_id: str, sector: str) -> str:
    """La frase del espacio abierto con riesgo bajo más cercano al sector (nunca lo llama "seguro")."""
    p = h.punto_seguro(sector_id)
    if p.get("puntos"):
        lugar = p["puntos"][0]
        return (f"Espacio abierto con riesgo bajo más cercano (no es un punto oficial): {lugar['nombre']}, a "
                f"{round(lugar['distancia_m'])} m en línea recta del centro de {sector}. No cruces un cauce para llegar.")
    return (f"No hay un espacio abierto con riesgo bajo a menos de 2 km de {sector}: pregunta a Defensa Civil o a "
            "la municipalidad cuál es la zona segura oficial.")


def texto_aviso(nivel: str, tipo: str, quebrada: str, sector_id: str, sector: str, mismo_sector: bool,
                personas: int, con_aviso_senamhi: bool, fecha: str = "") -> str:
    """El mensaje que recibe un suscriptor de 'sector'."""
    donde = (f"{_en_el_cauce(quebrada)}, en tu zona ({sector}) o cerca de ella" if mismo_sector
             else f"{_en_el_cauce(quebrada)}, aguas arriba de tu zona ({sector})")
    if nivel == ALERTA_COMUNITARIA:
        quien = (f"{personas} vecinos reportaron" if personas > 1 else "Un vecino reportó")
        senamhi = " El SENAMHI tiene un aviso vigente para el distrito." if con_aviso_senamhi else ""
        cuerpo = (f"🚨 ALERTA COMUNITARIA (reportes de vecinos)\n"
                  f"{quien} {PELIGRO[tipo]} {donde}.{senamhi}\n"
                  f"Aléjate del cauce ahora.\n\n{_espacio_abierto(sector_id, sector)}")
    else:
        cuerpo = (f"⚠️ AVISO DE VECINO (no confirmado)\n"
                  f"Un vecino reportó {PELIGRO[tipo]} {donde}.\n"
                  f"Aléjate del cauce y ten lista tu mochila de emergencia.")
    return f"{_simulacion(fecha)}{cuerpo}\n\n{NO_CONFIRMADO}\n{EMERGENCIAS}"


def procesar_reporte(chat_id: int, lat: float, lon: float, clasificacion: dict, fecha: str = "", ahora=None) -> dict:
    """Aplica las reglas a un reporte ya clasificado por app/vision.py y lo guarda.

    fecha: "" = reporte de verdad; "2023-03-13" = hecho en modo Repetición (usa el aviso de ese día).
    Devuelve {"estado", "nivel", "motivo", "reporte_id", "respuesta" (para quien reportó), "alerta_id",
    "avisos": [{"chat_id", "texto"}], "quebrada", "sectores"}.
    """
    sim = _simulacion(fecha)
    r = {"estado": "rechazado", "nivel": SIN_AVISO, "motivo": None, "reporte_id": None, "alerta_id": None,
         "avisos": [], "quebrada": None, "sectores": []}

    def guardar(estado, nivel, motivo, **datos):
        r.update(estado=estado, nivel=nivel, motivo=motivo)
        r["reporte_id"] = db.guardar_reporte(chat_id, estado, nivel, lat=lat, lon=lon, motivo=motivo, fecha=fecha,
                                             ahora=ahora, **datos)

    sector = h._sector_de_punto(lon, lat)
    if not sector:
        guardar("rechazado", SIN_AVISO, "fuera del distrito")
        r["respuesta"] = (f"{sim}Ese punto está fuera de Lurigancho-Chosica y VIGÍA solo cubre ese distrito. "
                          "No se avisó a nadie. " + EMERGENCIAS)
        return r
    lugar = {"sector_id": sector["id"], "sector": sector["nombre"]}

    if not clasificacion.get("ok"):
        guardar("error", SIN_AVISO, "no se pudo revisar la foto: " + str(clasificacion.get("error", ""))[:200], **lugar)
        r["respuesta"] = (f"{sim}No pude revisar tu foto en este momento (la IA no respondió). No se avisó a nadie. "
                          "Inténtalo otra vez en unos minutos. " + SI_ESTAS_CERCA)
        return r
    foto = {k: clasificacion.get(k) for k in ("tipo", "gravedad", "confianza", "descripcion", "modelo")}
    visto = f"Lo que se ve en la foto, según la IA: {foto['descripcion']}" if foto["descripcion"] else ""

    if clasificacion.get("parece_captura"):
        guardar("rechazado", SIN_AVISO, "parece captura de pantalla o foto de noticiero", **lugar, **foto)
        r["respuesta"] = (f"{sim}No puedo usar esta imagen: parece una captura de pantalla o una foto de un noticiero. "
                          "Para reportar, toma tú la foto y compártela con tu ubicación. No se avisó a nadie.")
        return r
    if foto["tipo"] == "nada":
        guardar("aceptado", SIN_AVISO, "en la foto no se ve huaico ni inundación", **lugar, **foto)
        r["respuesta"] = (f"{sim}Gracias por avisar. En la foto no se ve un huaico ni una inundación, así que no se "
                          f"avisó a nadie. {visto}\n\nSi ves o escuchas señales de huaico, aléjate del cauce. {EMERGENCIAS}")
        return r

    resumen = f"{foto['tipo']}, gravedad {foto['gravedad']}"
    abajo = h.aguas_abajo(f"{lat}, {lon}")
    if not abajo.get("encontrado"):
        motivo = f"el punto está a más de {h.MAX_DIST_REPORTE_M} m de una quebrada o río confirmado"
        guardar("aceptado", SIN_AVISO, motivo, **lugar, **foto)
        r["respuesta"] = (f"{sim}Gracias. Tu reporte quedó en el mapa como no verificado ({resumen}). No se avisó a "
                          f"otros vecinos porque {motivo}. {visto}\n\n{SI_ESTAS_CERCA}")
        return r
    quebrada_id, quebrada = abajo["quebrada"]["id"], abajo["quebrada"]["nombre"]
    sectores = abajo["sectores_aguas_abajo"]
    cauce = {"quebrada_id": quebrada_id, "quebrada": quebrada, "sectores_abajo": [s["id"] for s in sectores]}
    r["quebrada"] = quebrada

    if foto["gravedad"] not in GRAVEDADES_QUE_AVISAN:
        guardar("aceptado", SIN_AVISO, "la gravedad que se ve en la foto es baja", **lugar, **foto, **cauce)
        r["respuesta"] = (f"{sim}Gracias. Tu reporte quedó en el mapa como no verificado ({resumen}, "
                          f"{_en_el_cauce(quebrada)}). No se avisó a otros vecinos porque la gravedad que se ve en la "
                          f"foto es baja. {visto}\n\n{SI_ESTAS_CERCA}")
        return r

    # ¿Aviso de vecino o alerta comunitaria?
    otros = db.reportes_en_quebrada(quebrada_id, MINUTOS_SEGUNDO_REPORTE, fecha, ahora)
    personas = len({o["chat_id"] for o in otros} | {chat_id})
    # Cuenta el aviso del SENAMHI que sube la alerta de VIGÍA: Nivel 3 o más (en la Repetición, naranja o rojo)
    con_aviso = h.aviso_vigente(fecha=fecha).get("sube_la_alerta") is True
    nivel = ALERTA_COMUNITARIA if personas >= 2 or con_aviso else AVISO_VECINO

    if db.ultima_alerta(quebrada_id, nivel, MINUTOS_SIN_REPETIR, fecha, ahora):
        motivo = f"ya se envió un aviso de este nivel para esta quebrada hace menos de {MINUTOS_SIN_REPETIR} minutos"
        guardar("aceptado", nivel, motivo, **lugar, **foto, **cauce)
        r["respuesta"] = (f"{sim}Gracias. Tu reporte quedó en el mapa como no verificado ({resumen}, "
                          f"{_en_el_cauce(quebrada)}). No se repitió el aviso a los vecinos porque {motivo}.\n\n{SI_ESTAS_CERCA}")
        return r

    guardar("aceptado", nivel, None, **lugar, **foto, **cauce)
    nombre_de = {s["id"]: s["nombre"] for s in sectores}
    avisados = {}                      # chat_id -> sector por el que se le avisa (el primero aguas abajo)
    orden = {s["id"]: s["orden"] for s in sectores}
    for sus in sorted(db.suscriptores_de(nombre_de, fecha), key=lambda s: orden[s["sector_id"]]):
        if sus["chat_id"] != chat_id:  # a quien reportó no se le manda su propio aviso
            avisados.setdefault(sus["chat_id"], sus["sector_id"])
    r["avisos"] = [{"chat_id": c, "texto": texto_aviso(nivel, foto["tipo"], quebrada, sid, nombre_de[sid],
                                                       sid == sector["id"], personas, con_aviso, fecha)}
                   for c, sid in avisados.items()]
    r["sectores"] = [nombre_de[sid] for sid in nombre_de if sid in set(avisados.values())]
    motivo = (f"{personas} reportes de personas distintas en {MINUTOS_SEGUNDO_REPORTE} minutos" if personas >= 2
              else "un reporte con aviso del SENAMHI vigente" if con_aviso else "un reporte con gravedad media o alta")
    r["alerta_id"] = db.guardar_alerta("reporte", nivel, r["sectores"], len(avisados), r["reporte_id"], quebrada_id,
                                       quebrada, motivo, fecha, ahora)
    if avisados:
        a_quien = (f"Se avisó a {len(avisados)} {'suscriptor' if len(avisados) == 1 else 'suscriptores'} aguas abajo "
                   f"({', '.join(r['sectores'])}).")
    else:
        a_quien = "Todavía no hay suscriptores aguas abajo de ese punto, así que no se avisó a nadie."
    r["respuesta"] = (f"{sim}Gracias. Tu reporte quedó en el mapa como no verificado ({resumen}, {_en_el_cauce(quebrada)}).\n"
                      f"Nivel: {nivel} ({motivo}). {a_quien}\n\n{SI_ESTAS_CERCA}")
    return r


# ------------------------------ avisos cuando sube el nivel de alerta ------------------------------

def revisar_niveles(ahora=None) -> list:
    """Compara el nivel de alerta de hoy de cada sector con suscriptores con el último que se avisó.

    Devuelve los mensajes para los sectores donde el nivel SUBIÓ: [{"chat_id", "texto", "alerta_id"}].
    Si bajó o sigue igual no se avisa (solo se anota). Solo vale para hoy, no para el modo Repetición.
    """
    mensajes = []
    for s in db.sectores_con_suscriptores():
        a = h.alerta(s["sector_id"])
        if not a.get("encontrado") or "nivel_alerta" not in a:
            continue
        nuevo, antes = a["nivel_alerta"], db.nivel_avisado(s["sector_id"]) or "normal"
        if nuevo == antes:
            continue
        db.anotar_nivel(s["sector_id"], nuevo, ahora)
        if h.NIVELES_ALERTA.index(nuevo) < h.NIVELES_ALERTA.index(antes):
            continue
        riesgo = a["riesgo"]
        texto = (f"📣 {a['sector']}: el nivel de alerta de VIGÍA subió de \"{antes}\" a \"{nuevo}\".\n"
                 f"Motivo: {'; '.join(a['razones'])}.\n"
                 f"Riesgo del terreno: {riesgo['nivel']} (índice {riesgo['indice']} de 100, no es una probabilidad).\n\n"
                 f"Escríbeme \"¿qué hago?\" para ver las recomendaciones oficiales.\n\n{h.AVISO_LEGAL}")
        chats = sorted({x["chat_id"] for x in db.suscriptores_de([s["sector_id"]])})
        alerta_id = db.guardar_alerta("nivel", nuevo, [a["sector"]], len(chats),
                                      motivo=f"subió de {antes} a {nuevo}: {'; '.join(a['razones'])}", ahora=ahora)
        mensajes += [{"chat_id": c, "texto": texto, "alerta_id": alerta_id} for c in chats]
    return mensajes

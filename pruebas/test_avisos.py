"""Pruebas de la base de datos (app/db.py) y de las reglas de "la quebrada avisa" (app/avisos.py).

No usan Telegram ni Gemini: la clasificación de la foto se escribe a mano y la base es un archivo temporal.
"""
from datetime import datetime, timedelta

import pytest

from app import avisos, db
from app import herramientas as h

ARRIBA = (-11.9221, -76.7023)        # parte alta de la quebrada Pedregal (sector San Antonio)
LEJOS = (-12.0005, -76.8700)         # Carapongo, a más de 300 m de un cauce confirmado
FUERA = (-12.12, -77.03)             # Miraflores
T0 = datetime(2026, 12, 7, 15, 0, tzinfo=db.LIMA)
VECINA, VECINO, ABAJO_1, ABAJO_2, OTRO = 101, 102, 201, 202, 301


def foto(tipo="huaico", gravedad="alta", **extra):
    return {"ok": True, "tipo": tipo, "gravedad": gravedad, "confianza": 0.9, "parece_captura": False,
            "descripcion": "Flujo de lodo y piedras por una calle.", "modelo": "modelo-de-prueba", **extra}


@pytest.fixture
def base(monkeypatch):
    """Base vacía (la de pruebas/conftest.py) con dos suscriptores aguas abajo de Pedregal y uno en otro lado.

    Hoy no hay aviso del SENAMHI; en modo Repetición vale el aviso de verdad de marzo de 2023.
    """
    de_verdad = h.aviso_vigente
    monkeypatch.setattr(avisos.h, "aviso_vigente", lambda ubicacion="", fecha="":
                        de_verdad(ubicacion, fecha) if fecha else {"vigente_en_lurigancho": False, "sube_la_alerta": False})
    db.suscribir(ABAJO_1, "S030", "Pedregal Alto")
    db.suscribir(ABAJO_2, "S018", "La Rivera")
    db.suscribir(OTRO, "S009", "Carapongo")
    return db


def reportar(chat, punto=ARRIBA, clasificacion=None, minutos=0, fecha="", ahora=None):
    return avisos.procesar_reporte(chat, *punto, clasificacion or foto(), fecha, ahora or T0 + timedelta(minutes=minutos))


def recien():
    """La hora de verdad. La API (app/main.py) muestra los reportes de las últimas horas contando desde el reloj
    real, así que sus pruebas reportan "ahora": con la hora fija T0 dejaban de pasar al día siguiente."""
    return datetime.now(db.LIMA)


# ------------------------------ base de datos ------------------------------

def test_suscribir_y_dar_de_baja(base):
    assert db.suscribir(ABAJO_1, "S030", "Pedregal Alto") is False        # ya estaba
    assert db.suscribir(ABAJO_1, "S018", "La Rivera") is True
    assert [s["sector"] for s in db.suscripciones(ABAJO_1)] == ["La Rivera", "Pedregal Alto"]
    assert db.dar_de_baja(ABAJO_1) == 2 and db.suscripciones(ABAJO_1) == []
    assert {s["sector_id"] for s in db.sectores_con_suscriptores()} == {"S018", "S009"}


def test_la_base_no_guarda_nombres_ni_telefonos(base):
    with db.conexion() as con:
        columnas = {c["name"] for tabla in ("suscriptores", "reportes", "alertas", "chats")
                    for c in con.execute(f"PRAGMA table_info({tabla})")}
    assert not columnas & {"nombre", "usuario", "username", "telefono", "foto", "file_id"}


def test_modo_repeticion_por_chat(base):
    assert db.fecha_simulada(ABAJO_1) == ""
    db.poner_fecha_simulada(ABAJO_1, "2023-03-13")
    assert db.fecha_simulada(ABAJO_1) == "2023-03-13"
    # un aviso de verdad no le llega a quien está en una simulación, y al revés
    assert [s["chat_id"] for s in db.suscriptores_de(["S030", "S018"])] == [ABAJO_2]
    assert [s["chat_id"] for s in db.suscriptores_de(["S030", "S018"], "2023-03-13")] == [ABAJO_1]
    db.poner_fecha_simulada(ABAJO_1, "")
    assert db.fecha_simulada(ABAJO_1) == ""


# ------------------------------ sin aviso ------------------------------

def test_una_calle_seca_no_avisa_a_nadie(base):
    r = reportar(VECINA, clasificacion=foto("nada", "ninguna"))
    assert r["estado"] == "aceptado" and r["nivel"] == avisos.SIN_AVISO and r["avisos"] == [] and r["alerta_id"] is None
    assert "no se avisó a nadie" in r["respuesta"]
    assert db.reportes_recientes(ahora=T0) == []                   # "nada" no sale en el mapa
    assert len(db.reportes_recientes(solo_con_algo=False, ahora=T0)) == 1   # pero queda registrado


def test_una_captura_de_pantalla_se_rechaza(base):
    r = reportar(VECINA, clasificacion=foto(parece_captura=True))
    assert r["estado"] == "rechazado" and r["avisos"] == [] and "captura" in r["respuesta"]
    assert db.reportes_recientes(ahora=T0) == []


def test_si_gemini_no_reviso_la_foto_no_se_avisa_y_no_cuenta_para_el_limite(base):
    for _ in range(4):
        r = reportar(VECINA, clasificacion={"ok": False, "error": "Gemini no respondió (m: 429)"})
        assert r["estado"] == "error" and r["avisos"] == [] and "No se avisó a nadie" in r["respuesta"]
    assert avisos.puede_reportar(VECINA, T0)["puede"]


def test_fuera_del_distrito(base):
    r = reportar(VECINA, punto=FUERA)
    assert r["estado"] == "rechazado" and r["motivo"] == "fuera del distrito" and r["avisos"] == []


def test_lejos_de_una_quebrada_queda_en_el_mapa_pero_no_avisa(base):
    r = reportar(VECINA, punto=LEJOS)
    assert r["estado"] == "aceptado" and r["nivel"] == avisos.SIN_AVISO and r["avisos"] == []
    assert "300 m" in r["motivo"] and len(db.reportes_recientes(ahora=T0)) == 1


def test_gravedad_baja_no_avisa(base):
    r = reportar(VECINA, clasificacion=foto(gravedad="baja"))
    assert r["nivel"] == avisos.SIN_AVISO and r["avisos"] == [] and "baja" in r["respuesta"]
    assert db.reportes_recientes(ahora=T0)[0]["quebrada"] == "Quebrada Pedregal"


# ------------------------------ aviso de vecino ------------------------------

def test_un_reporte_avisa_solo_a_los_suscriptores_aguas_abajo(base):
    r = reportar(VECINA)
    assert r["nivel"] == avisos.AVISO_VECINO and r["quebrada"] == "Quebrada Pedregal"
    assert {a["chat_id"] for a in r["avisos"]} == {ABAJO_1, ABAJO_2}           # no el de Carapongo
    assert r["sectores"] == ["Pedregal Alto", "La Rivera"]                     # de arriba hacia abajo
    texto = next(a["texto"] for a in r["avisos"] if a["chat_id"] == ABAJO_1)
    assert "AVISO DE VECINO (no confirmado)" in texto and "Quebrada Pedregal" in texto
    assert "aguas arriba de tu zona (Pedregal Alto)" in texto and "115" in texto
    assert "no reemplaza al SISMATE ni a Defensa Civil" in texto
    alerta = db.alertas_recientes(ahora=T0)[0]
    assert alerta["nivel"] == avisos.AVISO_VECINO and alerta["destinatarios"] == 2 and alerta["enviados"] is None
    assert alerta["sectores"] == ["Pedregal Alto", "La Rivera"] and alerta["lat"] == ARRIBA[0]
    db.anotar_enviados(alerta["id"], 2)
    assert db.alertas_recientes(ahora=T0)[0]["enviados"] == 2


def test_ningun_mensaje_dice_evacua_ni_promete_tiempos(base):
    db.suscribir(ABAJO_1, "S031", "San Antonio")     # también suscrito al sector del propio reporte
    textos = [a["texto"] for a in reportar(VECINA)["avisos"]]
    textos += [a["texto"] for a in reportar(VECINO, minutos=5)["avisos"]]
    assert len(textos) == 4
    for t in textos:
        assert "evac" not in t.lower() and "minutos" not in t.lower() and "llegar" not in t.lower().replace("para llegar", "")
        assert "seguro" not in t.lower().replace("zona segura oficial", "")   # nunca se llama "seguro" a un lugar
    assert any("en tu zona (San Antonio) o cerca de ella" in t for t in textos)


def test_a_quien_reporta_no_le_llega_su_propio_aviso(base):
    db.suscribir(VECINA, "S030", "Pedregal Alto")
    assert VECINA not in {a["chat_id"] for a in reportar(VECINA)["avisos"]}


def test_sin_suscriptores_aguas_abajo_queda_registrado_y_lo_dice(base):
    db.dar_de_baja(ABAJO_1), db.dar_de_baja(ABAJO_2)
    r = reportar(VECINA)
    assert r["nivel"] == avisos.AVISO_VECINO and r["avisos"] == [] and "no hay suscriptores" in r["respuesta"]
    assert db.alertas_recientes(ahora=T0)[0]["destinatarios"] == 0


# ------------------------------ alerta comunitaria ------------------------------

def test_dos_personas_distintas_en_30_minutos_suben_a_alerta_comunitaria(base):
    assert reportar(VECINA)["nivel"] == avisos.AVISO_VECINO
    r = reportar(VECINO, minutos=10)
    assert r["nivel"] == avisos.ALERTA_COMUNITARIA and len(r["avisos"]) == 2
    texto = r["avisos"][0]["texto"]
    assert "ALERTA COMUNITARIA" in texto and "2 vecinos reportaron" in texto and "Aléjate del cauce ahora" in texto
    # Pedregal Alto no tiene espacio abierto con riesgo bajo a menos de 2 km: se dice, no se inventa uno
    assert "No hay un espacio abierto con riesgo bajo a menos de 2 km" in texto


def test_la_misma_persona_dos_veces_no_sube_el_nivel(base):
    reportar(VECINA)
    r = reportar(VECINA, minutos=25)
    assert r["nivel"] == avisos.AVISO_VECINO


def test_pasados_30_minutos_el_segundo_reporte_ya_no_suma(base):
    reportar(VECINA)
    assert reportar(VECINO, minutos=31)["nivel"] == avisos.AVISO_VECINO


def test_un_reporte_con_aviso_del_senamhi_es_alerta_comunitaria_y_no_dice_varios_vecinos(base, monkeypatch):
    monkeypatch.setattr(avisos.h, "aviso_vigente", lambda ubicacion="", fecha="":
                        {"vigente_en_lurigancho": True, "nivel": "Nivel 3", "sube_la_alerta": True})
    r = reportar(VECINA)
    texto = r["avisos"][0]["texto"]
    assert r["nivel"] == avisos.ALERTA_COMUNITARIA
    assert "Un vecino reportó" in texto and "SENAMHI tiene un aviso vigente" in texto and "vecinos reportaron" not in texto


def test_con_aviso_del_senamhi_de_nivel_2_un_solo_reporte_sigue_siendo_aviso_de_vecino(base, monkeypatch):
    monkeypatch.setattr(avisos.h, "aviso_vigente", lambda ubicacion="", fecha="":
                        {"vigente_en_lurigancho": True, "nivel": "Nivel 2", "sube_la_alerta": False})
    r = reportar(VECINA)
    assert r["nivel"] == avisos.AVISO_VECINO and len(r["avisos"]) == 2          # se avisa igual, con el nivel más bajo
    assert "SENAMHI tiene un aviso vigente" not in r["avisos"][0]["texto"]


def test_el_espacio_abierto_del_mensaje_sale_de_los_datos(base, monkeypatch):
    monkeypatch.setattr(avisos.h, "aviso_vigente", lambda ubicacion="", fecha="":
                        {"vigente_en_lurigancho": True, "sube_la_alerta": True})
    lugar = h.punto_seguro("Carapongo")["puntos"][0]
    texto = avisos.texto_aviso(avisos.ALERTA_COMUNITARIA, "inundación", "Río Rímac", "S009", "Carapongo", True, 1, True)
    assert f"a {round(lugar['distancia_m'])} m en línea recta" in texto and "no es un punto oficial" in texto
    assert "una posible inundación en el Río Rímac" in texto and "No cruces un cauce" in texto


# ------------------------------ salvaguardas ------------------------------

def test_la_misma_quebrada_no_repite_el_mismo_nivel_antes_de_20_minutos(base):
    assert len(reportar(VECINA)["avisos"]) == 2
    r = reportar(VECINA, minutos=10)
    assert r["avisos"] == [] and r["alerta_id"] is None and "20 minutos" in r["respuesta"]
    assert len(reportar(VECINA, minutos=21)["avisos"]) == 2        # pasado el tiempo, sí
    assert len(db.alertas_recientes(ahora=T0 + timedelta(minutes=30))) == 2


def test_subir_de_nivel_si_se_avisa_aunque_no_hayan_pasado_20_minutos(base):
    reportar(VECINA)
    assert len(reportar(VECINO, minutos=3)["avisos"]) == 2          # ahora es alerta comunitaria
    assert reportar(303, minutos=6)["avisos"] == []                 # el tercero repite nivel


def test_maximo_3_reportes_por_persona_por_hora(base):
    for minutos in (0, 5, 10):
        assert avisos.puede_reportar(VECINA, T0 + timedelta(minutes=minutos))["puede"]
        reportar(VECINA, clasificacion=foto("nada", "ninguna"), minutos=minutos)
    limite = avisos.puede_reportar(VECINA, T0 + timedelta(minutes=15))
    assert limite["puede"] is False and "3 reportes" in limite["mensaje"]
    assert avisos.puede_reportar(VECINO, T0 + timedelta(minutes=15))["puede"]       # el límite es por persona
    assert avisos.puede_reportar(VECINA, T0 + timedelta(minutes=61))["puede"]       # y por hora


# ------------------------------ modo Repetición ------------------------------

def test_un_reporte_en_simulacion_solo_avisa_a_quien_esta_en_la_misma_simulacion(base):
    db.poner_fecha_simulada(ABAJO_1, "2023-03-13")
    r = reportar(VECINA, fecha="2023-03-13")
    assert [a["chat_id"] for a in r["avisos"]] == [ABAJO_1]        # ABAJO_2 está en "hoy": no recibe el ejercicio
    assert r["nivel"] == avisos.ALERTA_COMUNITARIA                 # el 13 mar 2023 había aviso rojo del SENAMHI
    assert r["avisos"][0]["texto"].startswith("SIMULACIÓN · 13 mar 2023") and r["respuesta"].startswith("SIMULACIÓN")
    # y no se mezcla con los reportes de verdad
    assert db.reportes_recientes(ahora=T0) == [] and len(db.reportes_recientes(fecha="2023-03-13", ahora=T0)) == 1
    assert db.alertas_recientes(ahora=T0) == [] and len(db.alertas_recientes(fecha="2023-03-13", ahora=T0)) == 1


# ------------------------------ avisos cuando sube el nivel ------------------------------

def nivel_falso(niveles):
    def alerta(ubicacion, fecha=""):
        nivel = niveles.get(ubicacion, "normal")
        return {"encontrado": True, "sector": {"S030": "Pedregal Alto", "S018": "La Rivera", "S009": "Carapongo"}[ubicacion],
                "nivel_alerta": nivel, "razones": ["aviso del SENAMHI vigente (nivel 3)"] if nivel != "normal" else [],
                "riesgo": {"nivel": "alto", "indice": 86}}
    return alerta


def test_se_avisa_solo_cuando_el_nivel_sube(base, monkeypatch):
    monkeypatch.setattr(avisos.h, "alerta", nivel_falso({}))
    assert avisos.revisar_niveles(T0) == []                                   # todo normal: nada
    monkeypatch.setattr(avisos.h, "alerta", nivel_falso({"S030": "alerta alta"}))
    mensajes = avisos.revisar_niveles(T0)
    assert [m["chat_id"] for m in mensajes] == [ABAJO_1]
    assert 'subió de "normal" a "alerta alta"' in mensajes[0]["texto"] and "índice 86 de 100" in mensajes[0]["texto"]
    assert "no reemplaza las alertas oficiales" in mensajes[0]["texto"]
    assert avisos.revisar_niveles(T0) == []                                   # sigue igual: no se repite
    monkeypatch.setattr(avisos.h, "alerta", nivel_falso({}))
    assert avisos.revisar_niveles(T0) == []                                   # bajó: no se avisa
    monkeypatch.setattr(avisos.h, "alerta", nivel_falso({"S030": "alerta alta"}))
    assert len(avisos.revisar_niveles(T0)) == 1                               # volvió a subir: sí
    alerta = db.alertas_recientes(ahora=T0)[0]
    assert alerta["origen"] == "nivel" and alerta["sectores"] == ["Pedregal Alto"] and alerta["destinatarios"] == 1


# ------------------------------ lo que ven la web y el asistente ------------------------------

def test_la_api_publica_el_punto_aproximado_y_nunca_el_chat(base):
    from app import main
    reportar(VECINA, ahora=recien())
    reportes = main.reportes()["reportes"]
    assert len(reportes) == 1 and reportes[0]["estado"] == "no verificado" and reportes[0]["aviso"] == avisos.AVISO_VECINO
    assert (reportes[0]["lat"], reportes[0]["lon"]) == (-11.922, -76.702)          # redondeado: unos 100 m
    linea = main.alertas()["alertas"]
    assert linea[0]["sectores"] == ["Pedregal Alto", "La Rivera"] and linea[0]["suscriptores_avisados"] == 2
    assert linea[0]["reporte"]["lat"] == -11.922
    texto = str(main.reportes()) + str(main.alertas())
    assert str(VECINA) not in texto and "chat" not in texto
    assert main.reportes(modo="repeticion_2023")["reportes"] == []                 # los de verdad no salen en la simulación


def test_el_recorrido_de_un_reporte_sale_sin_el_punto_exacto(base):
    from app import main
    reportar(VECINA, ahora=recien())
    numero = main.reportes()["reportes"][0]["id"]
    assert set(main.reportes()["reportes"][0]["sectores_aguas_abajo"]) >= {"S030", "S018"}
    r = main.recorrido_de_reporte(numero)
    assert r["encontrado"] and r["quebrada"]["nombre"] == "Quebrada Pedregal" and len(r["recorrido"]["coordinates"]) > 5
    assert {"Pedregal Alto", "La Rivera"} <= {s["nombre"] for s in r["sectores_aguas_abajo"]}
    assert r["punto"] == {"lat": -11.922, "lon": -76.702, "sector": "San Antonio"}       # el aproximado
    assert "-11.9221" not in str(r["punto"]) and "distancia_al_cauce_m" not in r["punto"]
    with pytest.raises(main.HTTPException):
        main.recorrido_de_reporte(numero + 99)                                     # no existe
    with pytest.raises(main.HTTPException):                                        # una captura de pantalla: rechazado
        main.recorrido_de_reporte(reportar(VECINO, clasificacion=foto(parece_captura=True))["reporte_id"])
    lejos = main.recorrido_de_reporte(reportar(VECINO, LEJOS)["reporte_id"])       # sin cauce cerca: no hay recorrido
    assert lejos["encontrado"] is False and "recorrido" not in lejos


def test_el_asistente_ve_los_reportes_del_sector_y_los_de_aguas_arriba(base):
    reportar(VECINA)                                                  # en San Antonio, sobre la quebrada Pedregal
    ahora = T0 + timedelta(minutes=12)
    abajo = h.reportes_cercanos("La Rivera", ahora=ahora)
    assert abajo["cantidad"] == 1 and abajo["reportes"][0]["donde"].startswith("aguas arriba")
    assert abajo["reportes"][0]["hace_minutos"] == 12 and abajo["reportes"][0]["estado"] == "no verificado"
    assert h.reportes_cercanos("San Antonio", ahora=ahora)["reportes"][0]["donde"] == "en este sector"
    assert h.reportes_cercanos("Carapongo", ahora=ahora)["cantidad"] == 0          # otra parte del distrito
    assert h.reportes_cercanos("La Rivera", ahora=T0 + timedelta(hours=25))["cantidad"] == 0   # ya pasó un día
    assert h.reportes_cercanos("La Rivera", fecha="2023-03-13", ahora=ahora)["cantidad"] == 0  # no es de esa simulación
    assert "chat_id" not in str(abajo) and str(VECINA) not in str(abajo)

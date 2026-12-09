"""Pruebas del bot (bot/bot.py) sin Telegram ni Gemini: los mensajes, el bot y la IA son de mentira.

La base es la temporal de pruebas/conftest.py. Probar con Telegram de verdad: uv run python bot/bot.py
"""
import asyncio
from types import SimpleNamespace

import pytest
from telegram.error import Forbidden

from app import avisos, db
from bot import bot

ARRIBA = (-11.9221, -76.7023)        # parte alta de la quebrada Pedregal
VECINA, ABAJO_1, ABAJO_2 = 101, 201, 202


class BotFalso:
    """Guarda lo que el bot habría enviado a otros chats."""
    def __init__(self, bloqueado_por=()):
        self.enviados, self.bloqueado_por = [], set(bloqueado_por)

    async def send_message(self, chat_id, texto, **_):
        if chat_id in self.bloqueado_por:
            raise Forbidden("bot was blocked by the user")
        self.enviados.append((chat_id, texto))

    async def send_chat_action(self, *_, **__):
        pass

    async def get_file(self, archivo):
        async def descargar():
            return bytearray(b"bytes de la foto " + archivo.encode())
        return SimpleNamespace(download_as_bytearray=descargar)


class Chat:
    """Un chat de mentira: manda mensajes al bot y guarda lo que el bot le contesta."""
    def __init__(self, chat_id, telegram=None):
        self.id, self.respuestas, self.teclados = chat_id, [], []
        self.contexto = SimpleNamespace(args=[], chat_data={}, bot=telegram or BotFalso())

    def _mandar(self, manejador, args=(), **mensaje):
        async def reply_text(texto, **opciones):
            self.respuestas.append(texto)
            self.teclados.append(opciones.get("reply_markup"))
        campos = {"text": None, "photo": None, "location": None, "forward_origin": None, **mensaje}
        msg = SimpleNamespace(reply_text=reply_text, **campos)
        self.contexto.args = list(args)
        asyncio.run(manejador(SimpleNamespace(effective_message=msg, effective_chat=SimpleNamespace(id=self.id)),
                              self.contexto))
        return self.respuestas[-1] if self.respuestas else None

    def comando(self, manejador, *args):
        return self._mandar(manejador, args)

    def escribe(self, texto):
        return self._mandar(bot.texto, text=texto)

    def manda_foto(self, reenviada=False):
        return self._mandar(bot.foto, photo=[SimpleNamespace(file_id="chica"), SimpleNamespace(file_id="grande")],
                            forward_origin="otro chat" if reenviada else None)

    def manda_ubicacion(self, punto=ARRIBA, reenviada=False):
        return self._mandar(bot.ubicacion, location=SimpleNamespace(latitude=punto[0], longitude=punto[1]),
                            forward_origin="otro chat" if reenviada else None)


@pytest.fixture
def ia(monkeypatch):
    """La clasificación de fotos es de mentira (por defecto ve un huaico grave) y hoy no hay aviso del SENAMHI."""
    vio = {"ok": True, "tipo": "huaico", "gravedad": "alta", "confianza": 0.9, "parece_captura": False,
           "descripcion": "Flujo de lodo y piedras por una calle.", "modelo": "modelo-de-prueba"}
    recibidas = []
    monkeypatch.setattr(bot, "clasificar_foto", lambda datos: recibidas.append(datos) or dict(vio))
    de_verdad = avisos.h.aviso_vigente       # en modo Repetición vale el aviso de verdad de marzo de 2023
    monkeypatch.setattr(avisos.h, "aviso_vigente", lambda ubicacion="", fecha="": de_verdad(ubicacion, fecha) if fecha
                        else {**de_verdad(ubicacion), "vigente_en_lurigancho": False, "sube_la_alerta": False,
                              "desactualizado": False})
    db.suscribir(ABAJO_1, "S030", "Pedregal Alto")
    db.suscribir(ABAJO_2, "S018", "La Rivera")
    return SimpleNamespace(vio=vio, recibidas=recibidas)


# ------------------------------ textos ------------------------------

def test_la_respuesta_del_asistente_pasa_a_html_de_telegram():
    t = bot.a_html("**Pedregal Alto**: riesgo *alto* <script>\n- uno\n- dos [INDECI](https://www.gob.pe/x?a=1&b=2)")
    assert t == ('<b>Pedregal Alto</b>: riesgo <i>alto</i> &lt;script&gt;\n• uno\n'
                 '• dos <a href="https://www.gob.pe/x?a=1&amp;b=2">INDECI</a>')


def test_los_mensajes_largos_se_parten_sin_cortar_lineas():
    partes = bot.partir("\n".join(f"línea {i} " + "x" * 90 for i in range(100)), limite=1000)
    assert len(partes) > 5 and all(len(p) <= 1000 for p in partes)
    assert "\n".join(partes).count("línea") == 100
    assert all(len(p) <= 50 for p in bot.partir("palabra " * 40, limite=50))     # una sola línea enorme


def test_el_pie_trae_fuentes_con_hora_numeros_dudosos_y_aviso_legal():
    pie = bot.pie_del_asistente({"fuentes": [{"fuente": "SENAMHI <aviso>", "url": "https://senamhi.gob.pe/x", "hora_dato": "6 dic 2026, 13:00"}],
                                 "numeros_por_revisar": ["10100"], "aviso_legal": "No reemplaza las alertas oficiales."})
    assert '<a href="https://senamhi.gob.pe/x">SENAMHI &lt;aviso&gt;</a> · dato: 6 dic 2026, 13:00' in pie
    assert "Revisa este número en las fuentes: 10100" in pie and "No reemplaza las alertas oficiales." in pie


def test_el_resumen_de_alerta_no_usa_porcentaje_y_cita_la_hora():
    t = bot.resumen_alerta("Pedregal")
    assert "Pedregal Alto" in t and "índice 86 de 100" in t and "86 %" not in t and "no una probabilidad" in t
    assert "Dato:" in t and "no reemplaza las alertas oficiales" in t
    assert bot.resumen_alerta("S030", "2023-03-13").startswith("SIMULACIÓN · 13 mar 2023")
    assert "ALERTA ALTA" in bot.resumen_alerta("S030", "2023-03-13")
    assert "No encontré" in bot.resumen_alerta("Miraflores")


# ------------------------------ suscripción ------------------------------

def test_suscribir_por_nombre_y_darse_de_baja():
    chat = Chat(VECINA)
    respuesta = chat.comando(bot.suscribir, "Pedregal")
    assert "Listo" in respuesta and "Pedregal Alto" in respuesta and "Nivel de alerta" in respuesta
    assert [s["sector_id"] for s in db.suscripciones(VECINA)] == ["S030"]
    assert "Ya estabas suscrito" in chat.comando(bot.suscribir, "Pedregal Alto")
    assert "Ya no recibirás avisos" in chat.comando(bot.baja) and db.suscripciones(VECINA) == []


def test_el_enlace_o_el_qr_de_un_sector_de_la_web_suscribe_al_entrar():
    chat = Chat(VECINA)
    respuesta = chat.comando(bot.start, "s_S030")            # t.me/<bot>?start=s_S030
    assert chat.respuestas[0] == bot.BIENVENIDA and "Listo" in respuesta and "Pedregal Alto" in respuesta
    assert [s["sector_id"] for s in db.suscripciones(VECINA)] == ["S030"]
    # Un /start normal, o con algo que no es un id de sector, solo saluda
    otro = Chat(ABAJO_1)
    assert otro.comando(bot.start) == bot.BIENVENIDA
    assert otro.comando(bot.start, "s_Pedregal") == bot.BIENVENIDA and otro.comando(bot.start, "s_S999") == bot.BIENVENIDA
    assert db.suscripciones(ABAJO_1) == []


def test_suscribir_sin_nombre_pregunta_y_acepta_la_ubicacion_o_el_texto():
    chat = Chat(VECINA)
    assert "¿De qué zona" in chat.comando(bot.suscribir) and chat.teclados[-1] is bot.PEDIR_UBICACION
    chat.manda_ubicacion()
    assert [s["sector"] for s in db.suscripciones(VECINA)] == ["San Antonio"]
    chat.comando(bot.suscribir)
    chat.escribe("vivo en Carapongo")
    assert {s["sector"] for s in db.suscripciones(VECINA)} == {"San Antonio", "Carapongo"}


def test_un_lugar_demasiado_amplio_no_se_adivina():
    chat = Chat(VECINA)
    assert "abarca muchos sectores" in chat.comando(bot.suscribir, "Chosica") and db.suscripciones(VECINA) == []


def test_una_ubicacion_suelta_no_suscribe_ni_reporta(ia):
    chat = Chat(VECINA)
    respuesta = chat.manda_ubicacion()
    assert "San Antonio" in respuesta and "/suscribir" in respuesta
    assert db.suscripciones(VECINA) == [] and ia.recibidas == [] and db.reportes_recientes(solo_con_algo=False) == []


# ------------------------------ la quebrada avisa ------------------------------

def test_foto_y_ubicacion_avisan_a_los_suscriptores_aguas_abajo(ia):
    chat = Chat(VECINA)
    assert "comparte la ubicación" in chat.manda_foto() and chat.teclados[-1] is bot.PEDIR_UBICACION
    respuesta = chat.manda_ubicacion()
    assert ia.recibidas == [b"bytes de la foto grande"]                    # a la IA va solo la foto (la más grande)
    assert "no verificado" in respuesta and "aviso de vecino" in respuesta and "Se avisó a 2 suscriptores" in respuesta
    enviados = chat.contexto.bot.enviados
    assert {c for c, _ in enviados} == {ABAJO_1, ABAJO_2}
    assert all("AVISO DE VECINO (no confirmado)" in t and "Quebrada Pedregal" in t for _, t in enviados)
    assert db.alertas_recientes()[0]["enviados"] == 2
    assert "foto" not in chat.contexto.chat_data                           # la foto ya se usó


def test_una_foto_reenviada_se_rechaza_y_no_gasta_la_ia(ia):
    chat = Chat(VECINA)
    assert "No uso fotos reenviadas" in chat.manda_foto(reenviada=True)
    chat.manda_ubicacion()                                                 # se toma como ubicación suelta
    assert ia.recibidas == [] and chat.contexto.bot.enviados == [] and db.alertas_recientes() == []


def test_una_calle_seca_no_avisa_a_nadie(ia):
    ia.vio.update(tipo="nada", gravedad="ninguna")
    chat = Chat(VECINA)
    chat.manda_foto()
    assert "no se avisó a nadie" in chat.manda_ubicacion()
    assert chat.contexto.bot.enviados == [] and db.alertas_recientes() == []


def test_si_la_ia_no_responde_no_se_avisa_a_nadie(ia, monkeypatch):
    monkeypatch.setattr(bot, "clasificar_foto", lambda datos: {"ok": False, "error": "Gemini no respondió (m: 429)"})
    chat = Chat(VECINA)
    chat.manda_foto()
    respuesta = chat.manda_ubicacion()
    assert "No pude revisar tu foto" in respuesta and "115" in respuesta and chat.contexto.bot.enviados == []


def test_una_foto_sin_ubicacion_en_10_minutos_ya_no_cuenta(ia, monkeypatch):
    chat = Chat(VECINA)
    chat.manda_foto()
    ahora = bot.time.time()
    monkeypatch.setattr(bot.time, "time", lambda: ahora + 11 * 60)
    chat.manda_ubicacion()
    assert ia.recibidas == [] and chat.contexto.bot.enviados == []


def test_el_cuarto_reporte_de_la_hora_se_frena_antes_de_gastar_la_ia(ia):
    chat = Chat(VECINA)
    for _ in range(3):
        chat.manda_foto()
        chat.manda_ubicacion()
    assert "máximo es 3" in chat.manda_foto() and len(ia.recibidas) == 3


def test_si_un_vecino_bloqueo_al_bot_los_demas_igual_reciben_el_aviso(ia):
    chat = Chat(VECINA, BotFalso(bloqueado_por=[ABAJO_1]))
    chat.manda_foto()
    chat.manda_ubicacion()
    assert [c for c, _ in chat.contexto.bot.enviados] == [ABAJO_2]
    alerta = db.alertas_recientes()[0]
    assert alerta["destinatarios"] == 2 and alerta["enviados"] == 1


def test_un_ejercicio_en_modo_repeticion_no_le_llega_a_quien_esta_en_hoy(ia):
    chat = Chat(VECINA)
    assert "SIMULACIÓN activada: 13 mar 2023" in "\n".join([chat.comando(bot.repeticion, "13")] + chat.respuestas)
    Chat(ABAJO_1).comando(bot.repeticion, "2023-03-13")                    # ABAJO_2 se queda en hoy
    chat.manda_foto()
    assert chat.manda_ubicacion().startswith("SIMULACIÓN · 13 mar 2023")
    assert [c for c, _ in chat.contexto.bot.enviados] == [ABAJO_1]
    assert chat.contexto.bot.enviados[0][1].startswith("SIMULACIÓN · 13 mar 2023")
    assert "volvimos a hoy" in chat.comando(bot.hoy) and db.fecha_simulada(VECINA) == ""
    assert "No tengo ese día" in chat.comando(bot.repeticion, "25")


# ------------------------------ preguntas al asistente ------------------------------

def test_una_pregunta_la_responde_el_asistente_con_fuentes_y_recuerda_la_conversacion(monkeypatch):
    pedidos = []

    def responder(mensajes, fecha=""):
        pedidos.append((mensajes, fecha))
        return {"ok": True, "texto": "**Pedregal Alto**: índice 86 de 100.", "numeros_por_revisar": [],
                "fuentes": [{"fuente": "Modelo de riesgo de VIGÍA", "url": None, "hora_dato": "1 dic 2026, 23:15"}],
                "aviso_legal": "VIGÍA no reemplaza las alertas oficiales."}
    monkeypatch.setattr(bot.asistente, "responder", responder)
    chat = Chat(VECINA)
    respuesta = chat.escribe("Vivo en Pedregal, ¿qué riesgo hay?")
    assert respuesta.startswith("<b>Pedregal Alto</b>: índice 86 de 100.")
    assert "Modelo de riesgo de VIGÍA · dato: 1 dic 2026, 23:15" in respuesta and "no reemplaza" in respuesta
    chat.escribe("¿y qué hago?")
    assert [m["rol"] for m in pedidos[1][0]] == ["usuario", "asistente", "usuario"] and pedidos[1][1] == ""
    db.poner_fecha_simulada(VECINA, "2023-03-13")
    chat.escribe("¿y ahora?")
    assert pedidos[2][1] == "2023-03-13"                                   # la fecha la pone el bot, no la persona


def test_si_gemini_no_responde_el_bot_da_los_telefonos_y_no_guarda_la_pregunta(monkeypatch):
    monkeypatch.setattr(bot.asistente, "responder", lambda mensajes, fecha="": {"ok": False, "texto": bot.asistente.SIN_GEMINI})
    chat = Chat(VECINA)
    assert "115" in chat.escribe("¿Qué riesgo tiene Quirio?") and chat.contexto.chat_data["conversacion"] == []


# ------------------------------ revisión automática ------------------------------

def test_la_revision_periodica_actualiza_los_datos_y_avisa_si_subio_el_nivel(monkeypatch):
    db.suscribir(ABAJO_1, "S030", "Pedregal Alto")
    corridas = []
    monkeypatch.setattr(bot.actualizar, "actualizar", lambda: corridas.append(1) or {"aviso del SENAMHI": "al día"})
    monkeypatch.setattr(avisos.h, "alerta", lambda ubicacion, fecha="": {
        "encontrado": True, "sector": "Pedregal Alto", "nivel_alerta": "alerta alta",
        "razones": ["aviso del SENAMHI vigente (nivel 3)"], "riesgo": {"nivel": "alto", "indice": 86}})
    telegram = BotFalso()
    asyncio.run(bot.revision_periodica(SimpleNamespace(bot=telegram)))
    assert corridas == [1] and [c for c, _ in telegram.enviados] == [ABAJO_1]
    assert 'subió de "normal" a "alerta alta"' in telegram.enviados[0][1]
    assert db.alertas_recientes()[0]["enviados"] == 1
    asyncio.run(bot.revision_periodica(SimpleNamespace(bot=telegram)))     # media hora después, sin cambios
    assert len(telegram.enviados) == 1

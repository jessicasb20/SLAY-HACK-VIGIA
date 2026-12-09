"""Pruebas de POST /api/reportar (app/reportes_web.py): reportar con foto desde la web con sesión de Google.

No usan internet: la verificación del token de Google, la clasificación de la foto (Gemini) y el envío por
Telegram están reemplazados. La aplicación de prueba solo tiene este router, así no depende de app/main.py.
Al final se prueba la verificación de verdad (la librería de Google) con una llave fabricada aquí mismo.
"""
import io
import json
import logging
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from google.auth import crypt, jwt
from google.auth import exceptions as errores_google
from PIL import Image

from app import avisos, db, reportes_web
from app import herramientas as h

ARRIBA = (-11.9221, -76.7023)        # parte alta de la quebrada Pedregal (sector San Antonio)
FUERA = (-12.12, -77.03)             # Miraflores
CLIENTE = "1234567890-prueba.apps.googleusercontent.com"
# La "vecina" que inicia sesión. Nada de esto puede quedar en la base, en la respuesta ni en los registros
SUB, CORREO, NOMBRE = "109876543210987654321", "vecina.de.prueba@gmail.com", "Rosa Quispe Mamani"
ABAJO, EN_SIMULACION = 201, 202      # chats de Telegram suscritos aguas abajo


def imagen(formato="JPEG", lado=64) -> bytes:
    salida = io.BytesIO()
    Image.new("RGB", (lado, lado), (120, 90, 60)).save(salida, formato)
    return salida.getvalue()


def clasificacion(tipo="huaico", gravedad="alta", **extra):
    return {"ok": True, "tipo": tipo, "gravedad": gravedad, "confianza": 0.9, "parece_captura": False,
            "descripcion": "Flujo de lodo y piedras por una calle.", "modelo": "modelo-de-prueba", **extra}


def datos_de_google(sub=SUB, **cambios):
    """Lo que trae un ID token de Google ya verificado."""
    return {"iss": "https://accounts.google.com", "aud": CLIENTE, "sub": sub, "email": CORREO, "email_verified": True,
            "name": NOMBRE, "given_name": "Rosa", "picture": "https://lh3.googleusercontent.com/a/foto-de-rosa", **cambios}


def verificador_de_mentira(token: str) -> dict:
    if token == "token-bueno":
        return datos_de_google()
    if token.startswith("persona-"):                       # otras cuentas de Google
        return datos_de_google(sub="2000000000000000000" + token[-2:])
    if token == "token-sin-correo-verificado":
        return datos_de_google(email_verified=False)
    if token == "token-de-otro-emisor":
        raise errores_google.GoogleAuthError("Wrong issuer.")
    if token == "google-no-responde":
        raise errores_google.TransportError("Could not fetch certificates")
    raise ValueError("Token expired, wrong audience or bad signature")


@pytest.fixture
def web(monkeypatch):
    """Cliente del API con Google, Gemini y Telegram de mentira, y un suscriptor en Pedregal Alto (aguas abajo)."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENTE)
    monkeypatch.setattr(reportes_web, "verificar_token", verificador_de_mentira)
    w = SimpleNamespace(foto=clasificacion(), fotos_revisadas=[], mensajes=[], llegan=True)

    def clasificar(datos):
        w.fotos_revisadas.append(datos)
        return w.foto

    def enviar(mensajes):
        w.mensajes.extend(mensajes)
        return {m["alerta_id"]: (len(mensajes) if w.llegan else 0) for m in mensajes}

    monkeypatch.setattr(reportes_web.vision, "clasificar_foto", clasificar)
    monkeypatch.setattr(reportes_web.telegram, "enviar", enviar)
    # Hoy no hay aviso del SENAMHI; en modo Repetición vale el aviso de verdad de marzo de 2023
    de_verdad = h.aviso_vigente
    monkeypatch.setattr(avisos.h, "aviso_vigente", lambda ubicacion="", fecha="":
                        de_verdad(ubicacion, fecha) if fecha else {"vigente_en_lurigancho": False, "sube_la_alerta": False})
    reportes_web._fotos_por_ip.clear()
    reportes_web._en_curso.clear()
    db.suscribir(ABAJO, "S030", "Pedregal Alto")
    w.cliente = cliente_del_api()
    return w


def cliente_del_api() -> TestClient:
    """Una aplicación mínima que solo tiene el router de los reportes web."""
    aplicacion = FastAPI()
    aplicacion.include_router(reportes_web.router)
    return TestClient(aplicacion)


def reportar(web, token="token-bueno", punto=ARRIBA, foto=None, tipo="image/jpeg", fecha="", cabeceras=None):
    if cabeceras is None:
        cabeceras = {"Authorization": f"Bearer {token}"} if token else {}
    return web.cliente.post("/api/reportar", params={"lat": punto[0], "lon": punto[1], "fecha": fecha},
                            content=imagen() if foto is None else foto, headers={"Content-Type": tipo, **cabeceras})


def reportes_guardados() -> int:
    with db.conexion() as con:
        return con.execute("SELECT COUNT(*) AS n FROM reportes").fetchone()["n"]


def todo_lo_guardado() -> str:
    """Todas las filas de todas las tablas de la base, como texto."""
    with db.conexion() as con:
        tablas = [f["name"] for f in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return json.dumps({t: [dict(f) for f in con.execute(f"SELECT * FROM {t}")] for t in tablas},
                          ensure_ascii=False, default=str)


# ------------------------------ quién puede reportar ------------------------------

@pytest.mark.parametrize("valor", [None, "", "pega_aqui_tu_client_id"])
def test_sin_client_id_de_google_responde_503(web, monkeypatch, valor):
    if valor is None:
        monkeypatch.delenv("GOOGLE_CLIENT_ID")
    else:
        monkeypatch.setenv("GOOGLE_CLIENT_ID", valor)
    r = reportar(web)
    assert r.status_code == 503 and "GOOGLE_CLIENT_ID" in r.json()["detail"] and "115" in r.json()["detail"]
    assert web.fotos_revisadas == [] and reportes_guardados() == 0


@pytest.mark.parametrize("cabeceras", [
    {},                                                       # sin iniciar sesión
    {"Authorization": "token-bueno"},                         # sin "Bearer"
    {"Authorization": "Basic dXN1YXJpbzpjbGF2ZQ=="},
    {"Authorization": "Bearer token-vencido"},
    {"Authorization": "Bearer token-de-otra-aplicacion"},
    {"Authorization": "Bearer token-de-otro-emisor"},
    {"Authorization": "Bearer token-sin-correo-verificado"},
])
def test_sin_sesion_valida_responde_401_y_no_gasta_gemini(web, cabeceras):
    r = reportar(web, cabeceras=cabeceras)
    assert r.status_code == 401 and "Google" in r.json()["detail"]
    assert web.fotos_revisadas == [] and web.mensajes == [] and reportes_guardados() == 0


def test_si_google_no_responde_es_503_y_no_un_401(web):
    r = reportar(web, token="google-no-responde")
    assert r.status_code == 503 and "115" in r.json()["detail"]
    assert web.fotos_revisadas == [] and reportes_guardados() == 0


def test_la_persona_es_un_numero_negativo_que_no_es_el_de_google():
    persona = reportes_web.persona_de(SUB)
    assert persona < 0 and persona == reportes_web.persona_de(SUB)          # negativo y siempre el mismo
    assert persona != reportes_web.persona_de(SUB[:-1] + "2")
    assert -2 ** 63 < persona and SUB not in str(persona) and str(abs(persona)) not in SUB


# ------------------------------ el reporte ------------------------------

def test_un_reporte_desde_la_web_avisa_al_suscriptor_aguas_abajo(web):
    r = reportar(web)
    assert r.status_code == 200
    d = r.json()
    assert d["estado"] == "aceptado" and d["nivel"] == avisos.AVISO_VECINO and d["hubo_aviso"] is True
    assert d["motivo"] == "un reporte con gravedad media o alta"
    assert d["quebrada"] == "Quebrada Pedregal" and d["sectores"] == ["Pedregal Alto"]
    assert d["destinatarios"] == 1 and d["avisados"] == 1
    assert d["foto"] == {"tipo": "huaico", "gravedad": "alta", "descripcion": "Flujo de lodo y piedras por una calle."}
    assert d["repeticion"] is False and d["fecha_simulada"] is None and d["aviso_legal"] == h.AVISO_LEGAL
    assert "no verificado" in d["respuesta"] and "aviso de vecino" in d["respuesta"]
    assert set(d) == {"estado", "nivel", "motivo", "reporte_id", "quebrada", "sectores", "hubo_aviso", "destinatarios",
                      "avisados", "foto", "respuesta", "repeticion", "fecha_simulada", "aviso_legal"}

    # A Gemini fue la foto tal cual y nada más; por Telegram salió el aviso para el suscriptor
    assert web.fotos_revisadas == [imagen()]
    assert [m["chat_id"] for m in web.mensajes] == [ABAJO]
    assert "AVISO DE VECINO (no confirmado)" in web.mensajes[0]["texto"] and "Pedregal Alto" in web.mensajes[0]["texto"]

    # En la base: el reporte a nombre del número de la persona, y a cuántos les llegó el aviso
    guardado = db.reporte(d["reporte_id"])
    assert guardado["chat_id"] == reportes_web.persona_de(SUB) and guardado["chat_id"] < 0
    assert (guardado["lat"], guardado["lon"]) == ARRIBA and guardado["estado"] == "aceptado"
    alerta = db.alertas_recientes()[0]
    assert alerta["id"] == web.mensajes[0]["alerta_id"] and alerta["reporte_id"] == d["reporte_id"]
    assert alerta["destinatarios"] == 1 and alerta["enviados"] == 1


def test_si_telegram_no_entrega_el_aviso_se_dice_y_se_anota(web):
    web.llegan = False                                    # por ejemplo: falta el token del bot o la persona lo bloqueó
    d = reportar(web).json()
    assert d["hubo_aviso"] is True and d["destinatarios"] == 1 and d["avisados"] == 0
    assert db.alertas_recientes()[0]["enviados"] == 0


def test_sin_suscriptores_aguas_abajo_no_se_llama_a_telegram(web):
    db.dar_de_baja(ABAJO)
    d = reportar(web).json()
    assert d["nivel"] == avisos.AVISO_VECINO and d["hubo_aviso"] is True
    assert d["destinatarios"] == 0 and d["avisados"] == 0 and d["sectores"] == [] and web.mensajes == []


def test_una_foto_donde_no_se_ve_nada_no_avisa(web):
    web.foto = clasificacion("nada", "ninguna", descripcion="Una calle seca.")
    d = reportar(web).json()
    assert d["estado"] == "aceptado" and d["nivel"] == avisos.SIN_AVISO and d["hubo_aviso"] is False
    assert d["motivo"] == "en la foto no se ve huaico ni inundación" and d["foto"]["tipo"] == "nada"
    assert d["avisados"] == 0 and web.mensajes == [] and db.alertas_recientes() == []


def test_una_captura_de_pantalla_se_rechaza(web):
    web.foto = clasificacion(parece_captura=True)
    d = reportar(web).json()
    assert d["estado"] == "rechazado" and "captura" in d["motivo"] and d["hubo_aviso"] is False
    assert web.mensajes == [] and db.reportes_recientes() == []


def test_fuera_del_distrito_se_rechaza_sin_gastar_gemini(web):
    r = reportar(web, punto=FUERA)
    d = r.json()
    assert r.status_code == 200 and d["estado"] == "rechazado" and d["motivo"] == "fuera del distrito"
    assert d["foto"] is None and d["quebrada"] is None and d["avisados"] == 0
    assert web.fotos_revisadas == [] and web.mensajes == []


def test_si_la_ia_no_pudo_revisar_la_foto_no_se_avisa(web):
    web.foto = {"ok": False, "error": "Gemini no respondió (m: 429)"}
    r = reportar(web)
    d = r.json()
    assert r.status_code == 200 and d["estado"] == "error" and d["foto"] is None and d["hubo_aviso"] is False
    assert "No se avisó a nadie" in d["respuesta"] and web.mensajes == []
    assert avisos.puede_reportar(reportes_web.persona_de(SUB))["puede"]        # no cuenta para el límite


def test_no_se_repite_un_aviso_reciente_de_la_misma_quebrada(web):
    assert reportar(web).json()["avisados"] == 1
    d = reportar(web).json()                              # la misma persona, minutos después
    assert d["estado"] == "aceptado" and d["nivel"] == avisos.AVISO_VECINO and d["hubo_aviso"] is False
    assert "hace menos de" in d["motivo"] and d["avisados"] == 0 and len(web.mensajes) == 1


def test_dos_personas_distintas_suben_a_alerta_comunitaria(web):
    assert reportar(web).json()["nivel"] == avisos.AVISO_VECINO
    d = reportar(web, token="persona-02").json()
    assert d["nivel"] == avisos.ALERTA_COMUNITARIA and d["motivo"].startswith("2 reportes de personas distintas")
    assert "ALERTA COMUNITARIA" in web.mensajes[-1]["texto"]


# ------------------------------ límites ------------------------------

def test_limite_de_reportes_por_persona(web):
    for _ in range(avisos.MAX_REPORTES_POR_HORA):
        assert reportar(web).status_code == 200
    r = reportar(web)
    assert r.status_code == 429 and "115" in r.json()["detail"]
    assert len(web.fotos_revisadas) == avisos.MAX_REPORTES_POR_HORA         # la cuarta foto no llegó a Gemini
    assert reportar(web, token="persona-02").status_code == 200             # otra persona sí puede


def test_limite_de_fotos_por_conexion(web, monkeypatch):
    monkeypatch.setattr(reportes_web, "MAX_FOTOS_POR_IP_POR_HORA", 2)
    assert reportar(web, token="persona-01").status_code == 200
    assert reportar(web, token="persona-02").status_code == 200
    r = reportar(web, token="persona-03")                  # tercera cuenta desde la misma conexión
    assert r.status_code == 429 and "conexión" in r.json()["detail"] and len(web.fotos_revisadas) == 2
    # pasada una hora la misma conexión puede otra vez
    (ip, fotos), = reportes_web._fotos_por_ip.items()
    reportes_web._fotos_por_ip[ip] = deque(hora - 3700 for hora in fotos)
    assert reportar(web, token="persona-03").status_code == 200


def test_no_se_revisan_dos_fotos_de_la_misma_persona_a_la_vez(web):
    reportes_web._en_curso.add(reportes_web.persona_de(SUB))
    assert reportar(web).status_code == 429 and web.fotos_revisadas == []
    reportes_web._en_curso.clear()
    assert reportar(web).status_code == 200
    assert reportes_web._en_curso == set()                 # al terminar se libera


def test_una_imagen_demasiado_grande_se_rechaza(web, monkeypatch):
    monkeypatch.setattr(reportes_web, "MAX_BYTES", 300)
    grande = imagen(lado=400)
    assert len(grande) > 300
    assert reportar(web, foto=grande).status_code == 413
    # también cuando el navegador no dice el tamaño por adelantado (envío por trozos)
    r = web.cliente.post("/api/reportar", params={"lat": ARRIBA[0], "lon": ARRIBA[1]},
                         content=iter([grande[:200], grande[200:]]),
                         headers={"Content-Type": "image/jpeg", "Authorization": "Bearer token-bueno"})
    assert r.status_code == 413 and "MB" in r.json()["detail"]
    assert web.fotos_revisadas == [] and reportes_guardados() == 0


def test_una_imagen_con_demasiados_pixeles_se_rechaza(web, monkeypatch):
    monkeypatch.setattr(reportes_web, "MAX_PIXELES", 1000)
    assert reportar(web, foto=imagen("PNG", lado=64)).status_code == 413
    assert web.fotos_revisadas == []


@pytest.mark.parametrize("tipo, foto", [
    ("text/plain", imagen()),                              # el navegador dice que no es una imagen
    ("application/octet-stream", imagen()),
    ("image/jpeg", b"esto no es una foto, es un texto cualquiera"),
    ("image/jpeg", imagen("GIF")),                         # imagen de verdad, pero de un formato que no se acepta
    ("image/gif", imagen("GIF")),
])
def test_lo_que_no_es_una_foto_se_rechaza(web, tipo, foto):
    assert reportar(web, tipo=tipo, foto=foto).status_code == 415
    assert web.fotos_revisadas == [] and reportes_guardados() == 0


@pytest.mark.parametrize("tipo, formato", [("image/jpeg", "JPEG"), ("image/png", "PNG"), ("image/webp", "WEBP"),
                                           ("image/jpeg; charset=binary", "JPEG")])
def test_se_aceptan_jpg_png_y_webp(web, tipo, formato):
    assert reportar(web, tipo=tipo, foto=imagen(formato)).status_code == 200


def test_sin_foto_responde_400(web):
    assert reportar(web, foto=b"").status_code == 400 and web.fotos_revisadas == []


@pytest.mark.parametrize("lat, lon, codigo", [("nan", "-76.70", 422), ("95", "-76.70", 422), ("-11.92", "-200", 422),
                                              ("aquí", "-76.70", 422), ("inf", "-76.70", 422)])
def test_coordenadas_invalidas(web, lat, lon, codigo):
    assert reportar(web, punto=(lat, lon)).status_code == codigo
    assert web.fotos_revisadas == [] and reportes_guardados() == 0


def test_falta_el_lugar(web):
    r = web.cliente.post("/api/reportar", params={"lat": ARRIBA[0]}, content=imagen(),
                         headers={"Content-Type": "image/jpeg", "Authorization": "Bearer token-bueno"})
    assert r.status_code == 422 and web.fotos_revisadas == []


# ------------------------------ modo Repetición ------------------------------

def test_una_fecha_que_no_esta_en_la_simulacion_responde_400(web):
    for fecha in ("2024-01-01", "2023-03-22", "ayer"):
        assert reportar(web, fecha=fecha).status_code == 400
    assert web.fotos_revisadas == [] and reportes_guardados() == 0


def test_un_reporte_en_simulacion_solo_llega_a_quien_esta_en_esa_simulacion(web):
    db.suscribir(EN_SIMULACION, "S018", "La Rivera")
    db.poner_fecha_simulada(EN_SIMULACION, "2023-03-13")
    d = reportar(web, fecha="2023-03-13").json()
    assert d["repeticion"] is True and d["fecha_simulada"] == "2023-03-13" and d["respuesta"].startswith("SIMULACIÓN")
    # el 13 de marzo de 2023 había aviso rojo del SENAMHI: con un solo reporte ya es alerta comunitaria
    assert d["nivel"] == avisos.ALERTA_COMUNITARIA and d["motivo"] == "un reporte con aviso del SENAMHI vigente"
    assert [m["chat_id"] for m in web.mensajes] == [EN_SIMULACION] and d["sectores"] == ["La Rivera"]
    assert web.mensajes[0]["texto"].startswith("SIMULACIÓN")
    assert len(db.reportes_recientes(fecha="2023-03-13")) == 1 and db.reportes_recientes() == []


# ------------------------------ privacidad ------------------------------

def test_ni_la_base_ni_la_respuesta_ni_los_registros_guardan_a_la_persona(web, caplog):
    caplog.set_level(logging.DEBUG)
    respuestas = [reportar(web).text,
                  reportar(web, punto=FUERA).text,
                  reportar(web, token="token-vencido").text]
    for _ in range(avisos.MAX_REPORTES_POR_HORA):
        respuestas.append(reportar(web).text)              # la última es el 429 del límite
    persona = str(abs(reportes_web.persona_de(SUB)))
    secretos = [SUB, CORREO, NOMBRE, "Rosa", "Quispe", "foto-de-rosa", "token-bueno"]
    for texto in respuestas:
        assert not [s for s in secretos + [persona] if s in texto]
    guardado = todo_lo_guardado()
    assert not [s for s in secretos if s in guardado] and persona in guardado     # en la base, solo el número
    assert not [s for s in secretos + [persona] if s in caplog.text]
    assert not [s for s in secretos + [persona] if s in json.dumps(web.mensajes, ensure_ascii=False)]
    with db.conexion() as con:
        columnas = {c["name"] for tabla in ("suscriptores", "reportes", "alertas", "chats")
                    for c in con.execute(f"PRAGMA table_info({tabla})")}
    assert not columnas & {"nombre", "correo", "email", "sub", "google", "usuario", "foto", "imagen"}


# ------------------------------ la verificación de verdad ------------------------------
# verificar_token con la librería de Google de verdad, pero con una llave y un certificado fabricados aquí:
# así se comprueba sin internet que se revisan la firma, el vencimiento, el emisor y que el token sea para
# ESTA aplicación.

@pytest.fixture(scope="module")
def llave():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    def fabricar(key_id):
        privada = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "prueba")])
        hoy = datetime.now(timezone.utc)
        certificado = (x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre)
                       .public_key(privada.public_key()).serial_number(x509.random_serial_number())
                       .not_valid_before(hoy - timedelta(days=1)).not_valid_after(hoy + timedelta(days=1))
                       .sign(privada, hashes.SHA256()))
        pem = privada.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                    serialization.NoEncryption()).decode()
        return crypt.RSASigner.from_string(pem, key_id), certificado.public_bytes(serialization.Encoding.PEM).decode()

    firma, certificado = fabricar("llave-de-google")
    ajena, _ = fabricar("llave-de-google")                 # mismo nombre de llave, pero no es la de Google
    return SimpleNamespace(firma=firma, ajena=ajena, certificados={"llave-de-google": certificado})


@pytest.fixture
def google(monkeypatch, llave):
    """Google de mentira: solo entrega sus "llaves públicas" (el certificado fabricado) y cuenta los pedidos."""
    pedidos = []

    def pedir(url, **opciones):
        pedidos.append((url, opciones))
        return SimpleNamespace(status=200, data=json.dumps(llave.certificados).encode())

    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENTE)
    monkeypatch.setattr(reportes_web, "_pedido_google", pedir)
    reportes_web._llaves.clear()
    yield pedidos
    reportes_web._llaves.clear()


def token(firma, **cambios) -> str:
    ahora = int(time.time())
    return jwt.encode(firma, {**datos_de_google(), "iat": ahora - 30, "exp": ahora + 3600, **cambios}).decode()


def test_la_verificacion_de_verdad_acepta_un_token_bueno_y_pide_las_llaves_una_sola_vez(google, llave):
    for _ in range(3):
        assert reportes_web.verificar_token(token(llave.firma))["sub"] == SUB
    assert len(google) == 1 and google[0][1]["timeout"] == reportes_web.SEGUNDOS_GOOGLE
    assert "googleapis.com" in google[0][0]


def test_la_verificacion_de_verdad_rechaza_lo_que_no_vale(google, llave):
    ahora = int(time.time())
    with pytest.raises(ValueError):                        # hecho para otra aplicación
        reportes_web.verificar_token(token(llave.firma, aud="otra-aplicacion.apps.googleusercontent.com"))
    with pytest.raises(ValueError):                        # vencido
        reportes_web.verificar_token(token(llave.firma, iat=ahora - 7200, exp=ahora - 3600))
    with pytest.raises(ValueError):                        # firmado por alguien que no es Google
        reportes_web.verificar_token(token(llave.ajena))
    with pytest.raises(errores_google.GoogleAuthError):    # otro emisor
        reportes_web.verificar_token(token(llave.firma, iss="https://ejemplo.com"))
    with pytest.raises(ValueError):                        # ni siquiera es un token
        reportes_web.verificar_token("esto-no-es-un-token")


def test_el_api_con_la_verificacion_de_verdad(google, llave, monkeypatch):
    """Sin reemplazar verificar_token: un token para otra aplicación no entra y uno bueno sí."""
    monkeypatch.setattr(reportes_web.vision, "clasificar_foto", lambda datos: clasificacion("nada", "ninguna"))
    reportes_web._fotos_por_ip.clear()
    w = SimpleNamespace(cliente=cliente_del_api())
    assert reportar(w, token=token(llave.firma, aud="otra-aplicacion.apps.googleusercontent.com")).status_code == 401
    assert reportar(w, token=token(llave.ajena)).status_code == 401
    assert reportar(w, token=token(llave.firma, email_verified=False)).status_code == 401
    assert reportes_guardados() == 0
    r = reportar(w, token=token(llave.firma))
    assert r.status_code == 200 and db.reporte(r.json()["reporte_id"])["chat_id"] == reportes_web.persona_de(SUB)

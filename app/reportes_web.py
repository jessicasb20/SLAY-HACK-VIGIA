"""Reportar con foto desde la web: POST /api/reportar.

Hace lo mismo que el bot de Telegram cuando alguien manda una foto y su ubicación ("la quebrada avisa"): las
reglas, los límites y los textos son los de app/avisos.py. Lo único distinto es cómo se sabe quién reporta: en
Telegram es el chat; aquí la persona inicia sesión con Google en el navegador y cada pedido trae su "ID token".

El pedido:   POST /api/reportar?lat=-11.92&lon=-76.70&fecha=
             Authorization: Bearer <ID token de Google>
             Content-Type: image/jpeg (o image/png, image/webp) y la foto como cuerpo, sin formulario
             fecha = día del modo Repetición ("2023-03-13"); vacío = hoy

Privacidad
- De Google solo se usa el identificador de la cuenta ("sub"), y ni siquiera ese se guarda: la base recibe un
  número calculado a partir de él (persona_de), que sirve para contar los reportes de cada persona y nada más.
- No se guardan ni se escriben en los registros el nombre, el correo ni la foto. La foto solo pasa por la
  memoria para que la IA la clasifique (app/vision.py le quita los metadatos). A Gemini va solo la imagen.
- La respuesta nunca incluye a la persona ni nada que venga de Google.

Para activarlo hace falta GOOGLE_CLIENT_ID en .env (ver .env.example). Sin esa variable el servidor responde
503 y la web ofrece reportar por Telegram.
"""
import asyncio
import hashlib
import io
import math
import os
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request
from google.auth import exceptions as errores_google
from google.auth.transport import requests as transporte_google
from google.oauth2 import id_token
from PIL import Image, UnidentifiedImageError

from app import avisos, db, herramientas, telegram, vision

router = APIRouter()

TIPOS_DE_IMAGEN = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
MAX_BYTES = 8 * 1024 * 1024        # la web ya reduce la foto a 1600 px (menos de 1 MB); esto es solo el tope
MAX_PIXELES = 16_000_000           # una imagen pequeña en bytes puede ser enorme al abrirla: no se aceptan
# Tope por conexión (IP), además del de 3 reportes por hora por persona (avisos.MAX_REPORTES_POR_HORA). Cuida la
# cuota gratuita de Gemini de quien abra muchas cuentas de Google. No es más bajo porque en la red de un celular
# o en un wifi compartido muchos vecinos salen a internet con la misma IP: 12 = cuatro personas con su máximo.
# Detrás de un proxy hay que correr uvicorn con --proxy-headers (igual que para el chat).
MAX_FOTOS_POR_IP_POR_HORA = 12
SEGUNDOS_GOOGLE = 10               # plazo para pedirle a Google sus llaves públicas (el de la librería es 120)
MINUTOS_LLAVES = 60                # cuánto se reutilizan esas llaves antes de pedirlas otra vez

SIN_CONFIGURAR = ("El reporte desde la web no está activado en esta instalación (falta GOOGLE_CLIENT_ID). "
                  "Puedes reportar por Telegram. " + avisos.EMERGENCIAS)
NECESITA_SESION = "Para reportar tienes que iniciar sesión con Google."
SESION_INVALIDA = "Tu sesión de Google venció o no es válida. Inicia sesión otra vez."

_fotos_por_ip = defaultdict(deque)   # ip -> horas (time.time()) de las fotos que mandó a revisar
_en_curso = set()                    # personas con un reporte que todavía se está revisando
_llaves = {}                         # dirección -> (hasta cuándo vale, respuesta de Google)
_pedido_google = transporte_google.Request()


# ------------------------------ quién reporta ------------------------------

def cliente_google():
    """El client id de Google de esta instalación, o None si no está puesto en .env."""
    cliente = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()
    return cliente if cliente and not cliente.startswith("pega_") else None


def _pedir_a_google(url, **opciones):
    """Pide las llaves públicas de Google con plazo corto y las reutiliza un rato (cambian cada varios días)."""
    guardado = _llaves.get(url)
    if guardado and time.time() < guardado[0]:
        return guardado[1]
    opciones["timeout"] = SEGUNDOS_GOOGLE
    respuesta = _pedido_google(url, **opciones)
    if respuesta.status == 200:
        _llaves[url] = (time.time() + MINUTOS_LLAVES * 60, respuesta)
    return respuesta


def verificar_token(token: str) -> dict:
    """Comprueba con Google el ID token y devuelve sus datos. Lanza ValueError o GoogleAuthError si no vale.

    Google lo firma; aquí se revisa la firma, que no esté vencido y que sea para ESTA aplicación (el client id).
    Está aparte para que las pruebas la reemplacen: pytest no usa internet.
    """
    return id_token.verify_oauth2_token(token, _pedir_a_google, cliente_google(), clock_skew_in_seconds=10)


def persona_de(sub: str) -> int:
    """El número con que la base conoce a quien reporta desde la web.

    Siempre es negativo: los chats de Telegram de las personas son positivos, así que nunca se confunden. Sale
    de un resumen (sha256) del identificador de Google, no es ese identificador ni permite volver a él.
    """
    resumen = hashlib.sha256(("google:" + sub).encode()).digest()
    return -(int.from_bytes(resumen[:7], "big") + 1)      # 7 bytes: cabe de sobra en un INTEGER de SQLite


async def persona_del_pedido(request: Request) -> int:
    """Lee el ID token de la cabecera Authorization y devuelve la persona. Si no vale, responde 401."""
    partes = request.headers.get("authorization", "").split()
    if len(partes) != 2 or partes[0].lower() != "bearer":
        raise HTTPException(401, NECESITA_SESION)
    try:
        datos = await asyncio.to_thread(verificar_token, partes[1])    # puede salir a internet: fuera del hilo del servidor
    except errores_google.TransportError:
        raise HTTPException(503, "No se pudo comprobar tu sesión con Google en este momento. Inténtalo otra vez "
                                 "en un minuto. " + avisos.EMERGENCIAS)
    except (ValueError, errores_google.GoogleAuthError):
        raise HTTPException(401, SESION_INVALIDA)
    if not datos.get("sub") or datos.get("email_verified") not in (True, "true"):
        raise HTTPException(401, "Esa cuenta de Google no tiene el correo verificado. Usa otra cuenta.")
    return persona_de(str(datos["sub"]))


# ------------------------------ la foto ------------------------------

async def leer_foto(request: Request) -> bytes:
    """El cuerpo del pedido, sin leer más de MAX_BYTES. Responde 415 si no es una foto y 413 si es muy grande."""
    tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if tipo not in TIPOS_DE_IMAGEN:
        raise HTTPException(415, "Envía una foto en JPG, PNG o WebP.")
    muy_grande = HTTPException(413, f"La foto es demasiado grande (el máximo es {MAX_BYTES // 1024 // 1024} MB).")
    declarado = request.headers.get("content-length", "")
    if declarado.isdigit() and int(declarado) > MAX_BYTES:
        raise muy_grande
    trozos, total = [], 0
    async for trozo in request.stream():
        total += len(trozo)
        if total > MAX_BYTES:
            raise muy_grande
        trozos.append(trozo)
    foto = b"".join(trozos)
    if not foto:
        raise HTTPException(400, "No llegó ninguna foto.")
    # Se mira el contenido, no lo que dice el navegador. Image.open solo lee la cabecera: es rápido
    try:
        with Image.open(io.BytesIO(foto)) as img:
            formato, pixeles = img.format, img.width * img.height
    except Image.DecompressionBombError:
        raise muy_grande
    except (UnidentifiedImageError, OSError):
        raise HTTPException(415, "El archivo no es una foto que se pueda leer. Envía una en JPG, PNG o WebP.")
    if formato not in TIPOS_DE_IMAGEN.values():
        raise HTTPException(415, "Envía una foto en JPG, PNG o WebP.")
    if pixeles > MAX_PIXELES:
        raise muy_grande
    return foto


def dias_de_repeticion() -> list:
    """Las fechas que se pueden simular (marzo de 2023)."""
    return [d["fecha"] for d in herramientas.repeticion().get("dias", [])]


# ------------------------------ el reporte ------------------------------

def revisar_y_avisar(persona: int, lat: float, lon: float, foto: bytes, fecha: str) -> tuple:
    """Lo lento, junto, para correrlo fuera del hilo del servidor: Gemini, las reglas y los avisos por Telegram.

    Devuelve (clasificación de la foto, resultado de avisos.procesar_reporte, a cuántos chats llegó el aviso).
    """
    if herramientas._sector_de_punto(lon, lat) is None:
        # Fuera del distrito el reporte se rechaza diga lo que diga la foto: no se gasta un pedido de Gemini
        clasificacion = {"ok": False, "error": "no se revisó: el punto está fuera del distrito"}
    else:
        clasificacion = vision.clasificar_foto(foto)
    r = avisos.procesar_reporte(persona, lat, lon, clasificacion, fecha)
    avisados = 0
    if r["avisos"]:
        llegaron = telegram.enviar([{**aviso, "alerta_id": r["alerta_id"]} for aviso in r["avisos"]])
        avisados = llegaron.get(r["alerta_id"], 0)
        db.anotar_enviados(r["alerta_id"], avisados)
    return clasificacion, r, avisados


def _motivo(r: dict, fecha: str):
    """Por qué quedó en ese nivel. Cuando se envía un aviso, el motivo está en el aviso guardado."""
    if r["motivo"] or r["alerta_id"] is None:
        return r["motivo"]
    return next((a["motivo"] for a in db.alertas_recientes(1, fecha) if a["id"] == r["alerta_id"]), None)


@router.post("/api/reportar")
async def reportar(request: Request, lat: float, lon: float, fecha: str = ""):
    """Recibe una foto y un punto, los revisa con las reglas de "la quebrada avisa" y avisa aguas abajo."""
    if not cliente_google():
        raise HTTPException(503, SIN_CONFIGURAR)
    persona = await persona_del_pedido(request)

    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise HTTPException(422, "Las coordenadas no son válidas.")
    if fecha and fecha not in dias_de_repeticion():
        raise HTTPException(400, "Esa fecha no está en la simulación (va del 8 al 21 de marzo de 2023).")
    foto = await leer_foto(request)

    # Los límites se revisan ANTES de mandar la foto a Gemini, para no gastar la cuota
    permiso = avisos.puede_reportar(persona)
    if not permiso["puede"]:
        raise HTTPException(429, permiso["mensaje"])
    if persona in _en_curso:
        raise HTTPException(429, "Todavía se está revisando tu reporte anterior. Espera a que termine.")
    ip = request.client.host if request.client else "?"
    ahora, fotos = time.time(), _fotos_por_ip[ip]
    while fotos and fotos[0] < ahora - 3600:
        fotos.popleft()
    if len(fotos) >= MAX_FOTOS_POR_IP_POR_HORA:
        raise HTTPException(429, "Desde esta conexión ya se enviaron muchos reportes en la última hora. Espera un "
                                 "poco para enviar otro. " + avisos.SI_ESTAS_CERCA)
    fotos.append(ahora)

    _en_curso.add(persona)
    try:
        clasificacion, r, avisados = await asyncio.to_thread(revisar_y_avisar, persona, lat, lon, foto, fecha)
    finally:
        _en_curso.discard(persona)

    return {
        "estado": r["estado"],                       # aceptado | rechazado | error (la IA no pudo revisar la foto)
        "nivel": r["nivel"],                         # sin aviso | aviso de vecino | alerta comunitaria
        "motivo": _motivo(r, fecha),
        "reporte_id": r["reporte_id"],
        "quebrada": r["quebrada"],
        "sectores": r["sectores"],                   # nombres de los sectores a cuyos suscriptores se avisó
        "hubo_aviso": r["alerta_id"] is not None,    # falso también cuando no se repitió un aviso reciente
        "destinatarios": len(r["avisos"]),           # suscriptores a los que había que avisar
        "avisados": avisados,                        # a cuántos les llegó de verdad el mensaje por Telegram
        "foto": ({clave: clasificacion.get(clave) for clave in ("tipo", "gravedad", "descripcion")}
                 if clasificacion.get("ok") else None),
        "respuesta": r["respuesta"],
        "repeticion": bool(fecha),
        "fecha_simulada": fecha or None,
        "aviso_legal": herramientas.AVISO_LEGAL,
    }

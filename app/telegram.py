"""Lo poco de Telegram que necesita el servidor web. El bot completo (preguntas, comandos, fotos) está en bot/bot.py.

- nombre_del_bot(): el usuario del bot, para el enlace t.me y el código QR que muestra la web.
- enviar(mensajes): manda avisos de texto a chats. Lo usa la web cuando un reporte hecho desde el navegador
  tiene que avisar a los suscriptores aguas abajo. Mandar mensajes no choca con el bot que está escuchando
  (polling): lo único que no puede hacerse desde dos sitios a la vez es escuchar.

El token nunca se escribe en los registros ni en los errores: la dirección que lo lleva no se muestra.
"""
import logging
import os
import ssl
import time

import httpx2
import truststore

registro = logging.getLogger("vigia.telegram")
API = "https://api.telegram.org/bot{token}/{metodo}"
LARGO_MAXIMO = 4000              # Telegram acepta hasta 4096 caracteres por mensaje
SEGUNDOS = 10                    # plazo de cada pedido
MINUTOS_SIN_REINTENTAR = 10      # si no se pudo averiguar el nombre del bot, no se insiste antes de esto

_bot = {"nombre": None, "hasta": 0.0}   # lo último que se supo del nombre y hasta cuándo vale


def _token():
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    return token if token and not token.startswith("pega_") else None


def _pedir(metodo: str, datos: dict = None):
    """Llama a un método de la API de Telegram. Devuelve "result" o None si falló (sin mostrar el token)."""
    token = _token()
    if not token:
        return None
    try:
        with httpx2.Client(timeout=SEGUNDOS, verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)) as cliente:
            r = cliente.post(API.format(token=token, metodo=metodo), json=datos or {})
        cuerpo = r.json()
    except (httpx2.HTTPError, ValueError) as e:
        registro.warning("Telegram no respondió a %s: %s", metodo, type(e).__name__)
        return None
    if not cuerpo.get("ok"):
        registro.warning("Telegram rechazó %s: %s", metodo, cuerpo.get("description"))
        return None
    return cuerpo.get("result")


def nombre_del_bot():
    """Usuario del bot sin la arroba ("vigia_chosica_bot") o None si no se sabe.

    Primero la variable TELEGRAM_BOT de .env (opcional); si no está, se le pregunta a Telegram con el token.
    """
    fijo = (os.getenv("TELEGRAM_BOT") or "").strip().lstrip("@")
    if fijo and not fijo.startswith("pega_"):
        return fijo
    if time.time() < _bot["hasta"]:
        return _bot["nombre"]
    yo = _pedir("getMe")
    _bot["nombre"] = (yo or {}).get("username")
    # Si respondió, el nombre no cambia: vale un día. Si no, se vuelve a probar más tarde.
    _bot["hasta"] = time.time() + (24 * 3600 if _bot["nombre"] else MINUTOS_SIN_REINTENTAR * 60)
    return _bot["nombre"]


def enviar(mensajes: list) -> dict:
    """Manda cada aviso ({"chat_id", "texto", "alerta_id"?}) a su chat.

    Devuelve {alerta_id: cuántos llegaron}, igual que enviar_avisos del bot. Si un chat falla (bloqueó el bot,
    borró el chat), sigue con los demás. Sin token no manda nada y devuelve los contadores en cero.
    """
    llegaron = {}
    for m in mensajes:
        llegaron.setdefault(m.get("alerta_id"), 0)
        if _pedir("sendMessage", {"chat_id": m["chat_id"], "text": str(m["texto"])[:LARGO_MAXIMO],
                                  "link_preview_options": {"is_disabled": True}}) is not None:
            llegaron[m.get("alerta_id")] += 1
    return llegaron

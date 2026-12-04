"""Llamada a Gemini con límite de tiempo, reintentos y modelos de respaldo.

La usan app/vision.py (fotos) y el asistente. Sigue la regla del proyecto (ver CLAUDE.md y
scripts/probar_gemini.py): 20 s por intento, dos intentos por modelo y, si el modelo está
saturado o lento (429, 500, 503, 504) o no existe para la clave (404), se pasa al siguiente:
GEMINI_MODEL → gemini-3.6-flash → gemini-3.5-flash-lite.

    from app.gemini import generar, GeminiNoDisponible
    respuesta, modelo = generar("Saluda en una frase.")

Ojo: no mandar nombres ni teléfonos de usuarios (nivel gratuito).
"""
import os
import time
from pathlib import Path

import httpx2  # la librería de red que usa google-genai; sus errores de conexión salen de aquí
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

TIMEOUT_MS = 20_000          # el SDK también lo manda al servidor: si el modelo tarda más, responde 504
INTENTOS_POR_MODELO = 2
ESPERA_ENTRE_INTENTOS_S = 2
MODELOS_DE_RESPALDO = ["gemini-3.6-flash", "gemini-3.5-flash-lite"]
PAUSA_MODELO_S = 600         # un modelo que falló por saturación pasa al final de la lista durante 10 minutos

_cliente = None
_en_pausa = {}               # modelo -> hasta cuándo (time.time()) se intenta al final


class GeminiNoDisponible(Exception):
    """Ningún modelo respondió, o falta la clave o fue rechazada. El mensaje se puede mostrar tal cual."""


def modelos() -> list:
    """El modelo de .env primero y luego los de respaldo, sin repetir."""
    preferido = os.getenv("GEMINI_MODEL") or MODELOS_DE_RESPALDO[0]
    return list(dict.fromkeys([preferido] + MODELOS_DE_RESPALDO))


def cliente():
    global _cliente
    if _cliente is None:
        clave = os.getenv("GEMINI_API_KEY", "")
        if not clave or clave.startswith("pega_"):
            raise GeminiNoDisponible("Falta GEMINI_API_KEY en .env")
        _cliente = genai.Client(api_key=clave, http_options=types.HttpOptions(timeout=TIMEOUT_MS))
    return _cliente


def generar(contents, config=None, intentos: int = INTENTOS_POR_MODELO):
    """Pide una respuesta a Gemini. Devuelve (respuesta, nombre del modelo que respondió).

    Lanza GeminiNoDisponible si ningún modelo responde: quien llama decide qué decirle al usuario.
    """
    c = cliente()
    fallas = []
    # Los modelos que acaban de fallar por saturación se dejan para el final durante unos minutos:
    # así solo el primer pedido paga la espera (20 s por intento) y los siguientes van directo al que responde.
    ahora = time.time()
    orden = sorted(modelos(), key=lambda m: _en_pausa.get(m, 0) > ahora)
    for modelo in orden:
        for intento in range(intentos):
            try:
                respuesta = c.models.generate_content(model=modelo, contents=contents, config=config)
                _en_pausa.pop(modelo, None)
                return respuesta, modelo
            except errors.APIError as e:
                if e.code in (400, 401, 403):  # pedido mal armado o clave rechazada: ningún modelo va a funcionar
                    raise GeminiNoDisponible(f"Gemini rechazó el pedido ({e.code})") from e
                if e.code not in (404, 429, 500, 503, 504):
                    raise  # error inesperado: que se vea completo
                fallas.append(f"{modelo}: {e.code}")
                if e.code == 404:  # el modelo no está disponible para esta clave: no tiene caso reintentar
                    break
            except httpx2.TransportError as e:  # tiempo agotado o sin internet
                fallas.append(f"{modelo}: {type(e).__name__}")
            if intento + 1 < intentos:
                time.sleep(ESPERA_ENTRE_INTENTOS_S)
        _en_pausa[modelo] = time.time() + PAUSA_MODELO_S  # agotó sus intentos (o no existe para esta clave)
    raise GeminiNoDisponible("Gemini no respondió (" + ", ".join(fallas) + ")")

"""Prueba la clave de Gemini, con límite de tiempo, reintentos y modelos de respaldo.
Correr: uv run python scripts/probar_gemini.py"""
import os
import time
from pathlib import Path

import httpx2  # la librería de red que usa google-genai; sus errores de conexión salen de aquí
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
clave = os.getenv("GEMINI_API_KEY", "")
if not clave or clave.startswith("pega_"):
    raise SystemExit("❌ Falta GEMINI_API_KEY en .env (aistudio.google.com/apikey)")

# El SDK también envía este límite al servidor: si el modelo tarda más, responde 504
# (no significa que el modelo no exista) y se prueba el siguiente de la lista.
cliente = genai.Client(api_key=clave, http_options=types.HttpOptions(timeout=20_000))  # 20 s por intento
preferido = os.getenv("GEMINI_MODEL") or "gemini-3.6-flash"
modelos = list(dict.fromkeys([preferido, "gemini-3.6-flash", "gemini-3.5-flash-lite"]))

for modelo in modelos:
    for intento in range(2):
        inicio = time.time()
        try:
            r = cliente.models.generate_content(model=modelo, contents="Saluda en una frase corta, en español.")
            print(f"✅ [{modelo}] {time.time() - inicio:.1f} s: {(r.text or '').strip()}")
            if modelo != preferido:
                print(f"   Tu modelo ({preferido}) estaba lento o saturado y respondió el de respaldo.")
                print(f"   Si se repite seguido, pon GEMINI_MODEL={modelo} en .env")
            raise SystemExit(0)
        except errors.APIError as e:
            if e.code in (400, 401, 403):  # la clave está mal: ningún modelo va a funcionar
                raise SystemExit(f"❌ Clave rechazada ({e.code}): {e.message}")
            if e.code == 404:  # el modelo no existe o ya no está disponible para esta clave
                print(f"✘ {modelo}: modelo no disponible (404)")
                break
            if e.code not in (429, 500, 503, 504):
                raise  # error inesperado: mostrarlo completo
            print(f"⏳ {modelo}: saturado o lento ({e.code}, {time.time() - inicio:.0f} s)")
        except httpx2.TransportError as e:  # tiempo agotado o sin internet
            print(f"⏳ {modelo}: sin respuesta ({type(e).__name__})")
        time.sleep(2)

print("❌ Ningún modelo respondió. Modelos que ve tu clave:")
try:
    for m in cliente.models.list():
        if "generateContent" in (m.supported_actions or []) and "flash" in m.name:
            print("  ", m.name.removeprefix("models/"))
except (errors.APIError, httpx2.TransportError) as e:
    print(f"   (no se pudo listar: {type(e).__name__})")

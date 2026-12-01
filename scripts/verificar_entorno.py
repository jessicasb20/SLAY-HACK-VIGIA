"""Comprueba que esta PC tenga el mismo entorno que la otra.

Correr: uv run python scripts/verificar_entorno.py
Compartan la salida entre ustedes: las versiones deben coincidir.
"""
import os
import platform
import sys
from importlib.metadata import version
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

print(f"Python {platform.python_version()}  ({sys.executable})")
for pkg in ["fastapi", "uvicorn", "python-telegram-bot", "google-genai", "earthengine-api", "shapely"]:
    print(f"  {pkg:22} {version(pkg)}")

print("\n.env:")
faltan = 0
for clave in ["GEMINI_API_KEY", "GEMINI_MODEL", "TELEGRAM_BOT_TOKEN", "EE_PROJECT"]:
    valor = os.getenv(clave, "")
    ok = bool(valor) and not valor.startswith(("pega_", "id-de"))
    faltan += not ok
    mostrar = valor if clave in ("GEMINI_MODEL", "EE_PROJECT") else ("****" + valor[-4:] if ok else "")
    print(f"  {'✔' if ok else '✘'} {clave:20} {mostrar}")

print("\ndata/:", ", ".join(sorted(p.name for p in (RAIZ / "data").glob("*.geojson"))) or "(vacío)")
print("\nTodo listo ✅" if not faltan else f"\nFaltan {faltan} valor(es) en .env ❌")

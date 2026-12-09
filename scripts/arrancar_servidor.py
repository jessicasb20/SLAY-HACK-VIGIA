"""Arranca VIGÍA como va a correr publicado: la web y, si hay token, el bot de Telegram, juntos.

En las PCs se sigue trabajando como siempre (uv run uvicorn app.main:app --reload y, aparte,
uv run python bot/bot.py). Este script es para el hosting (lo llama el Dockerfile) y para ensayar en la PC:

    uv run python scripts/arrancar_servidor.py              web + bot (si hay TELEGRAM_BOT_TOKEN)
    uv run python scripts/arrancar_servidor.py --sin-bot    solo la web

Qué hace:
  - Web: uvicorn en el puerto de la variable PORT (la pone el hosting; si no está, 8000). Va con
    --proxy-headers porque en el hosting las visitas llegan a través de un proxy que pone el HTTPS: sin eso
    todas parecerían venir de la misma dirección y el límite de preguntas por minuto del chat sería uno
    solo para todo el mundo.
  - Bot: bot/bot.py (polling), solo si existe TELEGRAM_BOT_TOKEN y no se pidió apagarlo (--sin-bot o
    VIGIA_SIN_BOT=1). Un token no puede escuchar en dos sitios: si el bot corre aquí, no puede correr
    también en una PC.
  - Vigila a los dos. Si uno se cae, apaga el otro y termina con error: así el hosting reinicia todo junto,
    en vez de quedar la web sin bot (o al revés) sin que nadie se entere.
  - Si el hosting pide apagar (SIGTERM) o se aprieta Ctrl+C, apaga los dos con calma y termina bien.

Variables que lee este script (todas opcionales):
  PORT                  puerto de la web. Por defecto 8000.
  HOST                  dónde escucha. Por defecto 127.0.0.1 (solo esta PC); el Dockerfile pone 0.0.0.0.
  FORWARDED_ALLOW_IPS   de qué proxy se aceptan las cabeceras con la dirección de la visita. Por defecto
                        127.0.0.1; el Dockerfile pone "*" porque dentro del hosting solo llega el proxy.
  VIGIA_SIN_BOT=1       no encender el bot aunque haya token.
La base de datos va donde diga VIGIA_DB (ver app/db.py); en el hosting, dentro del disco que no se borra.
"""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")       # en el hosting no hay .env: las variables se ponen en su panel
sys.stdout.reconfigure(encoding="utf-8")

SEGUNDOS_PARA_APAGAR = 15        # lo que se espera a que un proceso termine solo antes de cortarlo
_pedido = {"apagar": False}      # pasa a True cuando llega la orden de apagar


def decir(texto: str):
    print(f"[arranque] {texto}", flush=True)


def hay_token() -> bool:
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    return bool(token) and not token.startswith("pega_")


def orden_web() -> list:
    return [sys.executable, "-m", "uvicorn", "app.main:app",
            "--host", os.getenv("HOST") or "127.0.0.1",
            "--port", os.getenv("PORT") or "8000",
            "--proxy-headers", "--forwarded-allow-ips", os.getenv("FORWARDED_ALLOW_IPS") or "127.0.0.1",
            # Sin el registro de visitas: las direcciones llevan la ubicación que consulta cada persona
            # (/api/riesgo?ubicacion=lat,lon) y el hosting guarda todo lo que se imprime.
            "--no-access-log"]


def orden_bot() -> list:
    return [sys.executable, str(RAIZ / "bot" / "bot.py")]


def apagar(procesos: dict):
    """Pide a cada proceso que termine y espera; al que no hace caso, lo corta."""
    for proceso in procesos.values():
        if proceso.poll() is None:
            proceso.terminate()
    limite = time.time() + SEGUNDOS_PARA_APAGAR
    for nombre, proceso in procesos.items():
        try:
            proceso.wait(timeout=max(0.1, limite - time.time()))
        except subprocess.TimeoutExpired:
            decir(f"{nombre} no terminó en {SEGUNDOS_PARA_APAGAR} s: se corta")
            proceso.kill()
            proceso.wait()


def vigilar(procesos: dict) -> int:
    """Espera hasta que un proceso termine solo o llegue la orden de apagar. Devuelve el código de salida."""
    while not _pedido["apagar"]:
        for nombre, proceso in procesos.items():
            codigo = proceso.poll()
            if codigo is not None:
                decir(f"{nombre} terminó solo (código {codigo}): se apaga todo")
                apagar(procesos)
                return codigo or 1       # siempre error, para que el hosting lo vuelva a levantar
        time.sleep(1)
    decir("llegó la orden de apagar")
    apagar(procesos)
    return 0


def main() -> int:
    def pedir_apagado(*_):
        _pedido["apagar"] = True
    # SIGTERM: el hosting. SIGINT: Ctrl+C. SIGBREAK solo existe en Windows (Ctrl+Pausa).
    for nombre in ("SIGTERM", "SIGINT", "SIGBREAK"):
        if hasattr(signal, nombre):
            signal.signal(getattr(signal, nombre), pedir_apagado)

    sin_bot = "--sin-bot" in sys.argv or (os.getenv("VIGIA_SIN_BOT") or "").strip().lower() in ("1", "si", "sí", "true")
    ordenes = {"web": orden_web()}
    if sin_bot:
        decir("bot apagado a pedido (--sin-bot o VIGIA_SIN_BOT)")
    elif not hay_token():
        decir("bot apagado: no hay TELEGRAM_BOT_TOKEN")
    else:
        ordenes["bot"] = orden_bot()

    procesos = {}
    try:
        for nombre, orden in ordenes.items():
            procesos[nombre] = subprocess.Popen(orden, cwd=RAIZ)
            decir(f"{nombre}: en marcha" + (f" en el puerto {os.getenv('PORT') or '8000'}" if nombre == "web" else ""))
        return vigilar(procesos)
    finally:
        apagar(procesos)                 # por si algo falló a medio encender


if __name__ == "__main__":
    sys.exit(main())

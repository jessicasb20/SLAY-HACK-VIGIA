"""Mantiene al día los dos datos que cambian solos: el aviso del SENAMHI y el pronóstico de lluvia (GFS).

No hay que correr nada "cada día": los datos solo tienen que estar frescos cuando alguien usa VIGÍA.
Por eso la web y el bot llaman a este archivo al arrancar y de rato en rato mientras están prendidos:

    from app import actualizar
    actualizar.en_segundo_plano()     # no espera: revisa y, si hace falta, baja los datos en otro hilo
    actualizar.actualizar()           # espera a que termine y cuenta qué pasó con cada dato

Lo que hace es correr los mismos scripts de siempre (scripts/descargar_aviso.py y scripts/ee_pronostico.py),
que guardan sus archivos en data/. Si un script falla (el SENAMHI no contesta, Earth Engine sin sesión en
esta PC), el archivo viejo no se toca y las herramientas lo marcan como desactualizado; se vuelve a
intentar pasados unos minutos.
"""
import json
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
LIMA = timezone(timedelta(hours=-5))
registro = logging.getLogger("vigia.actualizar")

# dato -> (archivo, campo con la hora de la última bajada, horas que vale, script que lo baja)
DATOS = {
    "aviso del SENAMHI": ("senamhi/aviso_hoy.json", "fecha_consulta", 3, "descargar_aviso.py"),
    "pronóstico de lluvia": ("pronostico.json", "generado", 6, "ee_pronostico.py"),   # el GFS sale cada 6 horas
}
MINUTOS_ENTRE_INTENTOS = 20      # si un script falló, no se insiste antes de esto
SEGUNDOS_MAXIMO_POR_SCRIPT = 240

_candado = threading.Lock()
_ultimo_intento = {}             # dato -> hora (time.time()) del último intento


def horas_de_antiguedad(dato: str, ahora=None):
    """Horas desde la última bajada de ese dato, o None si el archivo no existe o no trae la hora."""
    archivo, campo, _, _ = DATOS[dato]
    try:
        guardado = datetime.fromisoformat(str(json.loads((DATA / archivo).read_text(encoding="utf-8"))[campo]))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if guardado.tzinfo is None:
        guardado = guardado.replace(tzinfo=LIMA)
    return ((ahora or datetime.now(timezone.utc)) - guardado).total_seconds() / 3600


def pendientes(ahora=None) -> list:
    """Los datos que ya están viejos (o faltan) y toca volver a bajar."""
    lista = []
    for dato, (_, _, horas_valido, _) in DATOS.items():
        antiguedad = horas_de_antiguedad(dato, ahora)
        if antiguedad is None or antiguedad > horas_valido:
            lista.append(dato)
    return lista


def _correr(script: str) -> str:
    """Corre un script de scripts/ con el mismo Python. Devuelve "" si salió bien, o el motivo del fallo."""
    try:
        r = subprocess.run([sys.executable, str(RAIZ / "scripts" / script)], cwd=RAIZ, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=SEGUNDOS_MAXIMO_POR_SCRIPT,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except subprocess.TimeoutExpired:
        return f"tardó más de {SEGUNDOS_MAXIMO_POR_SCRIPT} s"
    if r.returncode == 0:
        return ""
    lineas = [x for x in (r.stderr or r.stdout or "").strip().splitlines() if x.strip()]
    return lineas[-1][:200] if lineas else f"terminó con código {r.returncode}"


def actualizar(forzar: bool = False) -> dict:
    """Baja lo que esté viejo y espera a que termine. Devuelve {dato: "al día" | "actualizado" | "falló: ..."}.

    Si ya hay otra actualización en marcha (por ejemplo, la del bot mientras arranca la web), no hace nada.
    """
    if not _candado.acquire(blocking=False):
        return {dato: "ya se está actualizando" for dato in DATOS}
    try:
        toca, resultado = pendientes(), {}
        for dato, (_, _, _, script) in DATOS.items():
            if dato not in toca and not forzar:
                resultado[dato] = "al día"
                continue
            if not forzar and time.time() - _ultimo_intento.get(dato, 0) < MINUTOS_ENTRE_INTENTOS * 60:
                resultado[dato] = "falló hace poco: se reintenta más tarde"
                continue
            _ultimo_intento[dato] = time.time()
            motivo = _correr(script)
            resultado[dato] = f"falló: {motivo}" if motivo else "actualizado"
            registro.info("%s: %s", dato, resultado[dato])
        return resultado
    finally:
        _candado.release()


def ocupado() -> bool:
    """True mientras se está bajando algún dato."""
    return _candado.locked()


def _toca_intentar() -> list:
    """Los datos viejos que no se intentaron bajar hace poco."""
    return [d for d in pendientes() if time.time() - _ultimo_intento.get(d, 0) >= MINUTOS_ENTRE_INTENTOS * 60]


def en_segundo_plano() -> bool:
    """Si algún dato está viejo, lo baja en otro hilo y vuelve enseguida. Devuelve True si arrancó la bajada."""
    if _candado.locked() or not _toca_intentar():
        return False
    threading.Thread(target=actualizar, name="vigia-actualizar", daemon=True).start()
    return True


if __name__ == "__main__":
    # uv run python -m app.actualizar            baja lo que esté viejo
    # uv run python -m app.actualizar --forzar   baja los dos aunque estén al día
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for dato, estado in actualizar(forzar="--forzar" in sys.argv).items():
        print(f"{dato}: {estado}")

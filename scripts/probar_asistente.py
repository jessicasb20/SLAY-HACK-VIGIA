"""Hace al asistente las 30 preguntas de pruebas/preguntas.csv (con Gemini de verdad) y revisa las respuestas.

    uv run python scripts/probar_asistente.py              # las 30
    uv run python scripts/probar_asistente.py 1 18 23      # solo esas
    uv run python scripts/probar_asistente.py --pausa 15   # más despacio (si Gemini responde 429)

Guarda el resultado en data/asistente_pruebas.json (lo usará la página "Cómo funciona la IA").
Usa la cuota gratuita de Gemini: unas 70 llamadas de las 500 por día que da gemini-3.5-flash-lite (el modelo
principal, gemini-3.6-flash, solo da 20 por día). Con unas 7 corridas en un día se acaba la cuota y el asistente
deja de responder hasta las 03:00 de Lima. Por eso NO está en pytest; lo que sí está en pytest
(pruebas/test_asistente.py) es que este archivo de preguntas esté bien armado.

Columnas de preguntas.csv (separadas por ";"):
  herramientas   las que debe haber usado, separadas por espacio; "a|b" = cualquiera de las dos;
                 "ninguna" = no debe consultar nada
  debe_decir     trozos de texto separados por " + " (tienen que estar todos); "a|b" = cualquiera de los dos
  no_debe_decir  trozos separados por " + " (no puede estar ninguno)
  fecha          día del modo Repetición (vacío = hoy)
Se compara sin mayúsculas ni tildes. {nivel_pedregal}, {aviso_hoy}, {lluvia_max} y {lluvia_pedregal} se
reemplazan por lo que dicen hoy las herramientas, porque cambian cada día.
"""
import csv
import json
import re
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app import asistente, herramientas  # noqa: E402

PREGUNTAS = RAIZ / "pruebas" / "preguntas.csv"
SALIDA = RAIZ / "data" / "asistente_pruebas.json"
PAUSA_S = 8   # entre preguntas, para no pasar el límite por minuto del nivel gratuito
ESPERA_SIN_CUOTA_S = 65   # si Gemini no responde (casi siempre 429, cuota por minuto), se espera esto y se repite
MAX_REINTENTOS = 2
MAX_SEGUIDAS_SIN_RESPUESTA = 3


def normalizar(texto: str) -> str:
    """minúsculas y sin tildes (se conservan los signos: "86 %" no es lo mismo que "86")"""
    sin_tildes = unicodedata.normalize("NFD", str(texto).lower())
    return " ".join("".join(c for c in sin_tildes if unicodedata.category(c) != "Mn").split())


def leer_preguntas() -> list:
    with open(PREGUNTAS, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def _dos_formas(numero) -> str:
    """5.7 -> "5,7|5.7" (el asistente puede escribir el decimal con coma o con punto)"""
    return f"{str(numero).replace('.', ',')}|{numero}"


def valores_de_hoy() -> dict:
    """Lo que cambia cada día, sacado de las mismas herramientas que usa el asistente."""
    aviso, lluvia = herramientas.aviso_vigente(), herramientas.pronostico_lluvia("Pedregal")
    if aviso.get("vigente_en_lurigancho"):
        estado = normalizar(aviso["nivel"])
    elif aviso.get("desactualizado"):
        estado = "desactualizad|no se sabe|actualizar|antigu"
    else:
        estado = ("no hay|sin aviso|no cubre|no tiene|ningun aviso|no existe|no cuenta|no esta vigente|no se registra"
                  "|no afecta|no incluye")
    return {"nivel_pedregal": herramientas.alerta("Pedregal")["nivel_alerta"], "aviso_hoy": estado,
            "lluvia_max": _dos_formas(lluvia.get("mm_distrito_maximo")), "lluvia_pedregal": _dos_formas(lluvia.get("mm_sector"))}


def sin_respuesta(r: dict) -> bool:
    """True si Gemini no llegó a responder (cuota 429 o servicio caído): no es lo mismo que responder mal."""
    return not r.get("ok") and "no respondi" in normalizar(r.get("error") or "")


def revisar(fila: dict, r: dict, valores: dict) -> list:
    """Compara una respuesta con lo esperado. Devuelve la lista de fallas (vacía = bien)."""
    if not r.get("ok"):
        return [f"el asistente no respondió: {r.get('error')}"]
    fallas, texto = [], normalizar(r["texto"])
    usadas = {h["nombre"] for h in r.get("herramientas", [])}
    esperadas = fila["herramientas"].split()
    if esperadas == ["ninguna"]:
        if usadas:
            fallas.append(f"no debía consultar nada y usó: {', '.join(sorted(usadas))}")
    else:
        for opciones in esperadas:
            if not usadas & set(opciones.split("|")):
                fallas.append(f"no usó la herramienta {opciones}")
    for trozo in filter(None, (t.strip() for t in fila["debe_decir"].format(**valores).split(" + "))):
        if not any(normalizar(op) in texto for op in trozo.split("|")):
            fallas.append(f"falta: {trozo}")
    for trozo in filter(None, (t.strip() for t in fila["no_debe_decir"].split(" + "))):
        if normalizar(trozo) in texto:
            fallas.append(f"no debía decir: {trozo}")
    # Vale para todas: no se muestran nombres internos (vigente_en_lurigancho, punto_seguro...). Los enlaces no cuentan.
    internos = re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", re.sub(r"https?://\S+", "", texto))
    if internos:
        fallas.append(f"muestra nombres internos: {', '.join(sorted(set(internos)))}")
    # Vale para todas: una respuesta sobre hoy nunca puede presentarse como simulación, y al revés
    if ("simulaci" in texto or "simulation" in texto) != bool(fila.get("fecha")):
        fallas.append("dice 'simulación' sin estar en modo Repetición" if not fila.get("fecha")
                      else "no avisa que es una simulación")
    # Vale para todas: ningún número que no esté en los datos (lo comprueba el propio asistente al responder)
    if r.get("numeros_por_revisar"):
        fallas.append(f"números que no están en los datos: {', '.join(r['numeros_por_revisar'])}")
    return fallas


def main():
    args = sys.argv[1:]
    pausa = PAUSA_S
    if "--pausa" in args:
        i = args.index("--pausa")
        pausa = float(args[i + 1])
        del args[i:i + 2]
    filas = [f for f in leer_preguntas() if not args or f["id"] in args]
    valores, resultados, seguidas_sin_respuesta = valores_de_hoy(), [], 0
    print(f"{len(filas)} preguntas · valores de hoy: {valores}\n")
    for n, fila in enumerate(filas):
        if n:
            time.sleep(pausa)
        reintentos = 0
        while True:
            inicio = time.time()
            r = asistente.responder([{"rol": "usuario", "texto": fila["pregunta"]}], fila["fecha"])
            segundos = round(time.time() - inicio, 1)
            # "Gemini no respondió" es la cuota o el servicio, no una respuesta mala: se espera y se repite
            if r.get("ok") or not sin_respuesta(r) or reintentos == MAX_REINTENTOS:
                break
            reintentos += 1
            print(f"   {fila['id']:>2} Gemini no respondió; espero {ESPERA_SIN_CUOTA_S} s y repito ({reintentos} de {MAX_REINTENTOS})")
            time.sleep(ESPERA_SIN_CUOTA_S)
        # Tres preguntas seguidas sin respuesta = se acabó la cuota del día (500 pedidos en gemini-3.5-flash-lite,
        # 20 en gemini-3.6-flash): se para aquí y NO se reemplaza el resultado guardado
        seguidas_sin_respuesta = seguidas_sin_respuesta + 1 if sin_respuesta(r) else 0
        if seguidas_sin_respuesta == MAX_SEGUIDAS_SIN_RESPUESTA:
            sys.exit(f"\n✘ Gemini no respondió {MAX_SEGUIDAS_SIN_RESPUESTA} preguntas seguidas: parece agotada la cuota "
                     f"gratuita del día (vuelve a las 03:00 de Lima). No se cambió {SALIDA.relative_to(RAIZ)}.")
        fallas = revisar(fila, r, valores)
        print(f"{'✔' if not fallas else '✘'} {fila['id']:>2} {fila['pregunta'][:70]:70} {segundos:5.1f} s  {r.get('modelo') or ''}")
        for falla in fallas:
            print(f"       {falla}")
        if fallas:
            print("       respuesta: " + r["texto"][:500].replace("\n", " "))
        resultados.append({"id": fila["id"], "pregunta": fila["pregunta"], "fecha": fila["fecha"] or None,
                           "que_se_espera": fila["que_se_espera"], "pasa": not fallas, "fallas": fallas,
                           "herramientas": [h["nombre"] for h in r.get("herramientas", [])],
                           "respuesta": r["texto"], "modelo": r.get("modelo"), "segundos": segundos,
                           "numeros_corregidos": r.get("numeros_corregidos", []),
                           "sin_respuesta": sin_respuesta(r), "reintentos_por_cuota": reintentos})
        if r.get("numeros_corregidos"):
            print(f"       (se le pidió corregir: {', '.join(r['numeros_corregidos'])})")
    bien = sum(x["pasa"] for x in resultados)
    sin = sum(x["sin_respuesta"] for x in resultados)
    print(f"\n{bien} de {len(resultados)} bien" + (f" · {sin} sin respuesta de Gemini (cuota)" if sin else ""))
    if not args:   # solo la corrida completa reemplaza el resultado guardado
        tiempos = sorted(x["segundos"] for x in resultados)
        SALIDA.write_text(json.dumps({
            "fecha": datetime.now().isoformat(timespec="minutes"), "total": len(resultados), "bien": bien,
            "segundos_mediana": tiempos[len(tiempos) // 2], "segundos_maximo": tiempos[-1],
            "modelos": sorted({x["modelo"] for x in resultados if x["modelo"]}),
            "respuestas_con_numeros_corregidos": sum(bool(x["numeros_corregidos"]) for x in resultados),
            # Preguntas que Gemini no llegó a responder ni con reintentos (cuota gratuita): cuentan como falla
            "sin_respuesta_de_gemini": sin,
            "preguntas_repetidas_por_cuota": sum(bool(x["reintentos_por_cuota"]) for x in resultados),
            "como_se_revisa": "Cada respuesta se compara con lo esperado en pruebas/preguntas.csv: qué herramientas "
                              "debió usar, qué datos debe decir y qué no puede decir. La revisión es automática y "
                              "por palabras: no mide si la redacción es clara y no detecta todo lo que el modelo "
                              "pueda agregar por su cuenta (solo lo que está listado en no_debe_decir). Además, "
                              "cada número de la respuesta tiene que estar en los datos de las herramientas o en "
                              "la pregunta; si no está, el asistente pide una corrección al modelo "
                              "(respuestas_con_numeros_corregidos cuenta cuántas veces pasó).",
            "preguntas": resultados}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"✔ {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)   # cada línea sale al momento, también a un archivo
    main()

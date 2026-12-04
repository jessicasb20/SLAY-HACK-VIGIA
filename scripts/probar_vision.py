"""Prueba app/vision.py con fotos de la PC: muestra qué clasifica Gemini en cada una.

Correr desde la raíz del repo, con archivos o carpetas:
    uv run python scripts/probar_vision.py pruebas/fotos
    uv run python scripts/probar_vision.py foto1.jpg foto2.png

Si el nombre del archivo empieza con lo que se espera ("huaico_", "inundacion_" o "nada_"), al final
cuenta cuántas acertó. Ejemplo: huaico_pedregal_2023.jpg, nada_calle_seca.jpg

Usar solo fotos propias o con licencia libre (nunca de noticias).
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app.vision import clasificar_foto  # noqa: E402

EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp"}
ESPERADOS = {"huaico": "huaico", "inundacion": "inundación", "nada": "nada"}


def main():
    archivos = []
    for a in sys.argv[1:]:
        ruta = Path(a)
        archivos += sorted(p for p in ruta.iterdir() if p.suffix.lower() in EXTENSIONES) if ruta.is_dir() else [ruta]
    if not archivos:
        raise SystemExit("Uso: uv run python scripts/probar_vision.py <fotos o carpetas>")

    aciertos = con_esperado = fallas = 0
    for ruta in archivos:
        inicio = time.time()
        r = clasificar_foto(ruta.read_bytes())
        esperado = ESPERADOS.get(ruta.stem.split("_")[0].lower())
        if not r["ok"]:
            fallas += 1
            print(f"✘ {ruta.name}: {r['error']}")
            continue
        marca = ""
        if esperado:
            con_esperado += 1
            aciertos += r["tipo"] == esperado
            marca = "✔ " if r["tipo"] == esperado else f"✘ (se esperaba {esperado}) "
        print(f"{marca}{ruta.name}: {r['tipo']}, gravedad {r['gravedad']}, confianza {r['confianza']}"
              f"{', PARECE CAPTURA' if r['parece_captura'] else ''} · {r['modelo']} · {time.time() - inicio:.0f} s")
        print(f"     {r['descripcion']}")
    if con_esperado:
        print(f"\nTipo acertado en {aciertos} de {con_esperado} fotos con respuesta esperada.")
    if fallas:
        print(f"{fallas} foto(s) sin clasificar (Gemini no respondió o el archivo no era una imagen).")


if __name__ == "__main__":
    main()

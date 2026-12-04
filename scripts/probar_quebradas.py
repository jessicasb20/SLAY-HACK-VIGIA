"""Comprueba la red de quebradas con las cinco quebradas conocidas (para "la quebrada avisa").

Lee data/quebradas.geojson y data/aguas_abajo.json (los genera scripts/ee_quebradas.py) a través
de app/herramientas.py. No usa internet. Correr desde la raíz del repo:
    uv run python scripts/probar_quebradas.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app.herramientas import aguas_abajo  # noqa: E402

# (qué se pregunta, quebrada esperada, sectores que deben salir aguas abajo, sectores que NO deben salir)
CASOS = [
    ("Pedregal", "Quebrada Pedregal", ["San Antonio", "Pedregal Alto", "La Rivera"], []),
    ("Quirio", "Quebrada Quirio", ["La Esperanza", "Nicolás de Piérola"], ["Pedregal Alto"]),
    ("Carosio", "Quebrada Carossio", ["San Antonio"], []),            # mal escrito a propósito
    ("Rayos de Sol", "Quebrada Rayos de Sol", ["San Antonio"], []),
    ("Corrales", "Quebrada Rayos de Sol", ["San Antonio"], []),       # el otro nombre que le da el INGEMMET
    ("Huaycoloro", "Quebrada Huaycoloro", ["Las Praderas de Huachipa", "Santa María de Huachipa"], ["Pedregal Alto"]),
    # Un punto en la parte alta de la quebrada Pedregal: lo de más arriba ya no debe salir
    ("-11.9221, -76.7023", "Quebrada Pedregal", ["Pedregal Alto", "3 de Octubre"],
     ["Asociación de vivienda Virgen de Guadalupe"]),
    # Punto del INGEMMET en el Huaycoloro, en Huachipa: Los Aviadores queda aguas arriba
    ("-12.0018, -76.9179", "Quebrada Huaycoloro", ["Santa María de Huachipa"], ["Los Aviadores"]),
]
# Puntos que NO deben asignarse a ninguna quebrada
NO_ASIGNAR = [
    ("-11.9360, -76.6975", "centro de Chosica, a más de 300 m de cualquier cauce"),
    # En Santa Rosa de Huachipa, encima de un cauce que sale solo del modelo de elevación (sin confirmar)
    ("-11.9936, -76.9491", "zona plana de Huachipa, sobre un cauce sin confirmar"),
]

fallas = 0
for pregunta, esperada, deben, no_deben in CASOS:
    r = aguas_abajo(pregunta)
    nombres = [s["nombre"] for s in r.get("sectores_aguas_abajo", [])]
    bien = (r["encontrado"] and r["quebrada"]["nombre"] == esperada
            and all(s in nombres for s in deben) and not any(s in nombres for s in no_deben))
    fallas += not bien
    print(f"{'✔' if bien else '✘'} {pregunta} → {r['quebrada']['nombre'] if r['encontrado'] else r['mensaje']}")
    if r["encontrado"]:
        print("     " + " → ".join(f"{s['nombre']} ({s['km_por_el_cauce']} km)" for s in r["sectores_aguas_abajo"]))
        if r["desemboca_en"]:
            print(f"     desemboca en {r['desemboca_en']['nombre']} a {r['desemboca_en']['km_por_el_cauce']} km")

for punto, donde in NO_ASIGNAR:
    r = aguas_abajo(punto)
    fallas += r["encontrado"]
    print(f"{'✘' if r['encontrado'] else '✔'} {punto} ({donde}) → {r.get('mensaje') or r['quebrada']['nombre']}")

print("\nTodo bien." if not fallas else f"\n{fallas} caso(s) no salieron como se esperaba.")
sys.exit(1 if fallas else 0)

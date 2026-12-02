"""Descarga de OpenStreetMap los espacios abiertos de Lurigancho-Chosica.

Parques, losas deportivas, estadios y plazas: son candidatos a punto seguro o de
reunión. OSM casi no tiene puntos de evacuación oficiales en el distrito, así que
el día 3 la función punto_seguro() elegirá el espacio abierto más cercano que esté
en un sector de riesgo bajo y lejos de una quebrada. El asistente debe aclarar que
no es un punto oficial y que conviene confirmarlo con la municipalidad.

Correr: uv run python scripts/descargar_espacios.py
"""
from descargar_osm import AREA, a_puntos, guardar, overpass

CONSULTA = AREA + (
    '(nwr["leisure"~"^(park|pitch|stadium|sports_centre|playground)$"](area.d);'
    'nwr["place"="square"](area.d);'
    'nwr["emergency"="assembly_point"](area.d););'
)

if __name__ == "__main__":
    print("Descargando espacios abiertos...")
    guardar("espacios_abiertos", a_puntos(overpass(CONSULTA)["elements"]))

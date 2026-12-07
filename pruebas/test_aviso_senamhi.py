"""Pruebas de scripts/descargar_aviso.py sin internet: cómo se resume el aviso del SENAMHI.

El distrito de estas pruebas es un cuadrado de 10 x 10 y los polígonos del aviso son rectángulos, así los
porcentajes se saben de memoria: una tira de 0,05 de ancho tapa el 0,5 % del distrito.
"""
from datetime import datetime

import pytest
from shapely.geometry import box, mapping

from app import herramientas as h
from scripts import descargar_aviso as d

DISTRITO = box(0, 0, 10, 10)
SECTORES = [("Oeste", box(0, 0, 5, 10)), ("Este", box(5, 0, 10, 10))]
MITAD_OESTE, TIRA_ESTE, OTRA_TIRA = box(0, 0, 5, 10), box(9.95, 0, 10, 10), box(9.85, 0, 9.92, 10)   # 50 %, 0,5 % y 0,7 %


def zona(nivel, geometria, distrito="LURIGANCHO"):
    return {"properties": {"nivel": nivel, "nombdist": distrito, "nombprov": "LIMA",
                           "descripcion": f"descripción del {nivel}", "recomendacion": f"recomendación del {nivel}"},
            "geometry": mapping(geometria)}


def resumir(*zonas):
    return d.resumir(list(zonas), DISTRITO, SECTORES, "2026-12-07", datetime.now(d.LIMA))


def test_sin_zonas_no_hay_aviso():
    a = resumir()
    assert a["vigente"] is False and a["nivel"] is None and a["pct_distrito"] == 0 and a["nivel_en_el_borde"] is None
    assert "no incluye ninguna zona" in a["nota"]


def test_un_aviso_que_cubre_medio_distrito_cuenta_con_su_nivel():
    a = resumir(zona("Nivel 3", MITAD_OESTE))
    assert a["vigente"] and a["cubre_lurigancho"] and a["nivel"] == "Nivel 3" and a["pct_distrito"] == 50.0
    assert "Oeste" in a["sectores_que_toca"] and a["nivel_en_el_borde"] is None
    assert resumir(zona("Nivel 3", box(0, 0, 4, 10)))["sectores_que_toca"] == ["Oeste"]     # no llega al sector Este
    assert a["descripcion"] == "descripción del Nivel 3"


def test_una_tira_en_el_borde_no_cuenta_como_aviso():
    a = resumir(zona("Nivel 4", TIRA_ESTE))
    assert a["vigente"] is False and a["nivel"] is None and a["pct_distrito"] == 0.5
    assert a["nivel_en_el_borde"] == "Nivel 4" and "solo toca el borde" in a["nota"]


def test_una_tira_de_nivel_alto_no_le_sube_el_nivel_al_resto_del_distrito():
    a = resumir(zona("Nivel 2", MITAD_OESTE), zona("Nivel 3", TIRA_ESTE))
    assert a["vigente"] and a["nivel"] == "Nivel 2" and a["nivel_en_el_borde"] == "Nivel 3"
    assert a["pct_por_nivel_o_mayor"] == {"Nivel 2": 50.5, "Nivel 3": 0.5}
    assert a["descripcion"] == "descripción del Nivel 2"          # la del nivel que vale, no la de la tira
    assert "no llega al mínimo" in a["nota"]


def test_dos_tiras_de_nivel_3_y_4_suman_como_nivel_3():
    a = resumir(zona("Nivel 3", OTRA_TIRA), zona("Nivel 4", TIRA_ESTE))      # 0,7 % + 0,5 % = 1,2 % de Nivel 3 o más
    assert a["vigente"] and a["nivel"] == "Nivel 3" and a["nivel_en_el_borde"] == "Nivel 4"


def test_los_distritos_vecinos_se_anotan_pero_no_cuentan():
    a = resumir(zona("Nivel 3", box(10, 0, 12, 10), distrito="SANTA EULALIA"))
    assert a["vigente"] is False and a["nivel"] is None
    assert a["distritos_vecinos"] == [{"distrito": "Santa Eulalia", "provincia": "Lima", "nivel": "Nivel 3"}]


@pytest.mark.parametrize("zonas, vigente, sube", [
    ([("Nivel 2", MITAD_OESTE)], True, False),                           # aviso de verdad, pero de Nivel 2
    ([("Nivel 2", MITAD_OESTE), ("Nivel 3", TIRA_ESTE)], True, False),   # la tira de Nivel 3 no lo convierte en detonante
    ([("Nivel 3", MITAD_OESTE)], True, True),
    ([("Nivel 4", TIRA_ESTE)], False, False),                            # solo en el borde
])
def test_lo_que_guarda_el_script_y_la_regla_del_nivel_3_van_juntos(monkeypatch, zonas, vigente, sube):
    guardado, de_verdad = resumir(*[zona(n, g) for n, g in zonas]), h._leer
    monkeypatch.setattr(h, "_leer", lambda nombre: guardado if nombre == "senamhi/aviso_hoy.json" else de_verdad(nombre))
    aviso = h.aviso_vigente()
    assert aviso["vigente_en_lurigancho"] is vigente and aviso["sube_la_alerta"] is sube

"""Pruebas de app/herramientas.py. No usan internet ni Gemini: solo leen data/.

Correr desde la raíz del repo:
    uv run pytest
"""
import copy
from datetime import datetime, timedelta, timezone

import pytest

from app import herramientas as h


# ------------------------------ buscar el sector ------------------------------

@pytest.mark.parametrize("texto, sector", [
    ("Pedregal", "Pedregal Alto"),
    ("vivo en el pedregal", "Pedregal Alto"),
    ("PEDREGAL ALTO", "Pedregal Alto"),
    ("Ñaña, alameda", None),                      # no adivina: no hay un sector que se llame así
    ("Carapongo", "Carapongo"),
    ("Jicamarca", "Jicamarca Anexo 8"),
    ("Quirio", "La Esperanza"),                   # por los registros del INGEMMET
    ("Carossio", "San Antonio"),
    ("-11.937, -76.697", "Villa Chosicana"),      # latitud, longitud
    ("-76.697, -11.937", "Villa Chosicana"),      # al revés también se entiende
    ("-12.10, -77.03", None),                     # Miraflores: fuera del distrito
    ("Rayos de Sol", None),                       # no es un sector ni un lugar registrado
    ("", None),
])
def test_buscar_sector(texto, sector):
    r = h.buscar_sector(texto)
    assert r["encontrado"] == (sector is not None)
    if sector:
        assert r["sector"]["nombre"] == sector


def test_buscar_sector_ambiguo_da_sugerencias_en_vez_de_adivinar():
    r = h.buscar_sector("Huaycoloro")
    assert not r["encontrado"] and len(r["sugerencias"]) > 1


def test_riesgo_cita_fuente_y_hora_y_no_usa_porcentaje():
    r = h.riesgo_sector("Pedregal")
    assert r["nivel"] in ("bajo", "medio", "alto") and 0 <= r["indice"] <= 100
    assert r["fuente"] and r["hora_dato"] and r["aviso_legal"]
    assert "no es la probabilidad" in r["indice_explicacion"]


# ------------------------------ quebradas y aguas abajo ------------------------------

@pytest.mark.parametrize("ubicacion, quebrada, deben, no_deben", [
    ("Pedregal", "Quebrada Pedregal", ["San Antonio", "Pedregal Alto", "La Rivera"], []),
    ("Quirio", "Quebrada Quirio", ["La Esperanza", "Nicolás de Piérola"], ["Pedregal Alto"]),
    ("Carosio", "Quebrada Carossio", ["San Antonio"], []),
    ("Rayos de Sol", "Quebrada Rayos de Sol", ["San Antonio"], []),
    ("Corrales", "Quebrada Rayos de Sol", ["San Antonio"], []),
    ("Huaycoloro", "Quebrada Huaycoloro", ["Las Praderas de Huachipa", "Santa María de Huachipa"], ["Pedregal Alto"]),
    # Un punto en la parte alta de la quebrada Pedregal: lo que queda más arriba ya no sale
    ("-11.9221, -76.7023", "Quebrada Pedregal", ["Pedregal Alto", "3 de Octubre"],
     ["Asociación de vivienda Virgen de Guadalupe"]),
    ("-12.0018, -76.9179", "Quebrada Huaycoloro", ["Santa María de Huachipa"], ["Los Aviadores"]),
])
def test_aguas_abajo(ubicacion, quebrada, deben, no_deben):
    r = h.aguas_abajo(ubicacion)
    assert r["encontrado"] and r["quebrada"]["nombre"] == quebrada
    nombres = [s["nombre"] for s in r["sectores_aguas_abajo"]]
    assert all(s in nombres for s in deben) and not any(s in nombres for s in no_deben)
    kms = [s["km_por_el_cauce"] for s in r["sectores_aguas_abajo"]]
    assert kms == sorted(kms)                         # de arriba hacia abajo
    assert "no un tiempo de llegada" in r["nota"]     # nunca se promete cuándo llega


@pytest.mark.parametrize("punto", [
    "-11.9360, -76.6975",   # centro de Chosica, a más de 300 m de cualquier cauce
    "-11.9936, -76.9491",   # Huachipa plana, encima de un cauce que sale solo del modelo de elevación
    "-11.80, -76.70",       # fuera del distrito
])
def test_un_punto_lejos_de_un_cauce_confirmado_no_se_asigna(punto):
    assert not h.aguas_abajo(punto)["encontrado"]


def test_el_recorrido_empieza_en_el_punto_y_baja_hasta_el_rio():
    r = h.aguas_abajo("-11.9221, -76.7023", con_recorrido=True)
    linea = r["recorrido"]["coordinates"]
    assert abs(linea[0][0] - -76.7023) < 0.002 and abs(linea[0][1] - -11.9221) < 0.002
    assert linea[-1][1] < linea[0][1]                 # termina más al sur: en el Rímac
    assert r["desemboca_en"]["nombre"] == "Río Rímac" and r["desemboca_en"]["sectores_rio_abajo"]


# ------------------------------ alerta y umbral de lluvia ------------------------------

@pytest.fixture
def datos(monkeypatch):
    """Permite cambiar el pronóstico y el aviso de hoy sin tocar los archivos de data/."""
    original, cambiados = h._leer, {}
    pronostico = copy.deepcopy(original("pronostico.json"))
    ahora = datetime.now(timezone.utc)
    pronostico.update({"desde_utc": ahora.isoformat(), "hasta_utc": (ahora + timedelta(hours=48)).isoformat()})
    pronostico["distrito"] = {"promedio_mm": 1.0, "maximo_mm": 2.0}
    pronostico["alrededores_maximo_mm"] = 3.0
    cambiados["pronostico.json"] = pronostico
    cambiados["senamhi/aviso_hoy.json"] = {"vigente": False, "cubre_lurigancho": False, "fecha_consulta": "hoy",
                                           "nivel": None, "fin": None, "fuente": "SENAMHI", "url": ""}
    monkeypatch.setattr(h, "_leer", lambda nombre: cambiados.get(nombre, original(nombre)))
    return cambiados


def test_sin_detonante_la_alerta_es_normal(datos):
    a = h.alerta("Pedregal")
    assert a["nivel_alerta"] == "normal" and not a["hay_detonante"] and a["datos_que_faltan"] == []


@pytest.mark.parametrize("mm, supera", [(h.UMBRAL_LLUVIA_MM - 0.1, False), (h.UMBRAL_LLUVIA_MM, True), (40, True)])
def test_umbral_de_lluvia_mira_el_maximo_del_distrito(datos, mm, supera):
    datos["pronostico.json"]["distrito"]["maximo_mm"] = mm
    assert h.pronostico_lluvia("Pedregal")["supera_umbral"] is supera
    assert h.alerta("Pedregal")["hay_detonante"] is supera


def test_la_lluvia_en_los_alrededores_no_decide(datos):
    datos["pronostico.json"]["alrededores_maximo_mm"] = 60   # llueve fuerte en la sierra, no en el distrito
    assert h.pronostico_lluvia()["supera_umbral"] is False


@pytest.mark.parametrize("sector, riesgo, nivel", [("Pedregal Alto", "alto", "alerta alta"),
                                                   ("Carapongo", "medio", "alerta"),
                                                   ("Las Brisas de Huachipa", "bajo", "atención")])
def test_con_aviso_del_senamhi_el_nivel_depende_del_riesgo_del_sector(datos, sector, riesgo, nivel):
    datos["senamhi/aviso_hoy.json"].update({"vigente": True, "cubre_lurigancho": True, "nivel": 3, "fin": "mañana"})
    a = h.alerta(sector)
    assert a["riesgo"]["nivel"] == riesgo and a["nivel_alerta"] == nivel
    assert a["nivel_alerta"] in h.NIVELES_ALERTA and "alarma" not in a["nivel_alerta"]   # VIGÍA nunca emite "alarma"


def test_un_aviso_para_otro_distrito_no_cuenta(datos):
    datos["senamhi/aviso_hoy.json"].update({"vigente": True, "cubre_lurigancho": False, "nivel": 3})
    assert h.alerta("Pedregal")["nivel_alerta"] == "normal"


@pytest.mark.parametrize("nivel, sube", [("Nivel 2", False), ("Nivel 3", True), ("Nivel 4", True), (2, False),
                                         ("Aviso especial", True)])    # un nivel que no se entiende cuenta: mejor avisar de más
def test_el_aviso_de_quebradas_sube_la_alerta_desde_el_nivel_3(datos, nivel, sube):
    datos["senamhi/aviso_hoy.json"].update({"vigente": True, "cubre_lurigancho": True, "nivel": nivel})
    aviso, a = h.aviso_vigente(), h.alerta("Pedregal")
    assert aviso["vigente_en_lurigancho"] is True and aviso["nivel"] == nivel      # el aviso se informa siempre
    assert aviso["sube_la_alerta"] is sube and f"Nivel {h.AVISO_NIVEL_MINIMO}" in aviso["regla_de_alerta"]
    assert a["hay_detonante"] is sube and a["nivel_alerta"] == ("alerta alta" if sube else "normal")
    assert a["datos_que_faltan"] == [] and a["aviso"]["nivel"] == nivel            # el asistente lo ve aunque no suba


def test_un_aviso_viejo_no_dice_si_sube_la_alerta(datos):
    datos["senamhi/aviso_hoy.json"].update({"vigente": True, "cubre_lurigancho": True, "nivel": "Nivel 4",
                                            "fecha_consulta": "2026-01-01T13:00-05:00"})
    aviso, a = h.aviso_vigente(), h.alerta("Pedregal")
    assert aviso["desactualizado"] and aviso["vigente_en_lurigancho"] is None and aviso["sube_la_alerta"] is None
    assert a["nivel_alerta"] == "normal" and "aviso del SENAMHI actualizado" in a["datos_que_faltan"]


def test_con_el_pronostico_vencido_se_dice_que_falta_el_dato(datos):
    ayer = datetime.now(timezone.utc) - timedelta(days=1)
    datos["pronostico.json"]["hasta_utc"] = ayer.isoformat()
    datos["pronostico.json"]["distrito"]["maximo_mm"] = 50   # aunque el archivo viejo diga que llueve mucho
    lluvia, a = h.pronostico_lluvia(), h.alerta("Pedregal")
    assert lluvia["desactualizado"] and lluvia["supera_umbral"] is None
    assert a["nivel_alerta"] == "normal" and "pronóstico de lluvia actualizado" in a["datos_que_faltan"]


# ------------------------------ modo Repetición (marzo de 2023) ------------------------------

def test_repeticion_13_de_marzo_aviso_rojo_y_lluvia():
    a = h.alerta("Pedregal", "2023-03-13")
    assert a["nivel_alerta"] == "alerta alta" and len(a["razones"]) == 2
    assert a["repeticion"] and a["fecha_simulada"] == "2023-03-13" and "SIMULACIÓN" in a["repeticion_nota"]
    assert a["aviso"]["nivel"] == "rojo" and "no es el aviso de activación de quebradas" in a["aviso"]["nota"]
    assert a["lluvia"]["supera_umbral"] and not a["lluvia"]["desactualizado"]


def test_repeticion_18_de_marzo_hubo_huaicos_y_no_habia_detonante():
    """El caso que VIGÍA no habría anticipado: se muestra tal cual, no se esconde."""
    a = h.alerta("Pedregal", "2023-03-18")
    assert a["nivel_alerta"] == "normal" and a["hubo_huaicos_en_el_distrito"]
    dia = next(d for d in h.repeticion()["dias"] if d["fecha"] == "2023-03-18")
    assert dia["hubo_huaicos"] and not dia["hay_detonante"]


def test_repeticion_el_aviso_amarillo_no_es_detonante():
    assert h.aviso_vigente(fecha="2023-03-19")["vigente_en_lurigancho"] is False
    assert h.aviso_vigente(fecha="2023-03-10")["vigente_en_lurigancho"] is True    # naranja


def test_repeticion_fuera_de_las_fechas_guardadas():
    a = h.alerta("Pedregal", "2023-04-01")
    assert not a["encontrado"] and "2023-03-08" in a["mensaje"]


def test_sin_fecha_no_se_mezcla_con_la_repeticion(datos):
    a = h.alerta("Pedregal")
    assert "repeticion" not in a and "repeticion" not in a["lluvia"] and "repeticion" not in a["aviso"]

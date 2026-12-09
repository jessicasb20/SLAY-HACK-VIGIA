"""Pruebas de la web: que las páginas y sus archivos se sirvan, que ningún texto se quede sin inglés y que
los datos que piden "Hoy", la ficha del sector y "Cómo funciona la IA" salgan bien. No usan internet.

La web no tiene compilación ni pruebas en el navegador dentro de pytest: cómo se ve se revisa con Playwright
(receta en CLAUDE.md). Aquí se prueba lo que se puede comprobar leyendo los archivos y llamando al API.
"""
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main

WEB = Path(__file__).resolve().parent.parent / "web"
CADENA = r'"((?:[^"\\]|\\.)*)"'


@pytest.fixture
def cliente(monkeypatch):
    """El API de verdad, pero sin bajar datos de internet ni preguntarle a Telegram el nombre del bot."""
    monkeypatch.setattr(main.actualizar, "en_segundo_plano", lambda: False)
    monkeypatch.setattr(main.telegram, "nombre_del_bot", lambda: "vigia_de_prueba_bot")
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    return TestClient(main.app)


# ------------------------------ textos en inglés ------------------------------

class Marcados(HTMLParser):
    """Junta los textos fijos del HTML que se traducen: los de data-t y los atributos de data-t-attr."""
    VACIOS = {"input", "img", "br", "meta", "link", "hr"}

    def __init__(self):
        super().__init__()
        self.textos, self.abiertos = [], []

    def handle_starttag(self, etiqueta, atributos):
        a = dict(atributos)
        if "data-t-attr" in a:
            self.textos += [a[nombre] for nombre in a["data-t-attr"].split() if a.get(nombre)]
        if etiqueta not in self.VACIOS:
            self.abiertos.append([etiqueta, "data-t" in a, ""])

    def handle_endtag(self, etiqueta):
        while self.abiertos:
            nombre, marcado, texto = self.abiertos.pop()
            if marcado:
                self.textos.append(re.sub(r"\s+", " ", texto).strip())
            if nombre == etiqueta:
                break

    def handle_data(self, datos):
        for abierto in self.abiertos:
            abierto[2] += datos


def textos_de_js(codigo: str) -> list:
    """Los textos que el código pasa por t("...") o t(`...`)."""
    return ([m.replace('\\"', '"') for m in re.findall(r"(?<![\w.])t\(\s*" + CADENA, codigo)]
            + re.findall(r"(?<![\w.])t\(\s*`([^`$]*)`", codigo))


def textos_usados(archivo: str) -> list:
    contenido = (WEB / archivo).read_text(encoding="utf-8")
    if not archivo.endswith(".html"):
        return textos_de_js(contenido)
    lector = Marcados()
    lector.feed(re.sub(r"<script\b.*?</script>", "", contenido, flags=re.S))
    return lector.textos + textos_de_js("\n".join(re.findall(r"<script>(.*?)</script>", contenido, re.S)))


def textos_con_ingles() -> set:
    """Las claves de los diccionarios VIGIA.traducciones("en", {...}) de web/textos-en.js y web/reportar.js."""
    claves = set()
    for archivo in ("textos-en.js", "reportar.js"):
        codigo = (WEB / archivo).read_text(encoding="utf-8")
        claves |= {m.replace('\\"', '"') for m in re.findall(r"^\s*" + CADENA + r"\s*:", codigo, re.M)}
    return claves


def test_ningun_texto_de_la_pagina_principal_se_queda_sin_ingles():
    con_ingles = textos_con_ingles()
    faltan = {texto: archivo for archivo in ("index.html", "inicio.js", "reportar.js")
              for texto in textos_usados(archivo) if texto and texto != "…" and texto not in con_ingles}
    assert not faltan, f"Agrega estos textos a web/textos-en.js (o al diccionario de web/reportar.js): {faltan}"
    assert len(con_ingles) > 300                       # si baja mucho, la prueba dejó de leer los diccionarios


def test_como_funciona_trae_cada_parrafo_en_los_dos_idiomas():
    pagina = (WEB / "como-funciona.html").read_text(encoding="utf-8")
    cuerpo = re.sub(r"<script\b.*?</script>", "", pagina[pagina.index("<body"):], flags=re.S)
    en_es, en_en = len(re.findall(r'\blang="es"', cuerpo)), len(re.findall(r'\blang="en"', cuerpo))
    assert en_es > 100 and abs(en_es - en_en) <= 5, f'lang="es": {en_es}, lang="en": {en_en}'
    assert 'id="creditos"' in pagina                   # ahí llega el enlace "Créditos" del mapa


def test_los_textos_publicos_no_llaman_probabilidad_ni_porcentaje_al_indice():
    """Regla del proyecto: el riesgo es un índice relativo de 0 a 100, nunca un "%" ni una probabilidad."""
    for archivo in ("inicio.js", "textos-en.js"):
        codigo = (WEB / archivo).read_text(encoding="utf-8")
        assert not re.search(r"\$\{[^}]*riesgo[^}]*\}\s*%", codigo), archivo
        assert not re.search(r"(?i)probability of (a )?(debris|flood)", codigo.replace("not the probability", "")), archivo


# ------------------------------ páginas y archivos ------------------------------

def test_las_paginas_y_sus_archivos_se_sirven(cliente):
    inicio = cliente.get("/")
    assert inicio.status_code == 200 and 'id="panel-hoy"' in inicio.text and 'id="reportar-boton"' in inicio.text
    for ruta in re.findall(r'<script src="(/static/[^"]+)"', inicio.text):
        assert cliente.get(ruta).status_code == 200, ruta
    assert {"/static/comun.js", "/static/textos-en.js", "/static/inicio.js", "/static/reportar.js"} <= set(
        re.findall(r'<script src="(/static/[^"]+)"', inicio.text))
    for ruta in ("/como-funciona", "/how-it-works"):
        pagina = cliente.get(ruta)
        assert pagina.status_code == 200 and "VIGÍA" in pagina.text and "/static/comun.js" in pagina.text
    assert cliente.get("/api/salud").json()["ok"] is True


def test_la_pagina_principal_carga_los_textos_antes_que_el_codigo_que_los_usa(cliente):
    orden = [cliente.get("/").text.index(f"/static/{archivo}") for archivo in
             ("comun.js", "textos-en.js", "inicio.js", "reportar.js")]
    assert orden == sorted(orden)


# ------------------------------ datos de la instalación y código QR ------------------------------

def test_config_da_el_bot_y_solo_un_identificador_de_google_de_verdad(cliente, monkeypatch):
    assert cliente.get("/api/config").json() == {"google_client_id": None, "telegram_bot": "vigia_de_prueba_bot",
                                                 "telegram_enlace": "https://t.me/vigia_de_prueba_bot"}
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "pega_aqui_tu_id")                  # el valor de ejemplo no cuenta
    assert cliente.get("/api/config").json()["google_client_id"] is None
    monkeypatch.setenv("GOOGLE_CLIENT_ID", " 123-abc.apps.googleusercontent.com ")
    assert cliente.get("/api/config").json()["google_client_id"] == "123-abc.apps.googleusercontent.com"
    # Lo único que sale de la instalación: nada de claves ni tokens
    assert set(cliente.get("/api/config").json()) == {"google_client_id", "telegram_bot", "telegram_enlace"}


def test_el_qr_abre_el_bot_y_con_sector_lleva_el_id_para_suscribir(cliente, monkeypatch):
    general, de_sector = cliente.get("/api/telegram/qr.svg"), cliente.get("/api/telegram/qr.svg?sector=S030")
    for qr in (general, de_sector):
        assert qr.status_code == 200 and qr.headers["content-type"].startswith("image/svg+xml") and qr.text.startswith("<svg")
    assert general.text != de_sector.text
    assert cliente.get("/api/telegram/qr.svg?sector=S999").status_code == 404   # no se arma un enlace con cualquier texto
    monkeypatch.setattr(main.telegram, "nombre_del_bot", lambda: None)
    assert cliente.get("/api/telegram/qr.svg").status_code == 404 and cliente.get("/api/config").json()["telegram_enlace"] is None


# ------------------------------ "Hoy en el distrito" ------------------------------

def test_el_resumen_del_distrito_cuenta_cada_sector_una_sola_vez(cliente):
    r = cliente.get("/api/resumen").json()
    assert r["hay_dato"] and r["sectores"] == 44 and r["repeticion"] is False
    for reparto in (r["por_nivel_de_alerta"], r["por_riesgo_del_terreno"]):
        assert sum(n["sectores"] for n in reparto.values()) == 44
        assert sum(n["personas"] for n in reparto.values()) == r["personas"] > 200_000
    assert [r["por_riesgo_del_terreno"][n]["sectores"] for n in ("bajo", "medio", "alto")] == [4, 15, 25]
    assert list(r["por_nivel_de_alerta"]) == ["normal", "atención", "alerta", "alerta alta"]
    assert "no significa sin riesgo" in r["nota"] and "no reemplaza" in r["aviso_legal"].lower()
    assert "chat" not in str(r).lower()                 # es un resumen: no lleva nada de las personas


def test_el_resumen_en_la_repeticion_sube_el_13_de_marzo_y_no_el_18(cliente):
    dia_13 = cliente.get("/api/resumen?fecha=2023-03-13").json()
    assert dia_13["repeticion"] and dia_13["fecha_simulada"] == "2023-03-13" and dia_13["hay_detonante"]
    assert [dia_13["por_nivel_de_alerta"][n]["sectores"] for n in ("normal", "atención", "alerta", "alerta alta")] == [0, 4, 15, 25]
    assert dia_13["hubo_huaicos_en_el_distrito"] and len(dia_13["razones"]) == 2
    assert "nivel Nivel" not in " ".join(dia_13["razones"])
    # El 18 de marzo hubo huaicos y VIGÍA no habría tenido detonante: se muestra tal cual
    dia_18 = cliente.get("/api/resumen?modo=repeticion_2023&fecha=2023-03-18").json()
    assert dia_18["hay_detonante"] is False and dia_18["hubo_huaicos_en_el_distrito"]
    assert dia_18["por_nivel_de_alerta"]["normal"]["sectores"] == 44


# ------------------------------ "Cómo funciona la IA" ------------------------------

def test_las_reglas_salen_del_codigo_y_no_copiadas_a_mano(cliente):
    r = cliente.get("/api/reglas").json()
    assert r["lluvia"]["umbral_mm"] == main.herramientas.UMBRAL_LLUVIA_MM == 15
    assert r["lluvia"]["dias_medidos"] == 1057 and 5 < r["lluvia"]["pct_dias_sobre_umbral"] < 8
    assert r["aviso_senamhi"] == {"nivel_minimo": 3, "horas_valido": 24}
    assert r["reportes"]["max_por_persona_por_hora"] == main.avisos.MAX_REPORTES_POR_HORA
    assert r["reportes"]["gravedades_que_avisan"] == ["media", "alta"]
    assert len(r["asistente"]["herramientas"]) == 9 and "sin calibrar" in r["nota"]


def test_el_resumen_del_modelo_trae_la_prueba_exigente_y_dice_que_no_es_probabilidad(cliente):
    m = cliente.get("/api/modelo/resumen").json()
    assert m["bloque_km"] == 2 and m["algoritmo"]
    # Lo que se ve en el mapa (modelo + regla de inundación) y la prueba difícil, donde vive gente
    assert m["en_el_mapa"]["auc"] == pytest.approx(0.921, abs=0.001) and m["modelo_solo"]["auc"] == pytest.approx(0.940, abs=0.001)
    assert m["donde_vive_gente"]["auc"] == pytest.approx(0.829, abs=0.001) and m["donde_vive_gente"]["lugares_probados"] == 300
    # El modelo al azar da más alto que la validación por bloques: por eso se muestra la exigente
    assert m["al_azar"]["auc"] > m["en_el_mapa"]["auc"]
    assert 80 < m["donde_vive_gente"]["pct_huaicos_ingemmet_marcados"] < m["donde_vive_gente"]["pct_inundaciones_ingemmet_marcadas"] < 100
    assert "no es una probabilidad" in m["que_mide"] and m["limites"]


def test_las_preguntas_de_prueba_del_asistente_se_pueden_leer(cliente):
    p = cliente.get("/api/asistente_pruebas").json()
    assert p["hay_dato"] is True and len(p) > 2

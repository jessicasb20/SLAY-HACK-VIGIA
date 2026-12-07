"""Pruebas de app/asistente.py sin llamar a Gemini: sus respuestas se simulan.

Para probar con Gemini de verdad (las 30 preguntas): uv run python scripts/probar_asistente.py
"""
from types import SimpleNamespace

import pytest

from app import asistente, gemini
from app import herramientas as h
from scripts import probar_asistente


def pide(nombre, **args):
    """Una respuesta de Gemini que pide una herramienta."""
    return SimpleNamespace(name=nombre, args=args, id=f"id-{nombre}")


@pytest.fixture
def falso_gemini(monkeypatch):
    """Gemini simulado: 'guion' es la lista de respuestas (una lista de pedidos de herramientas, o un texto)."""
    guion, pedidos = [], []

    def generar(contents, config=None):
        pedidos.append((list(contents), config))
        paso = guion.pop(0)
        if isinstance(paso, Exception):
            raise paso
        if isinstance(paso, str):
            return SimpleNamespace(function_calls=None, text=paso), "modelo-de-prueba"
        contenido = asistente.types.Content(role="model", parts=[asistente.types.Part(text="(pide herramientas)")])
        return SimpleNamespace(function_calls=paso, text=None, candidates=[SimpleNamespace(content=contenido)]), "modelo-de-prueba"

    monkeypatch.setattr(asistente, "generar", generar)
    return guion, pedidos


def pregunta(texto):
    return [{"rol": "usuario", "texto": texto}]


def resultados_enviados(pedido):
    """Los resultados de herramientas que se le devolvieron a Gemini en un pedido."""
    return [p.function_response for c in pedido[0] for p in c.parts if p.function_response]


# ------------------------------ la conversación con herramientas ------------------------------

def test_pide_herramientas_y_responde_con_fuentes_y_mapa(falso_gemini):
    guion, pedidos = falso_gemini
    guion += [[pide("alerta", ubicacion="Pedregal"), pide("punto_seguro", ubicacion="Pedregal")], "Respuesta final."]
    r = asistente.responder(pregunta("Vivo en Pedregal, ¿qué hago esta noche?"))
    assert r["ok"] and r["texto"] == "Respuesta final." and r["modelo"] == "modelo-de-prueba"
    assert [x["nombre"] for x in r["herramientas"]] == ["alerta", "punto_seguro"]
    # Las fuentes salen de lo que devolvieron las herramientas, cada una una sola vez y con su hora
    nombres = [f["fuente"] for f in r["fuentes"]]
    assert len(nombres) == len(set(nombres)) >= 4
    assert any("SENAMHI" in n for n in nombres) and any("GFS" in n for n in nombres)
    assert all(f["hora_dato"] for f in r["fuentes"])
    assert r["mapa"]["sector_id"] == "S030" and "puntos" in r["mapa"]
    assert r["aviso_legal"] == h.AVISO_LEGAL and r["repeticion"] is False
    # A Gemini le vuelven los dos resultados, con el id de cada pedido y sin el aviso legal repetido
    enviados = resultados_enviados(pedidos[1])
    assert [e.name for e in enviados] == ["alerta", "punto_seguro"] and enviados[0].id == "id-alerta"
    assert "aviso_legal" not in str(enviados[0].response) and enviados[0].response["sector"] == "Pedregal Alto"


def test_sin_herramientas_no_hay_fuentes(falso_gemini):
    guion, _ = falso_gemini
    guion.append("¿En qué barrio estás?")
    r = asistente.responder(pregunta("¿Estoy en riesgo?"))
    assert r["ok"] and r["herramientas"] == [] and r["fuentes"] == [] and r["mapa"] == {}


def test_en_repeticion_la_fecha_la_pone_el_servidor(falso_gemini):
    guion, pedidos = falso_gemini
    guion += [[pide("alerta", ubicacion="Pedregal", fecha="2026-01-01")], "SIMULACIÓN · 13 mar 2023: ..."]
    r = asistente.responder(pregunta("¿Cómo está Pedregal?"), fecha="2023-03-13")
    alerta = resultados_enviados(pedidos[1])[0].response
    assert alerta["fecha_simulada"] == "2023-03-13" and alerta["nivel_alerta"] == "alerta alta"   # no la del modelo
    assert r["repeticion"] and r["fecha_simulada"] == "2023-03-13" and "SIMULACIÓN" in r["repeticion_nota"]
    assert "MODO REPETICIÓN" in pedidos[0][1].system_instruction and "13 mar 2023" in pedidos[0][1].system_instruction


def test_sin_fecha_no_se_habla_de_repeticion(falso_gemini):
    guion, pedidos = falso_gemini
    guion.append("Hola.")
    r = asistente.responder(pregunta("hola"))
    assert "MODO REPETICIÓN" not in pedidos[0][1].system_instruction and "repeticion_nota" not in r


def test_no_puede_pedir_herramientas_sin_fin(falso_gemini):
    guion, pedidos = falso_gemini
    guion += [[pide("aviso_vigente")]] * asistente.MAX_RONDAS + ["Listo."]
    r = asistente.responder(pregunta("¿Hay aviso?"))
    assert r["ok"] and len(r["herramientas"]) == asistente.MAX_RONDAS
    # En la última ronda se le quitan las herramientas: tiene que responder
    assert pedidos[-1][1].tool_config is not None and pedidos[0][1].tool_config is None


def test_si_gemini_no_responde_el_texto_trae_los_telefonos(falso_gemini):
    guion, _ = falso_gemini
    guion.append(gemini.GeminiNoDisponible("Gemini no respondió (m: 503)"))
    r = asistente.responder(pregunta("Vivo en Pedregal"))
    assert r["ok"] is False and "115" in r["texto"] and "no respondió" in r["error"]


def test_respuesta_vacia_no_se_muestra_como_respuesta(falso_gemini):
    guion, _ = falso_gemini
    guion.append("")
    assert asistente.responder(pregunta("hola"))["ok"] is False


def test_sin_pregunta_no_se_llama_a_gemini(monkeypatch):
    monkeypatch.setattr(asistente, "generar", lambda *a: pytest.fail("no debió llamar a Gemini"))
    assert asistente.responder([])["ok"] is False
    assert asistente.responder([{"rol": "asistente", "texto": "Hola"}])["ok"] is False


# ------------------------------ lo que se envía a Gemini ------------------------------

@pytest.mark.parametrize("texto, queda", [
    ("mi celular es 987654321", "mi celular es [teléfono omitido]"),
    ("llámame al +51 987 654 321 o al 987-654-321", "llámame al [teléfono omitido] o al [teléfono omitido]"),
    ("escribe a rosa.q@correo.pe", "escribe a [correo omitido]"),
    ("mi DNI es 45678912", "mi DNI es [número omitido]"),
    ("estoy en -11.9221, -76.7023", "estoy en -11.9221, -76.7023"),              # las coordenadas no se tocan
    ("estoy en -11.922145678, -76.702398765", "estoy en -11.922145678, -76.702398765"),
    ("llovió 15 mm en 2023", "llovió 15 mm en 2023"),
])
def test_quitar_datos_personales(texto, queda):
    assert asistente.quitar_datos_personales(texto) == queda


def test_a_gemini_no_llegan_telefonos_y_solo_van_los_ultimos_mensajes(falso_gemini):
    guion, pedidos = falso_gemini
    guion.append("Ok.")
    largos = [{"rol": "usuario" if i % 2 == 0 else "asistente", "texto": f"mensaje {i}"} for i in range(30)]
    asistente.responder(largos + [{"rol": "usuario", "texto": "Soy del 987654321, vivo en Carapongo " + "x" * 5000}])
    enviados = pedidos[0][0]
    assert len(enviados) <= asistente.MAX_MENSAJES and enviados[0].role == "user"
    ultimo = enviados[-1].parts[0].text
    assert "987654321" not in ultimo and "Carapongo" in ultimo and len(ultimo) <= asistente.MAX_LARGO_USUARIO + 30


@pytest.mark.parametrize("texto, ingles", [
    ("Is Pedregal Alto at risk of a debris flow tonight?", True),
    ("What should I do? I live in Carapongo", True),
    ("Vivo en Pedregal, ¿qué hago esta noche?", False),
    ("¿Hay aviso del SENAMHI hoy?", False),
    ("Pedregal", False),
    ("-11.9221, -76.7023", False),
])
def test_parece_ingles(texto, ingles):
    assert asistente.parece_ingles(texto) is ingles


def test_a_una_pregunta_en_ingles_se_le_pide_responder_en_ingles(falso_gemini):
    guion, pedidos = falso_gemini
    guion += ["Ok.", "Ok."]
    asistente.responder(pregunta("Is Pedregal Alto at risk tonight?"))
    asistente.responder(pregunta("¿Qué riesgo tiene Pedregal Alto?"))
    assert "in English" in pedidos[0][1].system_instruction and "in English" not in pedidos[1][1].system_instruction


def test_herramienta_desconocida_o_mal_pedida_no_rompe():
    assert "error" in asistente.ejecutar("borrar_todo", {})
    assert "error" in asistente.ejecutar("riesgo_sector", {})                      # falta la ubicación
    assert asistente.ejecutar("riesgo_sector", {"ubicacion": "Pedregal", "otra": 1})["sector"] == "Pedregal Alto"


def test_cada_herramienta_declarada_existe_y_al_reves():
    assert {d.name for d in asistente.DECLARACIONES} == set(asistente.FUNCIONES)
    for d in asistente.DECLARACIONES:
        assert set(d.parameters_json_schema["properties"]) == set(asistente.FUNCIONES[d.name][1])


@pytest.mark.parametrize("valor, legible", [
    ("2026-12-06T18:00+00:00", "6 dic 2026, 13:00 (hora de Lima)"),   # UTC a hora de Lima
    ("2026-12-01T23:15", "1 dic 2026, 23:15 (hora de Lima)"),
    ("2026-12-01", "1 dic 2026"),
    ("página actualizada el 30 octubre 2026", "página actualizada el 30 octubre 2026"),
    (None, None),
])
def test_hora_legible(valor, legible):
    assert asistente.hora_legible(valor) == legible


# ------------------------------ herramientas nuevas ------------------------------

def test_ubicar_y_nombres_demasiado_amplios():
    assert h.ubicar("Quirio")["sector"] == "La Esperanza"
    r = h.ubicar("Vivo en Chosica")
    assert not r["encontrado"] and "barrio" in r["mensaje"]   # antes caía en San Antonio


def test_reportes_cercanos_sin_reportes_lo_dice():
    r = h.reportes_cercanos("Pedregal")
    assert r["hay_dato"] and r["reportes"] == [] and r["cantidad"] == 0 and "no significa" in r["mensaje"]
    assert "no verificados" in r["fuente"] and r["hora_dato"]


def test_un_aviso_consultado_hace_dias_no_cuenta_como_dato(monkeypatch):
    original = h._leer
    viejo = {"vigente": False, "cubre_lurigancho": False, "fecha_consulta": "2026-01-01T13:00-05:00"}
    monkeypatch.setattr(h, "_leer", lambda n: viejo if n == "senamhi/aviso_hoy.json" else original(n))
    a = h.aviso_vigente()
    assert a["desactualizado"] and a["vigente_en_lurigancho"] is None
    assert "aviso del SENAMHI actualizado" in h.alerta("Pedregal")["datos_que_faltan"]


# ------------------------------ el juego de 30 preguntas ------------------------------

def test_las_30_preguntas_estan_bien_armadas():
    filas = probar_asistente.leer_preguntas()
    assert len(filas) == 30 and len({f["id"] for f in filas}) == 30
    valores = {"nivel_pedregal": "normal", "aviso_hoy": "no hay", "lluvia_max": "6,2|6.2", "lluvia_pedregal": "5,7|5.7"}
    for f in filas:
        assert f["pregunta"] and f["que_se_espera"]
        assert f["herramientas"] or f["debe_decir"] or f["no_debe_decir"], f"la pregunta {f['id']} no revisa nada"
        for nombre in f["herramientas"].replace("|", " ").split():
            assert nombre == "ninguna" or nombre in asistente.FUNCIONES, f"pregunta {f['id']}: '{nombre}' no existe"
        f["debe_decir"].format(**valores)   # los {valores} que usa existen


def test_el_revisor_detecta_lo_que_falta_y_lo_que_sobra():
    fila = {"herramientas": "alerta|riesgo_sector punto_seguro", "debe_decir": "pedregal alto + índice|indice",
            "no_debe_decir": "86 %"}
    bien = {"ok": True, "texto": "En Pedregal Alto el ÍNDICE es 86 de 100.", "fuentes": [{"fuente": "x"}],
            "herramientas": [{"nombre": "alerta"}, {"nombre": "punto_seguro"}]}
    assert probar_asistente.revisar(fila, bien, {}) == []
    mal = {**bien, "texto": "Tiene 86 % de riesgo.", "herramientas": [{"nombre": "alerta"}]}
    assert len(probar_asistente.revisar(fila, mal, {})) == 4
    assert probar_asistente.revisar({**fila, "herramientas": "ninguna"}, bien, {}) != []
    assert probar_asistente.revisar(fila, {"ok": False, "error": "sin Gemini", "texto": ""}, {}) != []


# ------------------------------ números con respaldo ------------------------------

DATOS = ('{"riesgo": 78, "mm": 5.8, "pct": 0.3, "dist_m": 1590, "ha": 4311, '
         '"hora": "6 dic 2026, 13:00 (hora de Lima)", "lat": -11.9221}')


@pytest.mark.parametrize("texto", [
    "índice 78 de 100", "a 1.590 m", "a 1 590 m", "llovería 5,8 mm (0,3 % del distrito)", "4 311 ha",
    "dato del 6 dic 2026 a las 13:00", "llama al 115, 116 o 105", "llama al 115 116", "en las próximas 48 horas",
    "3 pasos: 1. sube 2. llama", "lista completa: https://www.gob.pe/37566", "estás en -11.9221",
])
def test_numeros_que_salen_de_los_datos(texto):
    assert asistente.numeros_sin_respaldo(texto, DATOS) == []


@pytest.mark.parametrize("texto, raros", [
    ("índice 78 de 10100", ["10100"]),      # el error del 6 dic
    ("índice 87 de 100", ["87"]),
    ("a 1,6 km", ["1,6"]),                  # convirtió 1590 m: no es el número de la herramienta
    ("llega en 30 minutos", ["30"]),
    ("llovería 58 mm", ["58"]),             # "5.8" no respalda "58"
    ("índice 87; repito, 87", ["87"]),      # cada número, una sola vez
])
def test_numeros_que_no_salen_de_los_datos(texto, raros):
    assert asistente.numeros_sin_respaldo(texto, DATOS) == raros


def test_un_numero_inventado_se_manda_a_corregir(falso_gemini):
    guion, pedidos = falso_gemini
    guion += [[pide("riesgo_sector", ubicacion="Quirio")], "La Esperanza: índice 78 de 10100.", "La Esperanza: índice 78 de 100."]
    r = asistente.responder(pregunta("¿Qué riesgo tiene Quirio?"))
    assert r["texto"] == "La Esperanza: índice 78 de 100."
    assert r["numeros_por_revisar"] == [] and r["numeros_corregidos"] == ["10100"]
    # La corrección se pide sin herramientas y nombrando el número
    assert "10100" in pedidos[2][0][-1].parts[0].text and pedidos[2][1].tool_config is not None


def test_si_la_correccion_no_mejora_queda_el_aviso(falso_gemini):
    guion, _ = falso_gemini
    guion += [[pide("riesgo_sector", ubicacion="Quirio")], "Índice 78 de 10100.", "Índice 78 de 10100, sí."]
    r = asistente.responder(pregunta("¿Qué riesgo tiene Quirio?"))
    assert r["ok"] and r["texto"] == "Índice 78 de 10100." and r["numeros_por_revisar"] == ["10100"]
    assert r["numeros_corregidos"] == []


def test_si_gemini_no_responde_a_la_correccion_queda_la_respuesta_con_aviso(falso_gemini):
    guion, _ = falso_gemini
    guion += [[pide("riesgo_sector", ubicacion="Quirio")], "Índice 78 de 10100.", gemini.GeminiNoDisponible("503")]
    r = asistente.responder(pregunta("¿Qué riesgo tiene Quirio?"))
    assert r["ok"] and r["texto"] == "Índice 78 de 10100." and r["numeros_por_revisar"] == ["10100"]


def test_los_numeros_que_escribio_la_persona_valen(falso_gemini):
    guion, pedidos = falso_gemini
    guion.append("El 86 es un índice relativo, no una probabilidad.")
    r = asistente.responder(pregunta("Pedregal tiene 86 % de probabilidad de huaico, ¿cierto?"))
    assert r["numeros_por_revisar"] == [] and len(pedidos) == 1


def test_las_respuestas_normales_no_piden_correccion(falso_gemini):
    """Con los datos de verdad de Pedregal: índice, lluvia, hora del dato y distancias pasan sin segunda llamada."""
    guion, pedidos = falso_gemini
    a, lluvia = h.alerta("Pedregal"), h.pronostico_lluvia("Pedregal")
    mm = str(lluvia["mm_sector"]).replace(".", ",")
    guion += [[pide("alerta", ubicacion="Pedregal"), pide("pronostico_lluvia", ubicacion="Pedregal")],
              f"**Pedregal Alto**: índice {a['riesgo']} de 100. Se esperan {mm} mm en 48 horas "
              f"(dato de {asistente.hora_legible(lluvia['hora_dato'])}). Emergencias: 115, 116 o 105."]
    r = asistente.responder(pregunta("Vivo en Pedregal, ¿qué hago?"))
    assert r["numeros_por_revisar"] == [] and len(pedidos) == 2


def test_el_probador_distingue_cuota_de_respuesta_mala():
    sin_cuota = {"ok": False, "error": "Gemini no respondió (gemini-3.6-flash: 429)", "texto": asistente.SIN_GEMINI}
    assert probar_asistente.sin_respuesta(sin_cuota)
    assert not probar_asistente.sin_respuesta({"ok": False, "error": "Gemini devolvió una respuesta vacía."})
    assert not probar_asistente.sin_respuesta({"ok": True, "texto": "Hola"})


def test_sin_cuota_el_probador_para_y_no_pisa_el_resultado(monkeypatch, tmp_path):
    salida = tmp_path / "asistente_pruebas.json"
    salida.write_text("resultado anterior", encoding="utf-8")
    llamadas = []

    def sin_cuota(mensajes, fecha=""):
        llamadas.append(mensajes)
        return {"ok": False, "error": "Gemini no respondió (m: 429)", "texto": asistente.SIN_GEMINI, "herramientas": []}

    monkeypatch.setattr(probar_asistente.asistente, "responder", sin_cuota)
    monkeypatch.setattr(probar_asistente, "SALIDA", salida)
    monkeypatch.setattr(probar_asistente, "RAIZ", tmp_path)
    monkeypatch.setattr(probar_asistente, "ESPERA_SIN_CUOTA_S", 0)
    monkeypatch.setattr(probar_asistente.sys, "argv", ["probar_asistente.py", "--pausa", "0"])
    with pytest.raises(SystemExit) as fin:
        probar_asistente.main()
    assert "cuota" in str(fin.value)
    assert salida.read_text(encoding="utf-8") == "resultado anterior"
    # tres preguntas, cada una con sus dos reintentos, y ni una más
    assert len(llamadas) == 3 * (1 + probar_asistente.MAX_REINTENTOS)

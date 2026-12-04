"""Pruebas de app/vision.py y app/gemini.py sin llamar a Gemini: la respuesta se simula.

Para probar con Gemini de verdad y fotos reales: uv run python scripts/probar_vision.py <fotos>
"""
import io
import json
from types import SimpleNamespace

import httpx2
import pytest
from google.genai import errors
from PIL import Image

from app import gemini, vision


def foto(ancho=3000, alto=2000, formato="JPEG", **extra):
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), (120, 90, 60)).save(salida, formato, **extra)
    return salida.getvalue()


def responde(monkeypatch, **campos):
    """Hace que Gemini 'responda' con estos campos."""
    base = {"tipo": "huaico", "gravedad": "media", "confianza": 0.8, "parece_captura": False, "descripcion": "Lodo."}
    texto = json.dumps({**base, **campos})
    monkeypatch.setattr(vision, "generar", lambda contents, config: (SimpleNamespace(text=texto), "modelo-de-prueba"))


# ------------------------------ preparar la imagen ------------------------------

def test_la_foto_se_reduce_y_pierde_los_metadatos():
    exif = Image.Exif()
    exif[0x010F] = "Marca del celular"   # fabricante
    preparada = Image.open(io.BytesIO(vision.preparar_imagen(foto(exif=exif))))
    assert preparada.format == "JPEG" and max(preparada.size) == vision.LADO_MAXIMO_PX
    assert len(preparada.getexif()) == 0


def test_un_archivo_que_no_es_imagen_no_llega_a_gemini(monkeypatch):
    monkeypatch.setattr(vision, "generar", lambda *a: pytest.fail("no debió llamar a Gemini"))
    r = vision.clasificar_foto(b"esto no es una foto")
    assert r["ok"] is False and "no es una imagen" in r["error"]


# ------------------------------ clasificar ------------------------------

def test_respuesta_valida(monkeypatch):
    responde(monkeypatch)
    r = vision.clasificar_foto(foto(800, 600))
    assert r["ok"] and (r["tipo"], r["gravedad"], r["confianza"]) == ("huaico", "media", 0.8)
    assert "No está verificada" in r["nota"] and r["modelo"] == "modelo-de-prueba"


def test_si_no_se_ve_nada_no_hay_gravedad(monkeypatch):
    responde(monkeypatch, tipo="nada", gravedad="alta")   # respuesta incoherente del modelo
    assert vision.clasificar_foto(foto(800, 600))["gravedad"] == "ninguna"


@pytest.mark.parametrize("campos", [{"tipo": "terremoto"}, {"gravedad": "enorme"}, {"confianza": 7}, {"confianza": "mucha"}])
def test_una_respuesta_fuera_de_lo_esperado_no_se_acepta(monkeypatch, campos):
    responde(monkeypatch, **campos)
    assert vision.clasificar_foto(foto(800, 600))["ok"] is False


def test_respuesta_vacia_o_que_no_es_json(monkeypatch):
    for texto in (None, "", "Lo siento, no puedo ayudar con eso."):
        monkeypatch.setattr(vision, "generar", lambda c, cfg, t=texto: (SimpleNamespace(text=t), "m"))
        assert vision.clasificar_foto(foto(800, 600))["ok"] is False


def test_si_gemini_no_responde_no_se_lanza_un_error(monkeypatch):
    def falla(contents, config):
        raise gemini.GeminiNoDisponible("Gemini no respondió (m: 503)")
    monkeypatch.setattr(vision, "generar", falla)
    r = vision.clasificar_foto(foto(800, 600))
    assert r["ok"] is False and "no respondió" in r["error"]


# ------------------------------ reintentos y modelos de respaldo ------------------------------

def error(codigo):
    return errors.APIError(codigo, {"error": {"message": "x", "status": "X"}})


@pytest.fixture
def falso_gemini(monkeypatch):
    """Cliente simulado: 'guion' dice qué hace cada modelo en cada llamada (un error o "ok")."""
    guion, llamadas = {}, []

    def generate_content(model, contents, config):
        llamadas.append(model)
        paso = guion[model].pop(0) if guion.get(model) else "ok"
        if paso == "ok":
            return SimpleNamespace(text="hola")
        raise paso

    monkeypatch.setattr(gemini, "cliente", lambda: SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    monkeypatch.setattr(gemini, "modelos", lambda: ["principal", "respaldo"])
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    monkeypatch.setattr(gemini, "_en_pausa", {})
    return guion, llamadas


def test_responde_el_modelo_principal(falso_gemini):
    _, llamadas = falso_gemini
    assert gemini.generar("hola")[1] == "principal" and llamadas == ["principal"]


def test_saturado_se_reintenta_y_luego_pasa_al_de_respaldo(falso_gemini):
    guion, llamadas = falso_gemini
    guion["principal"] = [error(503), error(504)]
    assert gemini.generar("hola")[1] == "respaldo" and llamadas == ["principal", "principal", "respaldo"]
    # El siguiente pedido ya no espera al modelo saturado: va directo al que respondió
    llamadas.clear()
    assert gemini.generar("hola")[1] == "respaldo" and llamadas == ["respaldo"]


def test_modelo_que_no_existe_no_se_reintenta(falso_gemini):
    guion, llamadas = falso_gemini
    guion["principal"] = [error(404)]
    assert gemini.generar("hola")[1] == "respaldo" and llamadas == ["principal", "respaldo"]


def test_un_corte_de_red_se_trata_como_saturacion(falso_gemini):
    guion, llamadas = falso_gemini
    guion["principal"] = [httpx2.ConnectTimeout("sin respuesta"), httpx2.ConnectError("sin internet")]
    assert gemini.generar("hola")[1] == "respaldo"


def test_clave_rechazada_no_prueba_mas_modelos(falso_gemini):
    guion, llamadas = falso_gemini
    guion["principal"] = [error(403)]
    with pytest.raises(gemini.GeminiNoDisponible):
        gemini.generar("hola")
    assert llamadas == ["principal"]


def test_si_ningun_modelo_responde_se_avisa_con_un_solo_error(falso_gemini):
    guion, _ = falso_gemini
    guion["principal"], guion["respaldo"] = [error(503), error(503)], [error(429), error(500)]
    with pytest.raises(gemini.GeminiNoDisponible, match="no respondió"):
        gemini.generar("hola")

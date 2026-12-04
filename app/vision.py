"""Clasifica la foto de un reporte ciudadano con Gemini: ¿se ve un huaico, una inundación o nada?

    from app.vision import clasificar_foto
    r = clasificar_foto(bytes_de_la_foto)
    # {"ok": True, "tipo": "huaico", "gravedad": "media", "confianza": 0.8, "descripcion": "...",
    #  "parece_captura": False, "modelo": "...", ...}

Reglas:
  - A Gemini va solo la imagen: sin nombre, teléfono ni ubicación de quien la mandó. Antes de enviarla
    se reduce y se vuelve a guardar como JPG, con lo que se pierden sus metadatos (GPS, modelo del celular).
  - La respuesta es una clasificación automática de UNA foto, no una verificación: el reporte queda
    siempre como "no verificado".
  - Si Gemini no responde o responde algo que no se entiende, devuelve "ok": False. Quien llama NO debe
    avisar a nadie en ese caso.

Probar: uv run python scripts/probar_vision.py foto1.jpg foto2.jpg
"""
import io
import json

from google.genai import types
from PIL import Image, UnidentifiedImageError

from app.gemini import GeminiNoDisponible, generar

LADO_MAXIMO_PX = 1280   # las fotos se reducen a esto antes de enviarlas (igual que las de Telegram)
CALIDAD_JPG = 85
TIPOS = ["huaico", "inundación", "nada"]
GRAVEDADES = ["ninguna", "baja", "media", "alta"]

# Las definiciones de gravedad son nuestras (del equipo), no de una norma oficial: describen lo que
# se ve en la foto, no lo que podría pasar después.
INSTRUCCIONES = """Eres un clasificador de fotos para VIGÍA, un sistema de reportes vecinales de huaicos e inundaciones en Lurigancho-Chosica (Lima, Perú). Recibes UNA foto que envió un vecino. Describe solo lo que se ve en la foto; no supongas lo que pasó antes ni lo que pasará después.

"tipo":
- "huaico": se ve un flujo de lodo, piedras o escombros bajando por una quebrada, un cauce o una calle, o el depósito reciente y todavía húmedo que dejó (lodo y piedras cubriendo calles o casas).
- "inundación": se ve agua cubriendo calles, casas o campos, o un río desbordado o a punto de salirse de su cauce.
- "nada": no se ve ninguna de las dos cosas. Por ejemplo: una calle seca, una calle solo mojada por la lluvia, charcos, un cauce seco, un río con su caudal normal, o una foto de otra cosa (una persona, un documento, un meme, un dibujo).

"gravedad" (según lo que se ve):
- "ninguna": siempre que el tipo sea "nada".
- "baja": poca agua o lodo, que no cubre toda la vía ni entra a las casas.
- "media": el agua o el lodo cubre la calle o llena el cauce y podría arrastrar objetos; todavía no se ve dentro de las casas.
- "alta": el flujo arrastra piedras grandes, vehículos o escombros, entra a las casas o ha dañado construcciones, o hay personas en peligro.

"confianza": número entre 0 y 1. Qué tan seguro estás del tipo. Baja la confianza si la foto está oscura, borrosa, muy lejos o muestra muy poco.

"parece_captura": true si la imagen no parece una foto tomada directamente por quien la envía: una captura de pantalla, una foto de una pantalla, una imagen con logotipo de un noticiero, con marca de agua, con titulares o textos sobreimpresos, o un montaje. Si no, false.

"descripcion": una o dos frases en español sobre lo que se ve, sin nombres de personas ni datos que las identifiquen.

Si dudas entre "nada" y otra opción, elige "nada" con confianza baja: es preferible no alertar que dar una falsa alarma."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "tipo": {"type": "string", "enum": TIPOS},
        "gravedad": {"type": "string", "enum": GRAVEDADES},
        "confianza": {"type": "number"},
        "parece_captura": {"type": "boolean"},
        "descripcion": {"type": "string"},
    },
    "required": ["tipo", "gravedad", "confianza", "parece_captura", "descripcion"],
}

NOTA = "Clasificación automática de una sola foto hecha con IA (Gemini). No está verificada por ninguna persona."


def preparar_imagen(datos: bytes) -> bytes:
    """Reduce la foto y la vuelve a guardar como JPG (sin metadatos). Lanza ValueError si no es una imagen."""
    try:
        img = Image.open(io.BytesIO(datos))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError("El archivo no es una imagen que se pueda leer.") from e
    img = img.convert("RGB")
    img.thumbnail((LADO_MAXIMO_PX, LADO_MAXIMO_PX))
    salida = io.BytesIO()
    img.save(salida, "JPEG", quality=CALIDAD_JPG)  # al guardar de nuevo no se copian los metadatos originales
    return salida.getvalue()


def clasificar_foto(datos: bytes) -> dict:
    """Clasifica una foto. Nunca lanza errores de red: si algo falla devuelve {"ok": False, "error": ...}."""
    try:
        imagen = preparar_imagen(datos)
    except ValueError as e:
        return {"ok": False, "error": str(e), "nota": NOTA}
    config = types.GenerateContentConfig(system_instruction=INSTRUCCIONES, temperature=0,
                                         response_mime_type="application/json", response_json_schema=ESQUEMA)
    try:
        respuesta, modelo = generar([types.Part.from_bytes(data=imagen, mime_type="image/jpeg"),
                                     "Clasifica esta foto."], config)
    except GeminiNoDisponible as e:
        return {"ok": False, "error": str(e), "nota": NOTA}
    try:
        r = json.loads(respuesta.text or "")
        tipo, gravedad, confianza = r["tipo"], r["gravedad"], float(r["confianza"])
        if tipo not in TIPOS or gravedad not in GRAVEDADES or not 0 <= confianza <= 1:
            raise ValueError("valores fuera de lo esperado")
    except (ValueError, KeyError, TypeError) as e:
        # Respuesta vacía (por ejemplo, bloqueada por los filtros de Gemini) o con otro formato
        return {"ok": False, "error": f"No se entendió la respuesta de Gemini ({type(e).__name__}).",
                "modelo": modelo, "nota": NOTA}
    if tipo == "nada":
        gravedad = "ninguna"  # por coherencia: sin huaico ni inundación no hay gravedad
    return {"ok": True, "tipo": tipo, "gravedad": gravedad, "confianza": round(confianza, 2),
            "parece_captura": bool(r.get("parece_captura")), "descripcion": str(r.get("descripcion", "")).strip(),
            "modelo": modelo, "fuente": f"Gemini ({modelo}), a partir de la foto", "nota": NOTA}

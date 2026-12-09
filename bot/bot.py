"""Bot de Telegram de VIGÍA (modo polling: no necesita URL pública).

Correr desde la raíz del repo:
    uv run python bot/bot.py

Qué hace:
  - Responde preguntas con el mismo asistente de la web (app/asistente.py), con sus fuentes.
  - /suscribir, /riesgo, /baja: avisos por zona.
  - Foto + ubicación = reporte de un vecino. app/vision.py clasifica la foto y app/avisos.py decide si
    se avisa a los suscriptores aguas abajo ("la quebrada avisa"). Las fotos reenviadas se rechazan.
  - /repeticion: modo Repetición de marzo de 2023 para ese chat (todo sale marcado como SIMULACIÓN).
  - Cada 30 minutos actualiza el aviso del SENAMHI y la lluvia si están viejos, y avisa a los
    suscriptores de los sectores cuyo nivel de alerta subió.

Privacidad: de cada persona solo se guarda el número de su chat (para poder escribirle). No se guardan
ni se mandan a Gemini nombres ni teléfonos, y las fotos no se guardan. La conversación con el asistente
vive en la memoria del bot y se pierde al apagarlo.
"""
import asyncio
import html
import logging
import os
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from telegram import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (ApplicationBuilder, CommandHandler, ContextTypes,
                          MessageHandler, filters)

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))   # para poder importar app/ al correr "python bot/bot.py"

from app import actualizar, asistente, avisos, db  # noqa: E402
from app import herramientas as h  # noqa: E402
from app.vision import clasificar_foto  # noqa: E402

load_dotenv(RAIZ / ".env")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # no imprimir URLs con el token
registro = logging.getLogger("vigia.bot")

LARGO_MAXIMO = 3800              # Telegram acepta hasta 4096 caracteres por mensaje
MINUTOS_FOTO_PENDIENTE = 10      # tiempo para mandar la ubicación después de la foto
MINUTOS_ENTRE_REVISIONES = 30    # cada cuánto se actualizan los datos y se revisa si subió algún nivel
MENSAJES_DE_CONVERSACION = 12

BIENVENIDA = (
    "Hola, soy VIGÍA 👋\n"
    "Te digo si tu zona de Lurigancho-Chosica está en riesgo de huaico o inundación y qué hacer, "
    "con datos del SENAMHI, la NOAA y nuestro modelo de riesgo.\n\n"
    "• Pregúntame, por ejemplo: Vivo en Pedregal, ¿qué hago esta noche?\n"
    "• /suscribir Pedregal: recibe avisos de tu zona\n"
    "• /riesgo: el nivel de alerta de tu zona ahora\n"
    "• 📷 Para reportar un huaico o una inundación, envíame una foto tomada por ti y después tu ubicación. "
    "Si se ve algo grave, aviso a los vecinos suscritos aguas abajo.\n"
    "• /baja: dejar de recibir avisos\n"
    "• /repeticion: simulación de marzo de 2023\n\n"
    "No escribas tu nombre, teléfono ni dirección exacta.\n\n" + h.AVISO_LEGAL
)
PEDIR_UBICACION = ReplyKeyboardMarkup([[KeyboardButton("📍 Enviar mi ubicación", request_location=True)]],
                                      resize_keyboard=True, one_time_keyboard=True)
SIN_TECLADO = ReplyKeyboardRemove()


# ------------------------------ textos ------------------------------

def a_html(texto: str) -> str:
    """Pasa la respuesta del asistente (**negrita**, listas con "- ", [enlace](url)) al HTML de Telegram."""
    t = html.escape(texto, quote=False)
    t = re.sub(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?![\s*])([^*\n]+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    return re.sub(r"(?m)^\s*[-*] ", "• ", t)


def partir(texto: str, limite: int = LARGO_MAXIMO) -> list:
    """Parte un texto largo en mensajes de hasta 'limite' caracteres, cortando solo entre líneas."""
    lineas = []
    for linea in texto.split("\n"):
        while len(linea) > limite:            # una sola línea enorme: se corta en un espacio
            corte = linea.rfind(" ", 0, limite)
            corte = corte if corte > 0 else limite
            lineas.append(linea[:corte])
            linea = linea[corte:].lstrip()
        lineas.append(linea)
    partes, actual = [], ""
    for linea in lineas:
        if actual and len(actual) + len(linea) + 1 > limite:
            partes.append(actual)
            actual = linea
        else:
            actual = f"{actual}\n{linea}" if actual else linea
    return [p for p in partes + [actual] if p.strip()]


def pie_del_asistente(r: dict) -> str:
    """Fuentes con la hora de cada dato, aviso de números dudosos y aviso legal (HTML), para poner bajo la respuesta."""
    lineas = []
    if r.get("numeros_por_revisar"):
        lineas.append("⚠ Revisa este número en las fuentes: " + html.escape(", ".join(r["numeros_por_revisar"]))
                      + ". No lo encontramos en los datos consultados.")
    if r.get("fuentes"):
        lineas.append("<b>Fuentes y hora de los datos</b>")
        for f in r["fuentes"]:
            nombre = html.escape(str(f["fuente"]))
            if str(f.get("url") or "").startswith("http"):
                nombre = f'<a href="{html.escape(f["url"])}">{nombre}</a>'
            lineas.append(f"• {nombre}" + (f" · dato: {html.escape(str(f['hora_dato']))}" if f.get("hora_dato") else ""))
    lineas.append(f"<i>{html.escape(r.get('aviso_legal') or h.AVISO_LEGAL)}</i>")
    return "\n".join(lineas)


def resumen_alerta(ubicacion: str, fecha: str = "") -> str:
    """El nivel de alerta de un sector, con sus fuentes, sin pasar por Gemini (texto plano)."""
    a = h.alerta(ubicacion, fecha)
    if not a.get("encontrado") or "nivel_alerta" not in a:
        sugerencias = a.get("sugerencias") or []
        return (a.get("mensaje") or "No encontré ese lugar.") + (f" ¿Quizá: {', '.join(sugerencias)}?" if sugerencias else "")
    riesgo, aviso, lluvia = a["riesgo"], a["aviso"], a["lluvia"]
    lineas = [f"📍 {a['sector']}",
              f"Nivel de alerta de VIGÍA: {a['nivel_alerta'].upper()}",
              f"Riesgo del terreno: {riesgo['nivel']} (índice {riesgo['indice']} de 100: es un índice relativo, no una "
              f"probabilidad). Peligro principal: {riesgo.get('peligro_principal') or 'huaico'}."]
    if aviso.get("hay_dato"):
        if aviso.get("desactualizado"):
            estado = "el aviso guardado está desactualizado: no se sabe si hoy hay aviso"
        elif aviso.get("vigente_en_lurigancho"):
            estado = f"vigente para el distrito ({aviso.get('nivel')})"
            if aviso.get("sube_la_alerta") is False:
                estado += f"; no sube el nivel de alerta de VIGÍA, que cuenta el aviso desde el Nivel {h.AVISO_NIVEL_MINIMO}"
        else:
            estado = "sin aviso vigente para el distrito"
        lineas.append(f"Aviso del SENAMHI: {estado}. Dato: {asistente.hora_legible(aviso.get('hora_dato'))}.")
    if lluvia.get("hay_dato"):
        vencido = " (pronóstico desactualizado)" if lluvia.get("desactualizado") else ""
        lineas.append(f"Lluvia en 48 horas (GFS de la NOAA): hasta {str(lluvia['mm_distrito_maximo']).replace('.', ',')} mm "
                      f"en el distrito; el umbral de VIGÍA es {lluvia['umbral_mm']} mm{vencido}. "
                      f"Dato: {asistente.hora_legible(lluvia.get('hora_dato'))}.")
    if a.get("datos_que_faltan"):
        lineas.append(f"Faltan datos ({', '.join(a['datos_que_faltan'])}): el nivel puede no estar completo.")
    if a["nivel_alerta"] == "normal":
        lineas.append("\"Normal\" no significa sin riesgo: es el riesgo del terreno sin lluvia ni aviso que lo active.")
    lineas.append("Para saber qué hacer, pregúntame: ¿qué hago?")
    cabecera = f"SIMULACIÓN · {avisos.fecha_corta(fecha)} (no es la situación actual)\n\n" if fecha else ""
    return cabecera + "\n".join(lineas) + "\n\n" + h.AVISO_LEGAL


# ------------------------------ envío ------------------------------

async def responder(update: Update, texto: str, html_: bool = False, teclado=None):
    """Contesta en el chat, partiendo el texto si es largo."""
    partes = partir(texto)
    for i, parte in enumerate(partes):
        ultimo = teclado if i == len(partes) - 1 else None
        try:
            await update.effective_message.reply_text(parte, parse_mode=ParseMode.HTML if html_ else None,
                                                      disable_web_page_preview=True, reply_markup=ultimo)
        except BadRequest:
            if not html_:
                raise
            # Telegram no entendió el formato: se manda el mismo texto sin negritas ni enlaces
            await update.effective_message.reply_text(html.unescape(re.sub(r"<[^>]+>", "", parte)),
                                                      disable_web_page_preview=True, reply_markup=ultimo)


async def enviar_avisos(bot, mensajes: list) -> dict:
    """Manda cada aviso a su chat. Devuelve {alerta_id: cuántos llegaron}; si un chat falla, sigue con los demás."""
    llegaron = {}
    for m in mensajes:
        llegaron.setdefault(m.get("alerta_id"), 0)
        try:
            for parte in partir(m["texto"]):
                await bot.send_message(m["chat_id"], parte, disable_web_page_preview=True)
            llegaron[m.get("alerta_id")] += 1
        except TelegramError as e:   # bloqueó el bot, borró el chat...
            registro.warning("No se pudo entregar un aviso: %s", type(e).__name__)
    return llegaron


# ------------------------------ comandos ------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Bienvenida. Si llega desde el enlace o el QR de un sector de la web (t.me/<bot>?start=s_S012), además
    suscribe a ese sector: la persona ya lo eligió en la web y solo tocó "Iniciar"."""
    pedido = context.args[0] if context.args else ""
    sector = h.buscar_sector(pedido[2:]) if pedido.startswith("s_") else {}
    await responder(update, BIENVENIDA, teclado=SIN_TECLADO)
    if sector.get("como") == "id del sector":          # solo un id exacto: aquí no se adivina por nombre
        await suscribir_a(update, context, sector["sector"]["id"])


async def suscribir_a(update: Update, context: ContextTypes.DEFAULT_TYPE, ubicacion: str):
    """Suscribe el chat al sector de 'ubicacion' (nombre de barrio o "lat, lon") y le muestra cómo está hoy."""
    chat, lugar = update.effective_chat.id, h.ubicar(ubicacion)
    context.chat_data.pop("espera", None)
    if not lugar["encontrado"]:
        sugerencias = lugar.get("sugerencias") or []
        await responder(update, lugar["mensaje"] + (f" ¿Quizá: {', '.join(sugerencias)}?" if sugerencias else "")
                        + "\nPrueba otra vez con el nombre de tu barrio, por ejemplo: /suscribir Pedregal",
                        teclado=SIN_TECLADO)
        return
    nueva = db.suscribir(chat, lugar["id"], lugar["sector"])
    todas = ", ".join(s["sector"] for s in db.suscripciones(chat))
    inicio = (f"Listo ✅ Te avisaré si sube el nivel de alerta de {lugar['sector']} o si un vecino reporta un huaico "
              f"aguas arriba." if nueva else f"Ya estabas suscrito a {lugar['sector']}.")
    await responder(update, f"{inicio}\nTus zonas: {todas}. Para dejar de recibir avisos: /baja\n\n"
                    + resumen_alerta(lugar["id"], db.fecha_simulada(chat)), teclado=SIN_TECLADO)


async def suscribir(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.args:
        await suscribir_a(update, context, " ".join(context.args))
        return
    context.chat_data["espera"] = "suscribir"
    await responder(update, "¿De qué zona quieres recibir avisos? Escribe el nombre de tu barrio o sector "
                    "(por ejemplo: Pedregal, Quirio, Carapongo) o comparte tu ubicación.", teclado=PEDIR_UBICACION)


async def baja(update: Update, context: ContextTypes.DEFAULT_TYPE):
    n = db.dar_de_baja(update.effective_chat.id)
    context.chat_data.clear()
    await responder(update, ("Listo. Ya no recibirás avisos y borré tus suscripciones." if n else
                             "No tenías ninguna suscripción.") + " Puedes seguir preguntándome cuando quieras.",
                    teclado=SIN_TECLADO)


async def riesgo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat.id
    fecha = db.fecha_simulada(chat)
    zonas = [" ".join(context.args)] if context.args else [s["sector_id"] for s in db.suscripciones(chat)]
    if not zonas:
        await responder(update, "Dime la zona, por ejemplo: /riesgo Pedregal. O suscríbete con /suscribir.")
        return
    for zona in zonas:
        await responder(update, resumen_alerta(zona, fecha))


async def repeticion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/repeticion muestra los días; /repeticion 13 (o 2023-03-13) pone ese día para este chat."""
    chat, datos = update.effective_chat.id, h.repeticion()
    if not datos.get("hay_dato"):
        await responder(update, datos.get("mensaje") or "No hay datos para la repetición.")
        return
    dias = {d["fecha"]: d for d in datos["dias"]}
    if not context.args:
        lista = "\n".join(f"• {avisos.fecha_corta(f)}: aviso {d['aviso_senamhi']}, hasta "
                          f"{str(d['mm_distrito_maximo']).replace('.', ',')} mm"
                          + (" · hubo huaicos" if d["hubo_huaicos"] else "") for f, d in dias.items())
        await responder(update, "Modo Repetición: marzo de 2023 (ciclón Yaku). Elige un día, por ejemplo: "
                        f"/repeticion 13\n\n{lista}\n\nPara volver a hoy: /hoy")
        return
    pedido = context.args[0]
    fecha = pedido if pedido in dias else f"2023-03-{int(pedido):02d}" if pedido.isdigit() else ""
    if fecha not in dias:
        await responder(update, f"No tengo ese día. La repetición va del {avisos.fecha_corta(min(dias))} al "
                        f"{avisos.fecha_corta(max(dias))}. Ejemplo: /repeticion 13")
        return
    db.poner_fecha_simulada(chat, fecha)
    context.chat_data.pop("conversacion", None)
    zonas = [s["sector_id"] for s in db.suscripciones(chat)]
    await responder(update, f"SIMULACIÓN activada: {avisos.fecha_corta(fecha)}. Desde ahora te respondo con el aviso "
                    "del SENAMHI y el pronóstico de ese día, y tus reportes y avisos son un ejercicio: solo le "
                    "llegan a quien esté en esta misma simulación. Para volver a hoy: /hoy"
                    + ("" if zonas else "\n\nSuscríbete a una zona con /suscribir para ver su nivel de ese día."))
    for zona in zonas:
        await responder(update, resumen_alerta(zona, fecha))


async def hoy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.poner_fecha_simulada(update.effective_chat.id, "")
    context.chat_data.pop("conversacion", None)
    await responder(update, "Listo: volvimos a hoy. Ya no estás en la simulación.")


# ------------------------------ reporte con foto ------------------------------

async def foto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat = update.effective_message, update.effective_chat.id
    if getattr(msg, "forward_origin", None):
        await responder(update, "No uso fotos reenviadas: no sé dónde ni cuándo se tomaron. Para reportar, toma tú "
                        "la foto y envíamela. " + avisos.EMERGENCIAS)
        return
    limite = await asyncio.to_thread(avisos.puede_reportar, chat)
    if not limite["puede"]:
        await responder(update, limite["mensaje"])
        return
    context.chat_data["foto"] = {"archivo": msg.photo[-1].file_id, "hora": time.time()}
    await responder(update, "Recibí la foto. Ahora comparte la ubicación de donde la tomaste (botón de abajo, o "
                    "clip → Ubicación). Sin ubicación no puedo saber a qué quebrada corresponde ni avisar a nadie.",
                    teclado=PEDIR_UBICACION)


async def ubicacion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat = update.effective_message, update.effective_chat.id
    if msg is None or msg.location is None:
        return
    punto = f"{msg.location.latitude}, {msg.location.longitude}"
    pendiente = context.chat_data.get("foto")
    if pendiente and time.time() - pendiente["hora"] > MINUTOS_FOTO_PENDIENTE * 60:
        context.chat_data.pop("foto")      # la foto es de hace rato: ya no se toma como reporte
        pendiente = None
    if not pendiente:
        if context.chat_data.get("espera") == "suscribir":
            await suscribir_a(update, context, punto)
        else:   # una ubicación suelta: se muestra cómo está esa zona
            await responder(update, resumen_alerta(punto, db.fecha_simulada(chat))
                            + "\n\nPara recibir avisos de esta zona: /suscribir y comparte tu ubicación.", teclado=SIN_TECLADO)
        return
    if getattr(msg, "forward_origin", None):
        await responder(update, "No uso ubicaciones reenviadas. Comparte tu ubicación desde tu propio celular.")
        return
    context.chat_data.pop("foto", None)
    await context.bot.send_chat_action(chat, ChatAction.TYPING)
    await responder(update, "Revisando la foto…", teclado=SIN_TECLADO)
    try:
        archivo = await context.bot.get_file(pendiente["archivo"])
        datos = bytes(await archivo.download_as_bytearray())
    except TelegramError:
        await responder(update, "No pude descargar la foto. Envíala otra vez, por favor. " + avisos.SI_ESTAS_CERCA)
        return
    clasificacion = await asyncio.to_thread(clasificar_foto, datos)     # solo va la imagen, sin datos de la persona
    r = await asyncio.to_thread(avisos.procesar_reporte, chat, msg.location.latitude, msg.location.longitude,
                                clasificacion, db.fecha_simulada(chat))
    await responder(update, r["respuesta"])
    if r["avisos"]:
        llegaron = await enviar_avisos(context.bot, [{**a, "alerta_id": r["alerta_id"]} for a in r["avisos"]])
        await asyncio.to_thread(db.anotar_enviados, r["alerta_id"], llegaron.get(r["alerta_id"], 0))
    registro.info("Reporte %s: %s, %s", r["reporte_id"], r["estado"], r["nivel"])


# ------------------------------ preguntas al asistente ------------------------------

async def texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat = update.effective_message, update.effective_chat.id
    pregunta = (msg.text or "").strip()
    if not pregunta:
        return
    if context.chat_data.get("espera") == "suscribir":
        await suscribir_a(update, context, pregunta)
        return
    conversacion = context.chat_data.setdefault("conversacion", [])
    conversacion.append({"rol": "usuario", "texto": pregunta})
    del conversacion[:-MENSAJES_DE_CONVERSACION]
    await context.bot.send_chat_action(chat, ChatAction.TYPING)
    r = await asyncio.to_thread(asistente.responder, list(conversacion), db.fecha_simulada(chat))
    if not r["ok"]:
        conversacion.pop()   # la pregunta no se respondió: no se guarda en la conversación
        await responder(update, r["texto"])
        return
    conversacion.append({"rol": "asistente", "texto": r["texto"]})
    await responder(update, a_html(r["texto"]) + "\n\n" + pie_del_asistente(r), html_=True)


async def otro_archivo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await responder(update, "Para reportar, envíame la imagen como foto (no como archivo ni video) y después tu ubicación.")


# ------------------------------ tareas automáticas ------------------------------

async def revision_periodica(context: ContextTypes.DEFAULT_TYPE):
    """Actualiza el aviso y la lluvia si están viejos y avisa a los sectores cuyo nivel de alerta subió."""
    estado = await asyncio.to_thread(actualizar.actualizar)
    registro.info("Datos: %s", estado)
    mensajes = await asyncio.to_thread(avisos.revisar_niveles)
    for alerta_id, n in (await enviar_avisos(context.bot, mensajes)).items():
        await asyncio.to_thread(db.anotar_enviados, alerta_id, n)
    if mensajes:
        registro.info("Avisos por subida de nivel: %d", len(mensajes))


async def error(update: object, context: ContextTypes.DEFAULT_TYPE):
    registro.error("Error atendiendo un mensaje: %s", type(context.error).__name__, exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text("Tuve un problema al atender tu mensaje. Inténtalo otra vez. "
                                                      + avisos.EMERGENCIAS)
        except TelegramError:
            pass


def crear_aplicacion(token: str):
    app = ApplicationBuilder().token(token).build()
    # El bot atiende chats personales (no grupos) y mensajes nuevos (no los que alguien edita después)
    privado = filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE
    for nombre, funcion in (("start", start), ("ayuda", start), ("help", start), ("suscribir", suscribir),
                            ("baja", baja), ("riesgo", riesgo), ("repeticion", repeticion), ("hoy", hoy)):
        app.add_handler(CommandHandler(nombre, funcion, filters=privado))
    app.add_handler(MessageHandler(privado & filters.PHOTO, foto))
    app.add_handler(MessageHandler(privado & filters.LOCATION, ubicacion))
    app.add_handler(MessageHandler(privado & (filters.Document.ALL | filters.VIDEO | filters.ANIMATION), otro_archivo))
    app.add_handler(MessageHandler(privado & filters.TEXT & ~filters.COMMAND, texto))
    app.add_error_handler(error)
    app.job_queue.run_repeating(revision_periodica, interval=MINUTOS_ENTRE_REVISIONES * 60, first=5)
    return app


def main():
    if not TOKEN or TOKEN.startswith("pega_"):
        raise SystemExit("Falta TELEGRAM_BOT_TOKEN en .env")
    print("Bot corriendo. Ctrl+C para detener.")
    # Los mensajes que llegaron con el bot apagado se descartan: un reporte viejo no debe avisar a nadie ahora
    crear_aplicacion(TOKEN).run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()

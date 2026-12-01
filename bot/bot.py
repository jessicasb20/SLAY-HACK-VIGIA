"""Bot de Telegram de VIGÍA (modo polling: no necesita URL pública).

Correr desde la raíz del repo:
    uv run python bot/bot.py
Luego, en Telegram, abre tu bot y escribe /start o "hola".
"""
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (ApplicationBuilder, CommandHandler, ContextTypes,
                          MessageHandler, filters)

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # no imprimir URLs con el token

BIENVENIDA = (
    "Hola, soy VIGÍA 👋\n"
    "Te ayudo a saber si tu zona de Lurigancho-Chosica está en riesgo de huaico "
    "o inundación y qué hacer.\n\n"
    "Por ahora estoy en construcción. Pronto podrás preguntarme por tu sector, "
    "suscribirte a avisos y enviarme fotos.\n\n"
    "VIGÍA no reemplaza las alertas oficiales. En una emergencia llama al 105 (PNP) o al 116 (Bomberos)."
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(BIENVENIDA)


async def texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = (update.message.text or "").strip().lower()
    if "hola" in msg:
        await update.message.reply_text("¡Hola! VIGÍA está en línea ✅")
    else:
        await update.message.reply_text("Recibido. Muy pronto podré responder preguntas sobre tu zona.")


def main():
    if not TOKEN or TOKEN.startswith("pega_"):
        raise SystemExit("Falta TELEGRAM_BOT_TOKEN en .env")
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, texto))
    print("Bot corriendo. Ctrl+C para detener.")
    app.run_polling()


if __name__ == "__main__":
    main()

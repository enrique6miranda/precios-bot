import json
import logging
import os
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from barcode_reader import read_barcode_from_bytes
from vtex_client import VtexClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

with open("stores_cache.json", "r", encoding="utf-8") as f:
    STORES: dict[str, dict] = json.load(f)

vtex = VtexClient()


def get_store(context: ContextTypes.DEFAULT_TYPE) -> dict:
    store_key = context.user_data.get("store_key")
    if not store_key or store_key not in STORES:
        first_key = next(iter(STORES))
        context.user_data["store_key"] = first_key
        return STORES[first_key]
    return STORES[store_key]


async def safe_reply(update: Update, text: str, markdown: bool = True) -> None:
    if len(text) > 4000:
        text = text[:3990] + "\n…(recortado)"
    try:
        if markdown:
            await update.message.reply_text(text, parse_mode="Markdown")
        else:
            await update.message.reply_text(text)
    except Exception as exc:
        logger.warning("Fallo al enviar con Markdown (%s); reintentando en texto plano.", exc)
        await update.message.reply_text(text)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.info("Comando /start recibido de user_id=%s", update.effective_user.id)
    store = get_store(context)
    await safe_reply(
        update,
        f"Sucursal activa: *{store['name']}*\n\n"
        "• Envía una *foto del código de barras*\n"
        "• O *escribe* el código o nombre del producto\n"
        "• Usa `/tienda` para cambiar de sucursal",
    )


async def choose_store(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.info("Comando /tienda recibido de user_id=%s", update.effective_user.id)
    buttons = [
        [InlineKeyboardButton(info["name"], callback_data=f"store:{key}")]
        for key, info in STORES.items()
    ]
    await update.message.reply_text(
        "Elige la tienda/sucursal donde estás:",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def on_store_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    _, key = query.data.split(":", 1)
    if key in STORES:
        context.user_data["store_key"] = key
        logger.info("Sucursal cambiada a '%s' para user_id=%s", key, update.effective_user.id)
        try:
            await query.edit_message_text(
                f"Sucursal seleccionada: *{STORES[key]['name']}*",
                parse_mode="Markdown",
            )
        except Exception:
            await query.edit_message_text(f"Sucursal seleccionada: {STORES[key]['name']}")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store = get_store(context)
    text = update.message.text.strip()
    logger.info("Consulta de texto='%s' en tienda='%s'", text, store["name"])
    try:
        results = vtex.check_query(store, text)
    except Exception as exc:
        logger.exception("Error consultando VTEX para '%s'", text)
        await safe_reply(update, f"Error consultando precios: {exc}", markdown=False)
        return

    if not results:
        await safe_reply(
            update,
            f"No encontré resultados para *{text}* en {store['name']}.",
        )
        return

    header = f"📍 *{store['name']}*\n\n"
    await safe_reply(update, header + "\n\n".join(results))


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store = get_store(context)
    logger.info("Foto recibida de user_id=%s en tienda='%s'", update.effective_user.id, store["name"])
    try:
        photo = update.message.photo[-1]
        tg_file = await photo.get_file()
        img_bytes = bytes(await tg_file.download_as_bytearray())
        code = read_barcode_from_bytes(img_bytes)
    except Exception as exc:
        logger.exception("Error descargando o leyendo código de barras")
        await safe_reply(update, f"Error procesando la imagen: {exc}", markdown=False)
        return

    if not code:
        await safe_reply(
            update,
            "No pude leer el código de barras en la foto. Acércate un poco más evitando reflejos, o escribe el código/nombre.",
            markdown=False,
        )
        return

    logger.info("Código de barras detectado: %s", code)
    try:
        results = vtex.check_query(store, code)
    except Exception as exc:
        logger.exception("Error consultando VTEX para código '%s'", code)
        await safe_reply(update, f"Leí el código {code}, pero hubo un error consultando precios: {exc}", markdown=False)
        return

    if not results:
        await safe_reply(
            update,
            f"Leí el código `{code}`, pero no apareció en *{store['name']}*.",
        )
        return

    header = f"📍 *{store['name']}* · Código: `{code}`\n\n"
    await safe_reply(update, header + "\n\n".join(results))


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Excepción no controlada en el bot", exc_info=context.error)


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Define la variable de entorno TELEGRAM_BOT_TOKEN antes de ejecutar.")

    logger.info("Iniciando bot con %d tiendas cargadas...", len(STORES))
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("tienda", choose_store))
    app.add_handler(CallbackQueryHandler(on_store_selected, pattern=r"^store:"))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_error_handler(on_error)

    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()

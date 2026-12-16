import json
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


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store = get_store(context)
    await update.message.reply_text(
        f"Sucursal activa: *{store['name']}*\n\n"
        "• Envía una *foto del código de barras*\n"
        "• O *escribe* el código o nombre del producto\n"
        "• Usa `/tienda` para cambiar de sucursal",
        parse_mode="Markdown",
    )


async def choose_store(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
        await query.edit_message_text(f"Sucursal seleccionada: *{STORES[key]['name']}*", parse_mode="Markdown")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store = get_store(context)
    text = update.message.text.strip()
    results = vtex.check_query(store, text)
    if not results:
        await update.message.reply_text(f"No encontré resultados para *{text}* en {store['name']}.", parse_mode="Markdown")
        return
    header = f"📍 *{store['name']}*\n\n"
    await update.message.reply_text(header + "\n\n".join(results), parse_mode="Markdown")


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store = get_store(context)
    photo = update.message.photo[-1]
    tg_file = await photo.get_file()
    img_bytes = bytes(await tg_file.download_as_bytearray())

    code = read_barcode_from_bytes(img_bytes)
    if not code:
        await update.message.reply_text(
            "No pude leer el código de barras en la foto. Acércate un poco más evitando reflejos, o escribe el código/nombre."
        )
        return

    results = vtex.check_query(store, code)
    if not results:
        await update.message.reply_text(
            f"Leí el código `{code}`, pero no apareció en *{store['name']}*.",
            parse_mode="Markdown",
        )
        return

    header = f"📍 *{store['name']}* · Código: `{code}`\n\n"
    await update.message.reply_text(header + "\n\n".join(results), parse_mode="Markdown")


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Define la variable de entorno TELEGRAM_BOT_TOKEN antes de ejecutar.")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("tienda", choose_store))
    app.add_handler(CallbackQueryHandler(on_store_selected, pattern=r"^store:"))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    app.run_polling()


if __name__ == "__main__":
    main()

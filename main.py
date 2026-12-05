import asyncio
import os
import re
import threading
import logging

from flask import Flask
from pyrogram import Client, filters
from pyrogram.errors import (
    ChannelPrivate,
    FloodWait,
    MsgIdInvalid,
    PeerIdInvalid
)
from pyrogram.types import Message


# ==============================
# SOZLAMALAR
# ==============================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ["SESSION_STRING"]


# ==============================
# TELEGRAM CLIENTLAR
# ==============================

user_client = Client(
    "user_session",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
    in_memory=True
)

bot_client = Client(
    "bot_session",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True
)


# ==============================
# LINKNI TEKSHIRISH
# ==============================

PRIVATE_LINK_PATTERN = re.compile(
    r"https?://t\.me/c/(\d+)/(\d+)"
)


def parse_private_link(text):
    match = PRIVATE_LINK_PATTERN.search(text.strip())

    if not match:
        return None

    channel_id = int("-100" + match.group(1))
    message_id = int(match.group(2))

    return channel_id, message_id


# ==============================
# START BUYRUG'I
# ==============================

@bot_client.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message):

    await message.reply_text(
        "👋 Assalomu alaykum!\n\n"
        "Yopiq kanaldagi rasm yoki video postining "
        "silkasini yuboring.\n\n"
        "📌 Misol:\n"
        "`https://t.me/c/1234567890/45`\n\n"
        "⚠️ Faqat kirish huquqingiz bor "
        "va ulashishga ruxsat berilgan postlar uchun."
    )


# ==============================
# LINKNI QABUL QILISH
# ==============================

@bot_client.on_message(filters.private & filters.text)
async def handle_link(client: Client, message: Message):

    parsed = parse_private_link(message.text)

    if not parsed:
        await message.reply_text(
            "⚠️ Noto'g'ri link!\n\n"
            "Yopiq kanal postining to'g'ri "
            "silkasini yuboring."
        )
        return

    chat_id, message_id = parsed

    status = await message.reply_text(
        "⏳ Post tekshirilmoqda..."
    )

    file_path = None

    try:
        # Postni olish
        msg = await user_client.get_messages(
            chat_id,
            message_id
        )

        if not msg or not getattr(msg, "id", None):
            await status.edit_text(
                "❌ Post topilmadi yoki unga kirish huquqi yo'q."
            )
            return

        # Media tekshirish
        if not (msg.photo or msg.video):
            await status.edit_text(
                "⚠️ Bu postda rasm yoki video yo'q."
            )
            return

        # Yuklab olish
        await status.edit_text(
            "⬇️ Media yuklab olinmoqda..."
        )

        file_path = await msg.download()

        if not file_path or not os.path.exists(file_path):
            await status.edit_text(
                "❌ Yuklab olish amalga oshmadi."
            )
            return

        # Caption
        caption = msg.caption or ""

        # Bot orqali yuborish
        await status.edit_text(
            "⬆️ Media yuborilmoqda..."
        )

        if msg.photo:
            await bot_client.send_photo(
                chat_id=message.chat.id,
                photo=file_path,
                caption=caption
            )

        elif msg.video:
            await bot_client.send_video(
                chat_id=message.chat.id,
                video=file_path,
                caption=caption,
                supports_streaming=True
            )

        await status.delete()

    except ChannelPrivate:
        await status.edit_text(
            "❌ Ulangan akkaunt bu kanalga a'zo emas "
            "yoki kirish huquqiga ega emas."
        )

    except (PeerIdInvalid, MsgIdInvalid):
        await status.edit_text(
            "❌ Kanal yoki post ID noto'g'ri."
        )

    except FloodWait as e:
        await status.edit_text(
            f"⏳ Telegram cheklovi. "
            f"{e.value} soniyadan keyin urinib ko'ring."
        )

    except Exception as e:
        logging.exception("Media bilan ishlashda xatolik")

        await status.edit_text(
            f"❌ Xatolik yuz berdi: {str(e)[:800]}"
        )

    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                logging.warning("Vaqtinchalik fayl o'chirilmadi")


# ==============================
# FLASK WEB SERVER
# ==============================

app = Flask(__name__)


@app.route("/")
def home():
    return "Telegram Bot is Running! ✅"


@app.route("/health")
def health():
    return "OK", 200


def run_flask():
    port = int(os.environ.get("PORT", 10000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False,
        use_reloader=False
    )


# ==============================
# ASOSIY ISHGA TUSHIRISH
# ==============================

async def main():

    threading.Thread(
        target=run_flask,
        daemon=True
    ).start()

    try:
        logging.info("User akkaunt ulanmoqda...")

        await user_client.start()

        logging.info("Bot ulanmoqda...")

        await bot_client.start()

        logging.info("✅ BOT MUVAFFAQIYATLI ISHGA TUSHDI!")

        await asyncio.Event().wait()

    finally:
        if bot_client.is_connected:
            await bot_client.stop()

        if user_client.is_connected:
            await user_client.stop()


if __name__ == "__main__":
    asyncio.run(main())

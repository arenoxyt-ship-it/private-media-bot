
import os
import re
import asyncio
import shutil
import tempfile
import threading
import logging

from urllib.parse import urlparse
from flask import Flask
from pyrogram import Client, filters
from pyrogram.types import InputMediaPhoto, InputMediaVideo

# =========================
# LOGGING
# =========================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)

# =========================
# FLASK SERVER
# =========================

web_app = Flask(__name__)


@web_app.route("/")
def home():
    return "BOT IS ALIVE"


def run_web():
    port = int(os.environ.get("PORT", 10000))

    web_app.run(
        host="0.0.0.0",
        port=port,
        use_reloader=False
    )


# =========================
# ENVIRONMENT
# =========================

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ["SESSION_STRING"]


# =========================
# TELEGRAM CLIENTS
# =========================

user = Client(
    "user_worker",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
    in_memory=True
)

bot = Client(
    "bot_worker",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True
)

# =========================
# LINK PARSER
# =========================

def parse_link(text):

    if not text:
        return None, None

    pattern = (
        r'(?:(?:https?://)?(?:www\.)?'
        r'(?:t\.me|telegram\.me)/[^\s<>]+)'
    )

    match = re.search(pattern, text)

    if not match:
        return None, None

    link = match.group(0).rstrip(
        ".,!?;:)]}"
    )

    if not link.startswith("http"):
        link = "https://" + link

    try:
        parsed = urlparse(link)

        if parsed.hostname not in (
            "t.me",
            "www.t.me",
            "telegram.me",
            "www.telegram.me"
        ):
            return None, None

        parts = [
            part for part in parsed.path.split("/")
            if part
        ]

        # Private channel:
        # t.me/c/123456789/100

        if len(parts) >= 3 and parts[0] == "c":

            channel = parts[1]
            message_id = parts[2]

            if channel.isdigit() and message_id.isdigit():
                return int("-100" + channel), int(message_id)

        # Public channel:
        # t.me/channel/100
        # t.me/s/channel/100

        if len(parts) >= 3 and parts[0] == "s":

            channel = parts[1]
            message_id = parts[2]

            if message_id.isdigit():
                return channel, int(message_id)

        if len(parts) >= 2:

            channel = parts[0]
            message_id = parts[1]

            if (
                channel not in ("c", "s")
                and message_id.isdigit()
            ):
                return channel, int(message_id)

    except Exception:
        logger.exception("Link parsing failed")

    return None, None


# =========================
# MEDIA SENDER
# =========================

async def send_item(
    client,
    chat_id,
    msg,
    temp_dir,
    index,
    caption=""
):

    try:

        if msg.photo:
            extension = ".jpg"

        elif msg.video:
            extension = ".mp4"

        elif msg.document:
            original = (
                getattr(msg.document, "file_name", None)
                or f"document_{index}.bin"
            )

            extension = os.path.splitext(original)[1] or ".bin"

        elif msg.audio:
            extension = ".mp3"

        elif msg.animation:
            extension = ".mp4"

        else:
            if msg.text:
                await client.send_message(
                    chat_id,
                    msg.text
                )
                return True

            return False

        filename = os.path.join(
            temp_dir,
            f"media_{index}{extension}"
        )

        path = await user.download_media(
            msg,
            file_name=filename
        )

        if not path or not os.path.isfile(path):
            return False

        if msg.photo:

            await client.send_photo(
                chat_id,
                path,
                caption=caption
            )

        elif msg.video:

            await client.send_video(
                chat_id,
                path,
                caption=caption
            )

        elif msg.document:

            await client.send_document(
                chat_id,
                path,
                caption=caption
            )

        elif msg.audio:

            await client.send_audio(
                chat_id,
                path,
                caption=caption
            )

        elif msg.animation:

            await client.send_animation(
                chat_id,
                path,
                caption=caption
            )

        return True

    except Exception:
        logger.exception("Media sending failed")
        raise


# =========================
# START COMMAND
# =========================

@bot.on_message(
    filters.private
    & filters.command("start")
    & filters.incoming
)
async def start_command(client, message):

    await message.reply_text(
        "Assalomu alaykum! 👋\n\n"
        "Telegram post havolasini yuboring.\n\n"
        "Masalan:\n"
        "https://t.me/channel/123"
    )


# =========================
# POST HANDLER
# =========================

@bot.on_message(
    filters.private
    & filters.text
    & filters.incoming
    & ~filters.command("start")
)
async def handle_post(client, message):

    # Bot yuborgan xabarlarni o'tkazib yuborish
    if not message.from_user:
        return

    if message.from_user.is_bot:
        return

    # Faqat havolani tekshirish
    chat_id, msg_id = parse_link(message.text)

    # Havola bo'lmasa, qayta-qayta javob bermaslik
    if chat_id is None or msg_id is None:

        if re.search(
            r'(?:t\.me|telegram\.me)/',
            message.text
        ):
            await message.reply_text(
                "❌ Havola noto'g'ri.\n"
                "Telegram post havolasini tekshiring."
            )

        return

    wait = await message.reply_text(
        "⏳ Post yuklanmoqda..."
    )

    temp_dir = tempfile.mkdtemp(
        prefix="telegram_post_"
    )

    try:

        # Postni olish
        msg = await user.get_messages(
            chat_id,
            msg_id
        )

        if not msg or msg.empty:

            await wait.edit_text(
                "❌ Post topilmadi.\n\n"
                "Kanalga kirish huquqini tekshiring."
            )
            return

        # =====================
        # ALBUM
        # =====================

        if msg.media_group_id:

            group = await user.get_media_group(
                chat_id,
                msg_id
            )

            if not group:

                await wait.edit_text(
                    "❌ Albom topilmadi."
                )
                return

            caption = next(
                (
                    item.caption
                    for item in group
                    if item.caption
                ),
                ""
            )

            sent = False

            for index, item in enumerate(group):

                result = await send_item(
                    client,
                    message.chat.id,
                    item,
                    temp_dir,
                    index,
                    caption if index == 0 else ""
                )

                if result:
                    sent = True

            if not sent:

                await wait.edit_text(
                    "❌ Albomni yuborib bo'lmadi."
                )
                return

            await wait.delete()
            return

        # =====================
        # SINGLE POST
        # =====================

        result = await send_item(
            client,
            message.chat.id,
            msg,
            temp_dir,
            0,
            msg.caption or ""
        )

        if not result:

            await wait.edit_text(
                "❌ Bu post turi qo'llab-quvvatlanmaydi."
            )
            return

        await wait.delete()

    except Exception as error:

        logger.exception("Post error")

        try:

            await wait.edit_text(
                "❌ Xatolik yuz berdi:\n\n"
                + str(error)[:700]
            )

        except Exception:
            pass

    finally:

        shutil.rmtree(
            temp_dir,
            ignore_errors=True
        )


# =========================
# MAIN
# =========================

async def main():

    threading.Thread(
        target=run_web,
        daemon=True
    ).start()

    await user.start()
    await bot.start()

    print("USER CLIENT STARTED")
    print("BOT STARTED SUCCESSFULLY")

    await asyncio.Event().wait()


if __name__ == "__main__":

    asyncio.run(main())

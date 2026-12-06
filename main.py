
import asyncio
import os
import re
import shutil
import tempfile
import threading
import logging

from urllib.parse import urlparse
from flask import Flask
from pyrogram import Client, filters

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

web_app = Flask(__name__)


@web_app.route("/")
def home():
    return "OK"


def run_web():
    port = int(os.environ.get("PORT", 10000))
    web_app.run(host="0.0.0.0", port=port)


# API ma'lumotlari
API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ["SESSION_STRING"]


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


# Telegram post havolasini aniqlash
def parse_link(text: str):
    if not text:
        return None, None

    pattern = r'(?:(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/[^\s<>]+)'

    links = re.findall(pattern, text)

    if not links:
        return None, None

    for link in links:
        link = link.rstrip(".,!?;:)]]}")

        if not link.startswith("http"):
            link = "https://" + link

        try:
            parsed = urlparse(link)
            parts = [
                p for p in parsed.path.split("/")
                if p
            ]

            # t.me/c/CHANNEL_ID/MESSAGE_ID
            if len(parts) >= 3 and parts[0] == "c":
                channel_id = parts[1]
                message_id = parts[2]

                if channel_id.isdigit() and message_id.isdigit():
                    return int("-100" + channel_id), int(message_id)

            # t.me/s/USERNAME/MESSAGE_ID
            if len(parts) >= 3 and parts[0] == "s":
                username = parts[1]
                message_id = parts[2]

                if message_id.isdigit():
                    return username, int(message_id)

            # t.me/USERNAME/MESSAGE_ID
            if len(parts) >= 2:
                username = parts[0]
                message_id = parts[1]

                if (
                    username.lower() not in ("c", "s")
                    and message_id.isdigit()
                ):
                    return username, int(message_id)

        except Exception as e:
            logger.error("Link parsing error: %s", e)

    return None, None


# Media yuborish
async def send_item(client, chat_id, msg, temp_dir, idx, caption=""):

    try:
        if msg.photo:
            filename = os.path.join(
                temp_dir, f"photo_{idx}.jpg"
            )

        elif msg.video:
            filename = os.path.join(
                temp_dir, f"video_{idx}.mp4"
            )

        elif msg.document:
            original = getattr(
                msg.document, "file_name", None
            ) or f"file_{idx}.bin"

            filename = os.path.join(
                temp_dir,
                f"{idx}_{os.path.basename(original)}"
            )

        else:
            if msg.text:
                await client.send_message(
                    chat_id,
                    msg.text
                )
                return True

            return False

        path = await user.download_media(
            msg,
            file_name=filename
        )

        if not path or not os.path.exists(path):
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

        return True

    except Exception as e:
        logger.error("Media sending error: %s", e)
        raise


# START
@bot.on_message(
    filters.command("start") & filters.private
)
async def start_cmd(client, message):

    await message.reply_text(
        "Assalomu alaykum! 👋\n\n"
        "Telegram post havolasini yuboring.\n\n"
        "Masalan:\n"
        "https://t.me/channel/123"
    )


# POST QABUL QILISH
@bot.on_message(
    filters.text & filters.private & ~filters.command("start")
)
async def handle_post(client, message):

    chat_id, msg_id = parse_link(
        message.text.strip()
    )

    if chat_id is None or msg_id is None:
        await message.reply_text(
            "❌ Havola aniqlanmadi.\n\n"
            "Telegram post havolasini yuboring."
        )
        return

    wait = await message.reply_text(
        "⏳ Post yuklanmoqda..."
    )

    temp_dir = tempfile.mkdtemp(
        prefix="tg_post_"
    )

    try:
        # Postni olish
        msg = await user.get_messages(
            chat_id,
            msg_id
        )

        if not msg or msg.empty:
            await wait.edit_text(
                "❌ Post topilmadi.\n"
                "Kanalga kirish huquqingizni tekshiring."
            )
            return

        # Albom bo'lsa
        if msg.media_group_id:

            group_msgs = await user.get_media_group(
                chat_id,
                msg_id
            )

            album_caption = next(
                (
                    m.caption
                    for m in group_msgs
                    if m.caption
                ),
                ""
            )

            sent_any = False

            for idx, item in enumerate(group_msgs):

                caption = (
                    album_caption
                    if idx == 0
                    else ""
                )

                result = await send_item(
                    client,
                    message.chat.id,
                    item,
                    temp_dir,
                    idx,
                    caption
                )

                if result:
                    sent_any = True

            if not sent_any:
                await wait.edit_text(
                    "❌ Albomni yuborib bo'lmadi."
                )
                return

            await wait.delete()
            return

        # Oddiy post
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
                "❌ Bu post turini yuborib bo'lmadi."
            )
            return

        await wait.delete()

    except Exception as e:

        logger.exception("Post processing error")

        error_text = str(e)[:700]

        try:
            await wait.edit_text(
                "❌ Xatolik yuz berdi:\n\n"
                + error_text
            )
        except Exception:
            pass

    finally:
        shutil.rmtree(
            temp_dir,
            ignore_errors=True
        )


# ISHGA TUSHIRISH
async def main():

    threading.Thread(
        target=run_web,
        daemon=True
    ).start()

    await user.start()
    await bot.start()

    print("BOT IS RUNNING!")

    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())

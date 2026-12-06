import os
import re
import asyncio
import logging
import tempfile
import shutil
import threading

from urllib.parse import urlparse
from flask import Flask
from pyrogram import Client, filters
from pyrogram.types import InputMediaPhoto, InputMediaVideo
from pyrogram.errors import FloodWait


# =====================================
# 1. TELEGRAM MA'LUMOTLARI
# =====================================

API_ID = 37830325
API_HASH = "04f56bf0d6d3f852d2486538ffb71d0f"
BOT_TOKEN = "9269836046:AAG9FnVGEiLKqr0pK_AarUIVaJQ9FOHlPnc"
SESSION_STRING = "AQJBPrUAukBJrQW_boY0F-nNIJjt4MLHzUaHeHvhnJGjLOkj55McPUAaAeSvDxbhP7Tkpv7MFOrBOVCcPeoy6Iawi-gvvx0FLgpAZk2BvMIFua6XgnuUsjIBalYd_r6maZFZQ8hzZ7jPV0_h_Ow_yheUM4QItvPRtC_tFUATOf7RfPCU3ylgPR9G1krol52I-rBFaHMsiDneFTDUlVemYzYz3wamjYBsuqQCuSspTHUrMFmmihbdVRy-2D29e1Q8TFvWtSTUf5IFDGp6D3OGLOeX-VzFIdhefVnGYt3lmYBtjXwqUeXD_S3mkUMucWMZq7o9hiNbv9K5EGuEslySOp3cn9MRiQAAAAIdOAM0AA"
# =====================================
# 2. LOGGING
# =====================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


# =====================================
# 3. FLASK SERVER
# =====================================

app = Flask(__name__)


@app.route("/")
def home():
    return "BOT IS RUNNING!"


def run_web():
    port = int(os.environ.get("PORT", 10000))

    app.run(
        host="0.0.0.0",
        port=port,
        use_reloader=False
    )


# =====================================
# 4. TELEGRAM CLIENTS
# =====================================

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


# =====================================
# 5. LINK PARSER
# =====================================

def parse_link(text):

    if not text:
        return None, None

    pattern = (
        r'https?://(?:www\.)?'
        r'(?:t\.me|telegram\.me)/[^\s<>]+'
    )

    match = re.search(pattern, text)

    if not match:
        return None, None

    link = match.group(0).rstrip(
        ".,!?;:)]}"
    )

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
            x for x in parsed.path.split("/")
            if x
        ]

        # PRIVATE CHANNEL
        # t.me/c/123456789/100

        if len(parts) >= 3 and parts[0] == "c":

            channel = parts[1]
            post_id = parts[2]

            if channel.isdigit() and post_id.isdigit():

                return (
                    int("-100" + channel),
                    int(post_id)
                )

        # PUBLIC CHANNEL
        # t.me/channel/100

        if len(parts) >= 3 and parts[0] == "s":

            if parts[2].isdigit():
                return parts[1], int(parts[2])

        if len(parts) >= 2:

            if parts[0] in ("c", "s", "joinchat"):
                return None, None

            if parts[1].isdigit():
                return parts[0], int(parts[1])

    except Exception:
        logger.exception("LINK ERROR")

    return None, None


# =====================================
# 6. DOWNLOAD MEDIA
# =====================================

async def download_item(msg, temp_dir, index):

    if msg.photo:
        kind = "photo"
        extension = ".jpg"

    elif msg.video:
        kind = "video"
        extension = ".mp4"

    elif msg.document:
        kind = "document"
        name = getattr(
            msg.document,
            "file_name",
            None
        ) or f"document_{index}.bin"

        extension = os.path.splitext(name)[1] or ".bin"

    elif msg.audio:
        kind = "audio"
        extension = ".mp3"

    elif msg.animation:
        kind = "animation"
        extension = ".mp4"

    else:
        return None

    filename = os.path.join(
        temp_dir,
        f"file_{index}{extension}"
    )

    path = await user.download_media(
        msg,
        file_name=filename
    )

    if not path or not os.path.isfile(path):
        raise RuntimeError("Media yuklab olinmadi")

    return {
        "kind": kind,
        "path": path,
        "caption": msg.caption or ""
    }


# =====================================
# 7. SEND SINGLE POST
# =====================================

async def send_single(client, chat_id, msg, temp_dir):

    media = await download_item(
        msg,
        temp_dir,
        0
    )

    if media is None:

        if msg.text:
            await client.send_message(
                chat_id,
                msg.text
            )
            return True

        return False

    kind = media["kind"]
    path = media["path"]
    caption = media["caption"]

    if kind == "photo":

        await client.send_photo(
            chat_id,
            path,
            caption=caption
        )

    elif kind == "video":

        await client.send_video(
            chat_id,
            path,
            caption=caption
        )

    elif kind == "document":

        await client.send_document(
            chat_id,
            path,
            caption=caption
        )

    elif kind == "audio":

        await client.send_audio(
            chat_id,
            path,
            caption=caption
        )

    elif kind == "animation":

        await client.send_animation(
            chat_id,
            path,
            caption=caption
        )

    return True


# =====================================
# 8. SEND ALBUM
# =====================================

async def send_album(client, chat_id, messages, temp_dir):

    media_list = []
    separate_items = []

    caption = next(
        (
            item.caption
            for item in messages
            if item.caption
        ),
        ""
    )

    for index, msg in enumerate(messages):

        media = await download_item(
            msg,
            temp_dir,
            index
        )

        if media is None:
            continue

        kind = media["kind"]
        path = media["path"]

        if kind == "photo":

            item = InputMediaPhoto(
                path,
                caption=caption if not media_list else ""
            )

            media_list.append(item)

        elif kind == "video":

            item = InputMediaVideo(
                path,
                caption=caption if not media_list else ""
            )

            media_list.append(item)

        else:
            separate_items.append((msg, index))

    # Telegram albomi kamida 2 ta media talab qiladi
    if len(media_list) >= 2:

        await client.send_media_group(
            chat_id,
            media_list
        )

    elif len(media_list) == 1:

        item = media_list[0]

        if isinstance(item, InputMediaPhoto):

            await client.send_photo(
                chat_id,
                item.media,
                caption=item.caption or ""
            )

        else:

            await client.send_video(
                chat_id,
                item.media,
                caption=item.caption or ""
            )

    for msg, index in separate_items:

        await send_single(
            client,
            chat_id,
            msg,
            temp_dir
        )

    return bool(media_list or separate_items)


# =====================================
# 9. START COMMAND
# =====================================

@bot.on_message(
    filters.private
    & filters.incoming
    & filters.command("start")
)
async def start_handler(client, message):

    if not message.from_user:
        return

    if message.from_user.is_bot:
        return

    await message.reply_text(
        "Assalomu alaykum! 👋\n\n"
        "Telegram post havolasini yuboring.\n\n"
        "Namuna:\n"
        "https://t.me/channel/123"
    )


# =====================================
# 10. POST HANDLER
# =====================================

@bot.on_message(
    filters.private
    & filters.incoming
    & filters.text
    & ~filters.command("start")
)
async def post_handler(client, message):

    if not message.from_user:
        return

    if message.from_user.is_bot:
        return

    chat_id, msg_id = parse_link(
        message.text
    )

    if chat_id is None or msg_id is None:

        if "t.me/" in message.text:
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

        # GET POST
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

        # ALBUM
        if msg.media_group_id:

            messages = await user.get_media_group(
                chat_id,
                msg_id
            )

            if not messages:

                await wait.edit_text(
                    "❌ Albom topilmadi."
                )

                return

            result = await send_album(
                client,
                message.chat.id,
                messages,
                temp_dir
            )

        # SINGLE POST
        else:

            result = await send_single(
                client,
                message.chat.id,
                msg,
                temp_dir
            )

        if not result:

            await wait.edit_text(
                "❌ Bu post turi qo'llab-quvvatlanmaydi."
            )

            return

        await wait.delete()

    except FloodWait as e:

        await wait.edit_text(
            f"⏳ Telegram kutishni talab qildi: {e.value} soniya."
        )

    except Exception as e:

        logger.exception("POST ERROR")

        try:

            await wait.edit_text(
                "❌ Xatolik yuz berdi:\n\n"
                + str(e)[:800]
            )

        except Exception:
            pass

    finally:

        shutil.rmtree(
            temp_dir,
            ignore_errors=True
        )


# =====================================
# 11. MAIN
# =====================================

async def main():

    threading.Thread(
        target=run_web,
        daemon=True
    ).start()

    try:

        logger.info("Starting USER client...")

        await user.start()

        logger.info("USER CLIENT STARTED")

        logger.info("Starting BOT client...")

        await bot.start()

        me = await bot.get_me()

        logger.info(
            "BOT STARTED: @%s",
            me.username
        )

        await asyncio.Event().wait()

    except Exception:

        logger.exception("MAIN ERROR")

        raise

    finally:

        if bot.is_connected:
            await bot.stop()

        if user.is_connected:
            await user.stop()


if __name__ == "__main__":

    asyncio.run(main())

import asyncio
import os
import re
import threading
from flask import Flask
from pyrogram import Client, filters
from pyrogram.errors import ChannelPrivate, FloodWait, MsgIdInvalid, PeerIdInvalid
from pyrogram.types import Message

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ["SESSION_STRING"]

user_client = Client(
    "tg_user_session",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
    in_memory=True,
)

bot_client = Client(
    "tg_bot_session",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True,
)

PRIVATE_LINK_PATTERN = re.compile(r"https?://t\.me/c/(\d+)/(\d+)")


def parse_private_link(text: str):
  match = PRIVATE_LINK_PATTERN.search(text.strip())
  if not match:
    return None
  return int(f"-100{match.group(1)}"), int(match.group(2))


@bot_client.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message):
  await message.reply_text(
      "👋 Salom!\n\n"
      "Yopiq kanaldan rasm yoki video olish uchun post silkasini yuboring:\n"
      "`https://t.me/c/1234567890/45`"
  )


@bot_client.on_message(filters.private & filters.text)
async def handle_link(client: Client, message: Message):
  parsed = parse_private_link(message.text)
  if not parsed:
    await message.reply_text(
        "⚠️ Iltimos, yopiq kanal postining to'g'ri silkasini yuboring:\n"
        "`https://t.me/c/1234567890/45`"
    )
    return

  chat_id, message_id = parsed
  status = await message.reply_text("⏳ Post tekshirilmoqda...")
  file_path = None

  try:
    msg = await user_client.get_messages(chat_id, message_id)

    if not msg or msg.empty:
      await status.edit_text(
          "❌ Xabar topilmadi yoki ulangan akkaunt bu yopiq kanalga a'zo emas."
      )
      return

    if not (msg.photo or msg.video):
      await status.edit_text("⚠️ Bu postda rasm yoki video topilmadi.")
      return

    await status.edit_text("⬇️ Yuklab olinmoqda...")
    file_path = await msg.download()

    if not file_path or not os.path.exists(file_path):
      await status.edit_text("❌ Faylni yuklab olishda xatolik bo'ldi.")
      return

    await status.edit_text("⬆️ Yuborilmoqda...")
    caption = msg.caption.markdown if msg.caption else ""

    if msg.photo:
      await bot_client.send_photo(message.chat.id, file_path, caption=caption)
    elif msg.video:
      await bot_client.send_video(
          message.chat.id,
          file_path,
          caption=caption,
          supports_streaming=True,
      )

    await status.delete()

  except ChannelPrivate:
    await status.edit_text(
        "❌ Bu yopiq kanal. Ulangan akkaunt kanalga a'zo emas yoki kirish huquqi"
        " yo'q."
    )
  except (PeerIdInvalid, MsgIdInvalid):
    await status.edit_text(
        "❌ Kanal yoki xabar silkasida xatolik bor yoki post o'chirilgan."
    )
  except FloodWait as e:
    await status.edit_text(
        "⏳ Telegram vaqtinchalik cheklov qo'ydi."
        f" {e.value} soniyadan keyin qayta urinib ko'ring."
    )
  except Exception as e:
    await status.edit_text(f"❌ Xatolik: {e}")

  finally:
    if file_path and os.path.exists(file_path):
      try:
        os.remove(file_path)
      except OSError:
        pass


# --- RENDER UCHUN VEB SERVER ---
app = Flask(__name__)


@app.route("/")
def home():
  return "Bot is running!"


def run_flask():
  port = int(os.environ.get("PORT", 10000))
  app.run(host="0.0.0.0", port=port)


async def main():
  threading.Thread(target=run_flask, daemon=True).start()
  await user_client.start()
  await bot_client.start()
  print("Bot ishga tushdi...")
  await asyncio.Event().wait()


if __name__ == "__main__":
  asyncio.run(main())
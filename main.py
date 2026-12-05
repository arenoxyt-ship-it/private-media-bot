import asyncio
import os
import re
import threading
from flask import Flask
from pyrogram import Client, filters

web_app = Flask(__name__)


@web_app.route("/")
def home():
  return "OK"


def run_web():
  port = int(os.environ.get("PORT", 10000))
  web_app.run(host="0.0.0.0", port=port)


API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ["SESSION_STRING"]

user = Client(
    "user_session",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
    in_memory=True,
)

bot = Client(
    "bot_session",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True,
)


def parse_link(text: str):
  m_priv = re.search(r"https?://t\.me/c/(\d+)/(\d+)", text)
  if m_priv:
    return int("-100" + m_priv.group(1)), int(m_priv.group(2))

  m_pub = re.search(r"https?://t\.me/([A-Za-z0-9_]+)/(\d+)", text)
  if m_pub and m_pub.group(1) != "c":
    return m_pub.group(1), int(m_pub.group(2))

  return None, None


@bot.on_message(filters.command("start") & filters.private)
async def start_handler(client, message):
  await message.reply_text("Post havolasini yuboring (masalan: https://t.me/c/.../123)")


@bot.on_message(filters.text & filters.private)
async def post_handler(client, message):
  chat_id, msg_id = parse_link(message.text.strip())
  if not chat_id or not msg_id:
    await message.reply_text("Havola noto'g'ri. https://t.me/c/.../... ko'rinishida yuboring.")
    return

  wait = await message.reply_text("Yuborilmoqda...")
  file_path = None

  try:
    msg = await user.get_messages(chat_id, msg_id)
    if not msg or msg.empty:
      await wait.edit_text("Post topilmadi yoki kanalga kirish huquqi yo'q.")
      return

    caption = msg.caption or ""

    if msg.photo:
      file_path = await user.download_media(msg.photo)
      await client.send_photo(message.chat.id, file_path, caption=caption)
    elif msg.video:
      file_path = await user.download_media(msg.video)
      await client.send_video(message.chat.id, file_path, caption=caption)
    elif msg.document:
      file_path = await user.download_media(msg.document)
      await client.send_document(message.chat.id, file_path, caption=caption)
    elif msg.text:
      await client.send_message(message.chat.id, msg.text)
    else:
      await wait.edit_text("Bu post turi qo'llab-quvvatlanmaydi.")
      return

    await wait.delete()

  except Exception as e:
    await wait.edit_text(f"Xato: {e}")
  finally:
    if file_path and os.path.exists(file_path):
      try:
        os.remove(file_path)
      except OSError:
        pass


async def main():
  threading.Thread(target=run_web, daemon=True).start()
  await user.start()
  await bot.start()
  await asyncio.Event().wait()


if __name__ == "__main__":
  asyncio.run(main())
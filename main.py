import asyncio
import os
import re
import threading
from flask import Flask
from pyrogram import Client, filters

# Render uchun oddiy web server (port band bo'lmasligi uchun)
web_app = Flask(__name__)


@web_app.route("/")
def home():
  return "Bot is running!"


def run_web():
  port = int(os.environ.get("PORT", 10000))
  web_app.run(host="0.0.0.0", port=port)


API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ["SESSION_STRING"]

# Yopiq kanallardagi postlarni o'qish uchun userbot (SESSION_STRING orqali)
user_client = Client(
    "user_worker",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
    in_memory=True,
)

# Foydalanuvchi bilan gaplashadigan bot
bot_client = Client(
    "bot_worker",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True,
)


def parse_tg_link(text: str):
  # https://t.me/c/1234567890/45 -> (-1001234567890, 45)
  m_private = re.search(r"https?://t\.me/c/(\d+)/(\d+)", text)
  if m_private:
    chat_id = int("-100" + m_private.group(1))
    msg_id = int(m_private.group(2))
    return chat_id, msg_id

  # https://t.me/channel_name/45 -> ("channel_name", 45)
  m_public = re.search(r"https?://t\.me/([A-Za-z0-9_]+)/(\d+)", text)
  if m_public and m_public.group(1) != "c":
    return m_public.group(1), int(m_public.group(2))

  return None, None


@bot_client.on_message(filters.command("start") & filters.private)
async def start_cmd(client, message):
  await message.reply_text(
      "Salom! Yopiq yoki oddiy kanaldagi post havolasini yuboring "
      "(masalan: `https://t.me/c/1234567890/12`). Men rasm/videoni olib, "
      "sizga yuboraman."
  )


@bot_client.on_message(filters.text & filters.private)
async def handle_link(client, message):
  chat_id, msg_id = parse_tg_link(message.text.strip())
  if not chat_id or not msg_id:
    await message.reply_text(
        "To'g'ri Telegram post havolasini yuboring (`https://t.me/c/.../...` "
        "yoki `https://t.me/kanal/...`)."
    )
    return

  status_msg = await message.reply_text("Yuklanmoqda, biroz kuting...")
  temp_path = None

  try:
    msg = await user_client.get_messages(chat_id, msg_id)
    if not msg or msg.empty:
      await status_msg.edit_text(
          "Xabar topilmadi yoki akkaunt shu kanalga a'zo emas."
      )
      return

    caption = msg.caption or ""

    if msg.photo:
      temp_path = await user_client.download_media(msg.photo)
      await client.send_photo(message.chat.id, temp_path, caption=caption)
    elif msg.video:
      temp_path = await user_client.download_media(msg.video)
      await client.send_video(message.chat.id, temp_path, caption=caption)
    elif msg.document:
      temp_path = await user_client.download_media(msg.document)
      await client.send_document(message.chat.id, temp_path, caption=caption)
    elif msg.text:
      await client.send_message(message.chat.id, msg.text)
    else:
      await status_msg.edit_text("Bu turdagi xabar qo'llab-quvvatlanmaydi.")
      return

    await status_msg.delete()

  except Exception as e:
    await status_msg.edit_text(f"Xatolik yuz berdi: `{e}`")
  finally:
    if temp_path and os.path.exists(temp_path):
      try:
        os.remove(temp_path)
      except OSError:
        pass


async def main():
  threading.Thread(target=run_web, daemon=True).start()
  await user_client.start()
  await bot_client.start()
  print("Userbot va Bot ishga tushdi!")
  await asyncio.Event().wait()


if __name__ == "__main__":
  asyncio.run(main())
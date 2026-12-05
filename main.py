import asyncio
import os
import re
import shutil
import tempfile
import threading
from flask import Flask
from pyrogram import Client, filters
from pyrogram.types import InputMediaDocument, InputMediaPhoto, InputMediaVideo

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
    "user_worker",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
    in_memory=True,
)

bot = Client(
    "bot_worker",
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
  await message.reply_text("Assalomu alaykum! Post havolasini yuboring.")


@bot.on_message(filters.text & filters.private & ~filters.command("start"))
async def post_handler(client, message):
  chat_id, msg_id = parse_link(message.text.strip())
  if not chat_id or not msg_id:
    await message.reply_text("Havola noto'g'ri. Post havolasini yuboring.")
    return

  wait = await message.reply_text("Yuklanmoqda...")
  temp_dir = tempfile.mkdtemp(prefix="tg_media_")

  try:
    msg = await user.get_messages(chat_id, msg_id)
    if not msg or msg.empty:
      await wait.edit_text("Post topilmadi yoki kanalga a'zo emas.")
      return

    if msg.media_group_id:
      group_msgs = await user.get_media_group(chat_id, msg_id)
      media_items = []
      album_caption = ""

      for m in group_msgs:
        if m.caption and not album_caption:
          album_caption = m.caption

      for idx, m in enumerate(group_msgs):
        cap = album_caption if idx == 0 else ""
        if m.photo:
          path = await user.download_media(
              m.photo, file_name=os.path.join(temp_dir, f"img_{idx}.jpg")
          )
          if path and os.path.exists(path):
            media_items.append(InputMediaPhoto(path, caption=cap))
        elif m.video:
          path = await user.download_media(
              m.video, file_name=os.path.join(temp_dir, f"vid_{idx}.mp4")
          )
          if path and os.path.exists(path):
            media_items.append(InputMediaVideo(path, caption=cap))
        elif m.document:
          path = await user.download_media(
              m.document, file_name=os.path.join(temp_dir, f"doc_{idx}_")
          )
          if path and os.path.exists(path):
            media_items.append(InputMediaDocument(path, caption=cap))

      if media_items:
        for i in range(0, len(media_items), 10):
          chunk = media_items[i : i + 10]
          try:
            await client.send_media_group(message.chat.id, chunk)
          except Exception:
            for item in chunk:
              await client.send_document(
                  message.chat.id, item.media, caption=item.caption or ""
              )
        await wait.delete()
        return

    caption = msg.caption or ""

    if msg.photo:
      path = await user.download_media(
          msg.photo, file_name=os.path.join(temp_dir, "photo.jpg")
      )
      try:
        await client.send_photo(message.chat.id, path, caption=caption)
      except Exception:
        await client.send_document(message.chat.id, path, caption=caption)
    elif msg.video:
      path = await user.download_media(
          msg.video, file_name=os.path.join(temp_dir, "video.mp4")
      )
      try:
        await client.send_video(message.chat.id, path, caption=caption)
      except Exception:
        await client.send_document(message.chat.id, path, caption=caption)
    elif msg.document:
      path = await user.download_media(
          msg.document, file_name=os.path.join(temp_dir, "file_")
      )
      await client.send_document(message.chat.id, path, caption=caption)
    elif msg.text:
      await client.send_message(message.chat.id, msg.text)
    else:
      await wait.edit_text("Bu post turi qo'llab-quvvatlanmaydi.")
      return

    await wait.delete()

  except Exception as e:
    await wait.edit_text(f"Xato: {e}")
  finally:
    shutil.rmtree(temp_dir, ignore_errors=True)


async def main():
  threading.Thread(target=run_web, daemon=True).start()
  await user.start()
  await bot.start()
  await asyncio.Event().wait()


if __name__ == "__main__":
  asyncio.run(main())
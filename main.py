import os
import re
import shutil
import tempfile
import threading
from flask import Flask
from pyrogram import Client, filters, idle

web_app = Flask(__name__)


@web_app.route("/")
def home():
  return "Bot is alive!"


def run_web():
  port = int(os.environ.get("PORT", 10000))
  web_app.run(host="0.0.0.0", port=port, use_reloader=False)


API_ID = int(os.environ.get("API_ID", "37830325"))
API_HASH = os.environ.get("API_HASH", "04f56bf0d6d3f852d2486538ffb71d0f")
BOT_TOKEN = os.environ.get(
    "BOT_TOKEN", "9269836046:AAG9FnVGEiLKqr0pK_AarUIVaJQ9FOHlPnc"
)
SESSION_STRING = os.environ.get("SESSION_STRING", "AQJBPrUAukBJrQW_boY0F-nNIJjt4MLHzUaHeHvhnJGjLOkj55McPUAaAeSvDxbhP7Tkpv7MFOrBOVCcPeoy6Iawi-gvvx0FLgpAZk2BvMIFua6XgnuUsjIBalYd_r6maZFZQ8hzZ7jPV0_h_Ow_yheUM4QItvPRtC_tFUATOf7RfPCU3ylgPR9G1krol52I-rBFaHMsiDneFTDUlVemYzYz3wamjYBsuqQCuSspTHUrMFmmihbdVRy-2D29e1Q8TFvWtSTUf5IFDGp6D3OGLOeX-VzFIdhefVnGYt3lmYBtjXwqUeXD_S3mkUMucWMZq7o9hiNbv9K5EGuEslySOp3cn9MRiQAAAAIdOAM0AA").strip()
if not SESSION_STRING:
  raise RuntimeError(
      "SESSION_STRING topilmadi! Render Environment bo'limiga SESSION_STRING"
      " qo'shing."
  )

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


async def send_item(client, chat_id, msg, temp_dir, idx, caption=""):
  if msg.photo:
    path = await user.download_media(
        msg.photo, file_name=os.path.join(temp_dir, f"photo_{idx}.jpg")
    )
    if path and os.path.exists(path):
      try:
        await client.send_photo(chat_id, path, caption=caption)
      except Exception:
        await client.send_document(chat_id, path, caption=caption)
    return True

  if msg.video:
    path = await user.download_media(
        msg.video, file_name=os.path.join(temp_dir, f"video_{idx}.mp4")
    )
    if path and os.path.exists(path):
      try:
        await client.send_video(chat_id, path, caption=caption)
      except Exception:
        await client.send_document(chat_id, path, caption=caption)
    return True

  if msg.document:
    orig_name = getattr(msg.document, "file_name", None) or f"file_{idx}.bin"
    safe_name = os.path.basename(orig_name)
    path = await user.download_media(
        msg.document, file_name=os.path.join(temp_dir, f"{idx}_{safe_name}")
    )
    if path and os.path.exists(path):
      await client.send_document(chat_id, path, caption=caption)
    return True

  if msg.text:
    await client.send_message(chat_id, msg.text)
    return True

  return False


@bot.on_message(filters.command("start") & filters.private)
async def start_cmd(client, message):
  await message.reply_text("Assalomu alaykum! Post havolasini yuboring.")


@bot.on_message(filters.text & filters.private & ~filters.command("start"))
async def handle_post(client, message):
  chat_id, msg_id = parse_link(message.text.strip())
  if not chat_id or not msg_id:
    await message.reply_text("Havola noto'g'ri. Post havolasini yuboring.")
    return

  wait = await message.reply_text("Yuklanmoqda...")
  temp_dir = tempfile.mkdtemp(prefix="tg_post_")

  try:
    msg = await user.get_messages(chat_id, msg_id)
    if not msg or msg.empty:
      await wait.edit_text("Post topilmadi yoki akkaunt kanalga a'zo emas.")
      return

    if msg.media_group_id:
      group_msgs = await user.get_media_group(chat_id, msg_id)
      album_caption = ""
      for m in group_msgs:
        if m.caption:
          album_caption = m.caption
          break

      sent_any = False
      for idx, m in enumerate(group_msgs):
        cap = album_caption if idx == 0 else ""
        ok = await send_item(client, message.chat.id, m, temp_dir, idx, cap)
        if ok:
          sent_any = True

      if not sent_any:
        await wait.edit_text("Albom media fayllari qo'llab-quvvatlanmaydi.")
        return

      await wait.delete()
      return

    ok = await send_item(
        client, message.chat.id, msg, temp_dir, 0, msg.caption or ""
    )
    if not ok:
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
  print("BOT_STARTED_SUCCESSFULLY")
  await idle()
  await bot.stop()
  await user.stop()


if __name__ == "__main__":
  user.run(main())
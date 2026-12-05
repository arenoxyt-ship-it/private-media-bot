import asyncio
import os
import re
import threading
from flask import Flask
from pyrogram import Client, filters
from pyrogram.errors import (
    ChannelPrivate,
    FloodWait,
    MsgIdInvalid,
    PasswordHashInvalid,
    PeerIdInvalid,
    PhoneCodeExpired,
    PhoneCodeInvalid,
    PhoneNumberInvalid,
    SessionPasswordNeeded,
)
from pyrogram.types import Message

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ.get("SESSION_STRING", "").strip()

# Faqat sizning akkauntingiz login qila olishi uchun (birinchi /login bosgan odam admin bo'ladi)
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0")) or None

user_client: Client | None = None
login_states: dict[int, dict] = {}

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


async def init_user_client(session_str: str):
  global user_client
  if user_client:
    try:
      await user_client.stop()
    except Exception:
      pass
  client = Client(
      "tg_user_session",
      api_id=API_ID,
      api_hash=API_HASH,
      session_string=session_str,
      in_memory=True,
  )
  await client.start()
  user_client = client


@bot_client.on_message(filters.private & filters.command("start"))
async def start_cmd(client: Client, message: Message):
  global ADMIN_ID
  if ADMIN_ID is None:
    ADMIN_ID = message.from_user.id

  if message.from_user.id != ADMIN_ID:
    await message.reply_text("⛔ Bu bot shaxsiy foydalanish uchun.")
    return

  if user_client:
    await message.reply_text(
        "✅ **Akkaunt ulangan!**\n\n"
        "Yopiq kanal post silkasini yuboring:\n"
        "`https://t.me/c/1234567890/45`\n\n"
        "Boshqa akkaunt ulash uchun /login buyrug'ini bosing."
    )
  else:
    await message.reply_text(
        "👋 **Salom!**\n\n"
        "Yopiq kanallardan rasm/video olish uchun avval Telegram akkauntingizni ulang.\n"
        "Boshlash uchun 👉 /login buyrug'ini yuboring."
    )


@bot_client.on_message(filters.private & filters.command("login"))
async def login_cmd(client: Client, message: Message):
  global ADMIN_ID
  if ADMIN_ID is None:
    ADMIN_ID = message.from_user.id

  if message.from_user.id != ADMIN_ID:
    await message.reply_text("⛔ Sizda ruxsat yo'q.")
    return

  login_states[message.from_user.id] = {"step": "phone"}
  await message.reply_text(
      "📱 **1-qadam:** Telegram akkauntingiz telefon raqamini xalqaro formatda yuboring:\n"
      "Masalan: `+998901234567`\n\n"
      "Bekor qilish uchun /cancel yuboring."
  )


@bot_client.on_message(filters.private & filters.command("cancel"))
async def cancel_cmd(client: Client, message: Message):
  state = login_states.pop(message.from_user.id, None)
  if state and state.get("client"):
    try:
      await state["client"].disconnect()
    except Exception:
      pass
  await message.reply_text("❌ Jarayon bekor qilindi.")


@bot_client.on_message(filters.private & filters.text)
async def handle_messages(client: Client, message: Message):
  global ADMIN_ID, user_client
  user_id = message.from_user.id

  if ADMIN_ID is None:
    ADMIN_ID = user_id
  if user_id != ADMIN_ID:
    return

  text = message.text.strip()

  # --- 1. LOGIN JARAYONI ---
  if user_id in login_states:
    state = login_states[user_id]
    step = state["step"]

    if step == "phone":
      phone = text.replace(" ", "")
      status = await message.reply_text("⏳ Telegram'ga kod yuborilmoqda...")
      temp_client = Client(
          f"login_{user_id}",
          api_id=API_ID,
          api_hash=API_HASH,
          in_memory=True,
      )
      try:
        await temp_client.connect()
        sent_code = await temp_client.send_code(phone)
        state["client"] = temp_client
        state["phone"] = phone
        state["phone_code_hash"] = sent_code.phone_code_hash
        state["step"] = "code"
        await status.edit_text(
            "📩 **2-qadam:** Telegram'ga kelgan tasdiqlash kodini yuboring.\n\n"
            "⚠️ **Muhim:** Telegram kodni bloklab qo'ymasligi uchun raqamlar orasiga "
            "**probel** qo'yib yozing! Masalan: `1 2 3 4 5`"
        )
      except PhoneNumberInvalid:
        await temp_client.disconnect()
        await status.edit_text("❌ Telefon raqami noto'g'ri. Qaytadan `+998...` shaklida yuboring:")
      except Exception as e:
        await temp_client.disconnect()
        login_states.pop(user_id, None)
        await status.edit_text(f"❌ Xatolik: {e}\nQayta urinish uchun /login bosing.")
      return

    elif step == "code":
      code = re.sub(r"\D", "", text)
      if not code:
        await message.reply_text("⚠️ Kod faqat raqamlardan iborat bo'lishi kerak (masalan: `1 2 3 4 5`).")
        return

      temp_client: Client = state["client"]
      status = await message.reply_text("⏳ Kod tekshirilmoqda...")
      try:
        await temp_client.sign_in(
            phone_number=state["phone"],
            phone_code_hash=state["phone_code_hash"],
            phone_code=code,
        )
        new_session = await temp_client.export_session_string()
        await temp_client.send_message(
            "me",
            "🔐 **Yangi SESSION_STRING (Render uchun zaxira):**\n\n"
            f"`{new_session}`",
        )
        await temp_client.disconnect()
        await init_user_client(new_session)
        login_states.pop(user_id, None)
        await status.edit_text(
            "✅ **Muvaffaqiyatli ulandi!**\n\n"
            "Endi yopiq kanal post silkasini yuborishingiz mumkin.\n"
            "💡 Zaxira `SESSION_STRING` Telegram'dagi **Saved Messages** ga yuborildi."
        )
      except SessionPasswordNeeded:
        state["step"] = "password"
        await status.edit_text(
            "🔑 **3-qadam:** Akkauntingizda 2-bosqichli tekshiruv (bulutli parol) yoqilgan.\n"
            "Iltimos, parolingizni yuboring:"
        )
      except (PhoneCodeInvalid, PhoneCodeExpired):
        await status.edit_text("❌ Kod noto'g'ri yoki eskirgan. Qayta boshlash uchun /login bosing.")
        await temp_client.disconnect()
        login_states.pop(user_id, None)
      except Exception as e:
        await status.edit_text(f"❌ Xatolik: {e}")
        await temp_client.disconnect()
        login_states.pop(user_id, None)
      return

    elif step == "password":
      temp_client: Client = state["client"]
      status = await message.reply_text("⏳ Parol tekshirilmoqda...")
      try:
        await temp_client.check_password(text)
        new_session = await temp_client.export_session_string()
        await temp_client.send_message(
            "me",
            "🔐 **Yangi SESSION_STRING (Render uchun zaxira):**\n\n"
            f"`{new_session}`",
        )
        await temp_client.disconnect()
        await init_user_client(new_session)
        login_states.pop(user_id, None)
        await status.edit_text(
            "✅ **Muvaffaqiyatli ulandi!**\n\n"
            "Endi yopiq kanal post silkasini yuborishingiz mumkin.\n"
            "💡 Zaxira `SESSION_STRING` Telegram'dagi **Saved Messages** ga yuborildi."
        )
      except PasswordHashInvalid:
        await status.edit_text("❌ Parol noto'g'ri! Qaytadan yuboring:")
      except Exception as e:
        await status.edit_text(f"❌ Xatolik: {e}")
        await temp_client.disconnect()
        login_states.pop(user_id, None)
      return

  # --- 2. SILKA ORQALI MEDIA OLISH ---
  if not user_client:
    await message.reply_text(
        "⚠️ Hali Telegram akkaunt ulanmagan.\n"
        "Avval /login buyrug'i orqali akkauntingizni ulang."
    )
    return

  parsed = parse_private_link(text)
  if not parsed:
    await message.reply_text(
        "⚠️ Yopiq kanal postining to'g'ri silkasini yuboring:\n"
        "`https://t.me/c/1234567890/45`"
    )
    return

  chat_id, message_id = parsed
  status = await message.reply_text("⏳ Post tekshirilmoqda...")
  file_path = None

  try:
    msg = await user_client.get_messages(chat_id, message_id)

    if not msg or msg.empty:
      await status.edit_text("❌ Xabar topilmadi yoki ulangan akkaunt bu yopiq kanalga a'zo emas.")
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
    await status.edit_text("❌ Bu yopiq kanal. Ulangan akkaunt kanalga a'zo emas.")
  except (PeerIdInvalid, MsgIdInvalid):
    await status.edit_text("❌ Kanal yoki xabar silkasida xatolik bor yoki post o'chirilgan.")
  except FloodWait as e:
    await status.edit_text(f"⏳ Telegram vaqtinchalik cheklov qo'ydi. {e.value} soniyadan keyin urinib ko'ring.")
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
  if SESSION_STRING:
    try:
      await init_user_client(SESSION_STRING)
      print("SESSION_STRING orqali akkaunt ulandi.")
    except Exception as e:
      print(f"SESSION_STRING ulanishida xato: {e}")
  await bot_client.start()
  print("Bot ishga tushdi...")
  await asyncio.Event().wait()


if __name__ == "__main__":
  asyncio.run(main())
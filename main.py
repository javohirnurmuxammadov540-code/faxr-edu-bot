import asyncio
import sqlite3
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, StateFilter
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# ==================== SOZLAMALAR ====================
BOT_TOKEN = "9281249211:AAHUt5zNuHQ52uQjkFFycmEetL4JI6YAmbI"
ADMIN_ID = 7592795921
SITE_URL = "https://javohirnurmuxammadov540-code.github.io/faxredu/"
DB_NAME = "faxr_edu.db"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# ==================== HOLATLAR (FSM) ====================
class AdminStates(StatesGroup):
    waiting_reject_reason = State()
    waiting_broadcast_message = State()

# ==================== MA'LUMOTLAR BAZASI ====================
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            full_name TEXT,
            username TEXT,
            sub_end_date TEXT,
            is_active INTEGER DEFAULT 0,
            notified_expired INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

def upsert_user(user_id: int, full_name: str, username: str):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO users (user_id, full_name, username)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            full_name = excluded.full_name,
            username = excluded.username
    """, (user_id, full_name, username or "yo'q"))
    conn.commit()
    conn.close()

def activate_subscription(user_id: int, days: int = 30):
    end_date = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
        UPDATE users
        SET sub_end_date = ?, is_active = 1, notified_expired = 0
        WHERE user_id = ?
    """, (end_date, user_id))
    conn.commit()
    conn.close()
    return end_date

def cancel_subscription(user_id: int):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
        UPDATE users
        SET is_active = 0, sub_end_date = NULL, notified_expired = 1
        WHERE user_id = ?
    """, (user_id,))
    conn.commit()
    conn.close()

def is_sub_active(user_id: int) -> bool:
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute(
        "SELECT is_active, sub_end_date FROM users WHERE user_id = ?",
        (user_id,),
    )
    row = cur.fetchone()
    conn.close()
    if not row or not row[0] or not row[1]:
        return False
    return datetime.now() < datetime.strptime(row[1], "%Y-%m-%d %H:%M:%S")

def get_all_users():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("SELECT user_id, full_name, username, sub_end_date, is_active FROM users")
    rows = cur.fetchall()
    conn.close()
    return rows

def get_active_users():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("SELECT user_id, full_name, username, sub_end_date FROM users WHERE is_active = 1")
    rows = cur.fetchall()
    conn.close()
    return rows

# ==================== MATNLAR VA TUGMALAR ====================
WELCOME_TEXT = (
    "Assalomu alaykum! 🌟 Faxr.edu</b>ga xush kelibsiz! ✨\n\n"
    "Bizning sayt orqali ko'pchilik izlaydigan va kundalik hayotda juda kerak bo'ladigan ishlarni bitta joyda, oson va tez bajarishingiz mumkin ⚡\n\n"
    "Saytimizda sizni kutmoqda:\n\n"
    "1. 📜🏅 Sertifikat — 200 ta shablondan birini tanlab, ismingizni yozing va PDF 📑, rasm 🖼️ ko'rinishida yuklab oling yoki to'g'ridan to'g'ri printerga 🖨️ chiqaring.\n\n"
    "2. 📚🎧 Elektron kutubxona — PDF kitoblar 📖 va audiokitoblar 🔊.\n\n"
    "3. 🎯🧭 Kasb tanlash testi — bolaga qaysi kasb eng mos kelishini aniqlaydi 💡.\n\n"
    "4. 📝📄 Hujjat muharriri — Word kabi hujjat yarating ✍️ va tahrirlang.\n\n"
    "5. 🎮🧠 Bilim o'yinlari — xotira 🧩, tez hisob 🧮 va savol-javob ❓.\n\n"
    "6. 🎬📲 QR-kod va slayd-videolar — QR-kod yarating 🔳, rasmlardan MP4 video 🎞️ yasang.\n\n"
    "7. 🌐🏎️ Qo'shimcha vositalar — 3D globus 🌍, taom retseptlari 🍲, jadval muharriri 📊, mashina poygasi 🏁 va boshqalar 🎁.\n\n"
    "💳✨ Saytga kirish obunasi ATIGI 29 ming so'm</b>! 🔥 Ishoning, 1 oy uchun shunchalik kam mablag' to'laganingizdan hali faxrlanib ketasiz 😎\n\n"
    "Faxr.edu — barcha qulayliklar bir joyda! 🚀💎"
)


SECTION_MESSAGES = {
    "sertifikat": "📜 <b>Sertifikat</b> — 200 ta shablondan tanlab, PDF/rasm yoki printerga chiqaring.",
    "kutubxona": "📚 <b>Elektron kutubxona</b> — PDF kitoblar va audiokitoblar.",
    "kasb_testi": "🎯 <b>Kasb tanlash testi</b> — mos kasbni aniqlash.",
    "hujjat": "📝 <b>Hujjat muharriri</b> — Word kabi hujjat yaratish va tahrirlash.",
    "oyinlar": "🎮 <b>Bilim oʻyinlari</b> — xotira, tez hisob va savol-javob.",
    "qr_video": "🎬 <b>QR-kod va slayd-video</b> — QR-kod va rasmlardan MP4 video.",
    "vositalar": "🌐 <b>Qoʻshimcha vositalar</b> — 3D globus, retseptlar, jadval, poyga.",
}

def get_site_keyboard(url: str = SITE_URL):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Faxr.edu ga kirish", web_app=WebAppInfo(url=url))]
    ])

def get_admin_decision_kb(user_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Saytni yuborish", callback_data=f"approve_{user_id}"),
            InlineKeyboardButton(text="❌ Yuborilmasin", callback_data=f"reject_{user_id}"),
        ]
    ])

async def setup_bot_commands(bot: Bot):
    user_commands = [
        BotCommand(command="start", description="Botni ishga tushirish"),
        BotCommand(command="sertifikat", description="200 ta shablonli sertifikat"),
        BotCommand(command="kutubxona", description="PDF kitoblar va audiokitoblar"),
        BotCommand(command="kasb_testi", description="Kasb tanlash testi"),
        BotCommand(command="hujjat", description="Word kabi hujjat muharriri"),
        BotCommand(command="oyinlar", description="Xotira, tez hisob, savol-javob"),
        BotCommand(command="qr_video", description="QR-kod va MP4 slayd-video"),
        BotCommand(command="vositalar", description="3D globus, retsept, jadval, poyga"),
    ]
    await bot.set_my_commands(user_commands, scope=BotCommandScopeDefault())

    admin_commands = user_commands + [
        BotCommand(command="odamlar", description="Obunachilar va bekor qilish"),
        BotCommand(command="habarlar", description="Barchaga xabar yuborish"),
    ]
    await bot.set_my_commands(
        admin_commands, scope=BotCommandScopeChat(chat_id=ADMIN_ID)
    )

# ==================== /START VA BO'LIM BUYRUQLARI ====================
@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    upsert_user(message.from_user.id, message.from_user.full_name, message.from_user.username)
    await message.answer(WELCOME_TEXT)
    await message.answer("To'lovni amalga oshirgach, chek rasmini yoki faylini shu yerga yuboring 👇 cadr:4916 9903 7719 3518")

@dp.message(Command(*SECTION_MESSAGES.keys()))
async def handle_section_command(message: Message, state: FSMContext):
    await state.clear()
    cmd = message.text.lstrip("/").split()[0].split("@")[0]
    upsert_user(message.from_user.id, message.from_user.full_name, message.from_user.username)
    title = SECTION_MESSAGES[cmd]

    if is_sub_active(message.from_user.id):
        await message.answer(
            f"{title}\n\nDavom etish uchun tugmani bosing:",
            reply_markup=get_site_keyboard(),
            parse_mode="HTML",
        )
    else:
        await message.answer(
            f"{title}\n\n"
            "Bu boʻlimdan foydalanish uchun 1 oylik (29 ming soʻm) obuna kerak. "
            "Toʻlov cheki rasmi yoki faylini yuboring. card:4916 9903 7719 3518",
            parse_mode="HTML",
        )

# ==================== CHEK (RASM / FAYL) QABUL QILISH ====================
@dp.message(StateFilter(None), F.photo | F.document)
async def handle_receipt(message: Message):
    user = message.from_user
    upsert_user(user.id, user.full_name, user.username)

    caption = (
        f"🆕 <b>Yangi to'lov cheki!</b>\n\n"
        f"👤 Ism: {user.full_name}\n"
        f"🔗 Username: @{user.username if user.username else 'yoq'}\n"
        f"🆔 ID: <code>{user.id}</code>"
    )
    kb = get_admin_decision_kb(user.id)

    try:
        if message.photo:
            await bot.send_photo(
                chat_id=ADMIN_ID,
                photo=message.photo[-1].file_id,
                caption=caption,
                reply_markup=kb,
                parse_mode="HTML"
            )
        elif message.document:
            await bot.send_document(
                chat_id=ADMIN_ID,
                document=message.document.file_id,
                caption=caption,
                reply_markup=kb,
                parse_mode="HTML"
            )
        await message.answer("✅ Chekingiz adminga yuborildi. Tez orada tekshirib javob beramiz!")
    except Exception as e:
        await message.answer("Xatolik yuz berdi. Iltimos, birozdan so'ng qayta urinib ko'ring.")
        print(f"Chek yuborishda xato: {e}")

# ==================== ADMIN: TASDIQLASH ====================
@dp.callback_query(F.data.startswith("approve_"))
async def approve_user(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Siz admin emassiz!", show_alert=True)
        return

    user_id = int(callback.data.split("_")[1])
    end_date = activate_subscription(user_id, days=30)

    try:
        await bot.send_message(
            chat_id=user_id,
            text="sizning to'lovingiz qabul qilindi haridingiz uchun raxmat",
            reply_markup=get_site_keyboard()
        )
        await callback.message.edit_caption(
            caption=(callback.message.caption or "") + f"\n\n✅ <b>TASDIQLANDI</b> (30 kun, {end_date[:10]} gacha)",
            parse_mode="HTML"
        )
        await callback.answer("Sayt foydalanuvchiga yuborildi!")
    except Exception as e:
        await callback.answer("Xatolik: foydalanuvchi botni bloklagan bo'lishi mumkin.", show_alert=True)
        print(f"Approve error: {e}")

# ==================== ADMIN: RAD ETISH ====================
@dp.callback_query(F.data.startswith("reject_"))
async def reject_user_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Siz admin emassiz!", show_alert=True)
        return

    user_id = int(callback.data.split("_")[1])
    await state.update_data(target_user_id=user_id, admin_msg_id=callback.message.message_id)
    await state.set_state(AdminStates.waiting_reject_reason)

    await callback.message.reply(
        f"❓ <b>Nega yuborilmasin?</b>\n"
        f"Foydalanuvchiga (ID: <code>{user_id}</code>) yuboriladigan sababni yozing:",
        parse_mode="HTML"
    )
    await callback.answer()

@dp.message(AdminStates.waiting_reject_reason)
async def send_reject_reason(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return

    data = await state.get_data()
    target_user_id = data.get("target_user_id")
    reason_text = message.text or "Chek tasdiqlanmadi."

    try:
        await bot.send_message(
            chat_id=target_user_id,
            text=(
                f"❌ To'lovingiz tasdiqlanmadi.\n\n"
                f"<b>Sabab:</b> {reason_text}\n\n"
                f"Iltimos, to'g'ri chek rasmini yoki faylini qaytadan yuboring."
            ),
            parse_mode="HTML"
        )
        await message.answer(f"✅ Sabab foydalanuvchiga (<code>{target_user_id}</code>) yuborildi.", parse_mode="HTML")
    except Exception as e:
        await message.answer("Foydalanuvchiga xabar yuborib bo'lmadi.")
        print(f"Reject error: {e}")

    await state.clear()

# ==================== ADMIN: /odamlar ====================
@dp.message(Command("odamlar"))
async def cmd_odamlar(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    active_users = get_active_users()
    all_users = get_all_users()

    text = (
        f"📊 <b>Bot statistikasi:</b>\n"
        f"Jami foydalanuvchilar: <b>{len(all_users)}</b> ta\n"
        f"Faol (saytdan foydalanayotgan) obunachilar: <b>{len(active_users)}</b> ta\n\n"
    )

    if not active_users:
        text += "Hozircha faol obunachilar yo'q."
        await message.answer(text, parse_mode="HTML")
        return

    kb_buttons = []
    text += "<b>Faol foydalanuvchilar ro'yxati:</b>\n"
    for uid, fname, uname, end_date in active_users:
        date_short = end_date[:10] if end_date else "noma'lum"
        text += f"• {fname} (@{uname}) — ID: <code>{uid}</code> | Tugash: {date_short}\n"
        kb_buttons.append([
            InlineKeyboardButton(
                text=f"🚫 Bekor qilish: {fname[:18]}",
                callback_data=f"cancel_sub_{uid}"
            )
        ])

    kb = InlineKeyboardMarkup(inline_keyboard=kb_buttons)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")

@dp.callback_query(F.data.startswith("cancel_sub_"))
async def handle_cancel_sub(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Siz admin emassiz!", show_alert=True)
        return

    user_id = int(callback.data.split("_")[2])
    cancel_subscription(user_id)

    try:
        await bot.send_message(
            chat_id=user_id,
            text=(
                "Sizning Faxr.edu obunangiz admin tomonidan bekor qilindi.\n"
                "Qaytadan foydalanish uchun to'lov chekini yuboring."
            )
        )
    except Exception:
        pass

    await callback.answer(f"Foydalanuvchi ({user_id}) obunasi bekor qilindi!", show_alert=True)
    await callback.message.answer(f"🚫 ID: <code>{user_id}</code> obunasi muvaffaqiyatli bekor qilindi.", parse_mode="HTML")

# ==================== ADMIN: /habarlar (BROADCAST) ====================
@dp.message(Command("habarlar"))
async def cmd_habarlar(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return

    await state.set_state(AdminStates.waiting_broadcast_message)
    await message.answer("📢 Barcha foydalanuvchilarga yuboriladigan xabarni yozing (matn, rasm yoki video yuborishingiz mumkin):")

@dp.message(AdminStates.waiting_broadcast_message)
async def process_broadcast(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return

    users = get_all_users()
    sent, failed = 0, 0

    for uid, *_ in users:
        try:
            await message.copy_to(chat_id=uid)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)

    await state.clear()
    await message.answer(
        f"✅ Xabar yuborish yakunlandi!\n"
        f"Yetib bordi: <b>{sent}</b> ta\n"
        f"Xatolik (bloklaganlar): <b>{failed}</b> ta",
        parse_mode="HTML"
    )

# ==================== 30 KUNLIK MUDDATNI TEKSHIRUVCHI FON VAZIFA ====================
async def subscription_checker():
    while True:
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("""
            SELECT user_id, sub_end_date
            FROM users
            WHERE is_active = 1 AND notified_expired = 0 AND sub_end_date IS NOT NULL
        """)
        rows = cur.fetchall()
        now = datetime.now()

        for uid, end_str in rows:
            end_dt = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
            if now >= end_dt:
                cur.execute("""
                    UPDATE users
                    SET is_active = 0, notified_expired = 1
                    WHERE user_id = ?
                """, (uid,))
                conn.commit()
                try:
                    await bot.send_message(
                        chat_id=uid,
                        text="siz saytni ishlatish limitiga yettingiz qaytadan to'lov qilish orqali yana 1 oy saytni tekinga ishlata olasiz"
                    )
                except Exception:
                    pass
        conn.close()
        await asyncio.sleep(3600)

# ==================== ISHGA TUSHIRISH ====================
async def main():
    init_db()
    await setup_bot_commands(bot)
    asyncio.create_task(subscription_checker())
    print("Bot ishga tushdi...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

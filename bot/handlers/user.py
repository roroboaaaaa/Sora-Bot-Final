import html
from contextlib import suppress

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove,
                           User)

from bot import db
from bot.utils import ascii_digits, btn, fill, fmt_date, fmt_duration, join_kb, kb, missing_channels, send_item

router = Router()

SUPPORT_BTN = "📞 ارتباط با مدیریت"
END_BTN = "❌ پایان گفتگو"


class US(StatesGroup):
    password = State()
    support = State()


def main_kb():
    if not db.flag("support"):
        return ReplyKeyboardRemove()
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=SUPPORT_BTN)]], resize_keyboard=True)


async def send_start(bot: Bot, user: User, is_admin: bool):
    text = fill(db.get_setting("start_text"), name=html.escape(user.first_name))
    markup = kb([btn("🎛 پنل مدیریت", "a:home")]) if is_admin else main_kb()
    await bot.send_message(user.id, text, reply_markup=markup)


async def deliver(bot: Bot, chat_id: int, b):
    """Send a bundle, then schedule its deletion and the 'save it now' notice."""
    delete_after = b["delete_after"] if b["delete_after"] is not None else int(db.get_setting("delete_after"))
    protect = bool(b["protect"]) if b["protect"] is not None else db.flag("protect_content")
    sent = []
    for it in await db.get_items(b["code"]):
        try:
            sent.append((await send_item(bot, chat_id, it, protect)).message_id)
        except TelegramAPIError:
            pass  # one broken file_id shouldn't block the rest
    await db.log_download(b["code"], chat_id)
    if delete_after > 0 and sent:
        notice = await bot.send_message(
            chat_id, fill(db.get_setting("notice_text"), time=fmt_duration(delete_after)))
        at = db.now() + delete_after
        await db.schedule_deletes([(chat_id, mid, at, None) for mid in sent]
                                  + [(chat_id, notice.message_id, at, b["code"])])


def _norm(s: str) -> str:
    return ascii_digits(s.strip())


async def request_bundle(bot: Bot, user: User, code: str, is_admin: bool, state: FSMContext,
                         password_ok: bool = False):
    """Order of checks: exists/active -> capacity -> force join -> password -> deliver."""
    b = await db.get_bundle(code)
    if not b or (not b["active"] and not is_admin):
        return await bot.send_message(user.id, "❌ این لینک نامعتبر است یا غیرفعال شده.")
    if not is_admin:
        # someone who already got this link may get it again without password or using capacity
        returning = await db.has_downloaded(code, user.id)
        # shortcut: two users hitting the last slot at the same moment can both get it (cap +1)
        if b["max_downloads"] and not returning and await db.unique_downloads(code) >= b["max_downloads"]:
            return await bot.send_message(user.id, "🚫 ظرفیت دریافت این لینک تکمیل شده است.")
        if db.flag("force_join"):
            missing = await missing_channels(bot, user.id)
            if missing:
                return await bot.send_message(user.id, db.get_setting("join_text"),
                                              reply_markup=join_kb(missing, code))
        if b["password"] and not returning and not password_ok:
            await state.set_state(US.password)
            await state.update_data(code=code)
            return await bot.send_message(user.id, "🔑 این لینک رمز دارد. رمز را بفرست:",
                                          reply_markup=kb([btn("❌ انصراف", "ucancel")]))
    await deliver(bot, user.id, b)


@router.message(CommandStart(deep_link=True))
async def start_with_code(m: Message, command: CommandObject, bot: Bot, is_admin: bool, state: FSMContext):
    await state.clear()
    await request_bundle(bot, m.from_user, command.args, is_admin, state)


@router.message(CommandStart())
async def start(m: Message, bot: Bot, is_admin: bool, state: FSMContext):
    await state.clear()
    if not is_admin and db.flag("force_join") and db.flag("join_on_start"):
        missing = await missing_channels(bot, m.from_user.id)
        if missing:
            return await m.answer(db.get_setting("join_text"), reply_markup=join_kb(missing, ""))
    await send_start(bot, m.from_user, is_admin)


@router.callback_query(F.data.startswith("join:"))
async def join_check(c: CallbackQuery, bot: Bot, is_admin: bool, state: FSMContext):
    if await missing_channels(bot, c.from_user.id):
        return await c.answer("❌ هنوز در همه کانال‌ها عضو نشده‌ای.", show_alert=True)
    await c.answer("✅ عضویت تایید شد")
    with suppress(TelegramAPIError):
        await c.message.delete()
    code = c.data[5:]
    if code:
        await request_bundle(bot, c.from_user, code, is_admin, state)
    else:
        await send_start(bot, c.from_user, is_admin)


@router.callback_query(F.data == "ucancel")
async def user_cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer("لغو شد")
    with suppress(TelegramAPIError):
        await c.message.delete()


@router.message(US.password, F.text, F.text != SUPPORT_BTN)
async def password_check(m: Message, bot: Bot, is_admin: bool, state: FSMContext):
    code = (await state.get_data()).get("code")
    b = await db.get_bundle(code)
    if not b:
        return await state.clear()
    if b["password"] and _norm(m.text) != _norm(b["password"]):
        return await m.reply("❌ رمز اشتباه است. دوباره بفرست:", reply_markup=kb([btn("❌ انصراف", "ucancel")]))
    await state.clear()
    await request_bundle(bot, m.from_user, code, is_admin, state, password_ok=True)


# ---------- anonymous support chat (user side) ----------
async def open_support(bot: Bot, uid: int, state: FSMContext):
    if not db.flag("support"):
        return await bot.send_message(uid, "📞 ارتباط با مدیریت فعلا غیرفعال است.", reply_markup=main_kb())
    await state.set_state(US.support)
    await bot.send_message(uid, db.get_setting("support_text"), reply_markup=ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=END_BTN)]], resize_keyboard=True))


@router.message(F.text == SUPPORT_BTN)
async def support_open(m: Message, bot: Bot, state: FSMContext):
    await open_support(bot, m.from_user.id, state)


@router.callback_query(F.data == "sup")
async def support_open_cb(c: CallbackQuery, bot: Bot, state: FSMContext):
    await c.answer()
    await open_support(bot, c.from_user.id, state)


@router.message(US.support, F.text == END_BTN)
async def support_close(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("✅ گفتگو بسته شد.", reply_markup=main_kb())


@router.message(US.support)
async def support_message(m: Message, bot: Bot):
    u = m.from_user
    row = await db.get_user(u.id)
    header = (f"📨 <b>پیام جدید از کاربر</b>\n\n"
              f"👤 {html.escape(u.full_name)}  ·  {'@' + u.username if u.username else 'بدون یوزرنیم'}\n"
              f"🆔 <code>{u.id}</code>  ·  <a href=\"tg://user?id={u.id}\">پروفایل</a>\n"
              f"📅 عضویت: {fmt_date(row['joined_at'])}\n\n"
              f"↩️ برای پاسخ، روی پیام ریپلای کن یا «✍️ پاسخ» را بزن.")
    markup = kb([btn("✍️ پاسخ", f"r:{u.id}"), btn("🚫 مسدود/رفع", f"u:b:{u.id}")])
    links = []
    for aid in db.all_admin_ids():
        try:
            h = await bot.send_message(aid, header)
            copy = await bot.copy_message(aid, m.chat.id, m.message_id, reply_markup=markup)
            links += [(aid, h.message_id, u.id), (aid, copy.message_id, u.id)]
        except TelegramAPIError:
            pass  # admin blocked the bot / never started it
    await db.save_support_msgs(links)
    await m.reply("✅ پیامت برای مدیریت ارسال شد." if links else "❌ ارسال نشد، کمی بعد دوباره تلاش کن.")

import html
from contextlib import suppress

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message, User

from bot import db
from bot.utils import btn, fill, fmt_duration, join_kb, kb, missing_channels, send_item

router = Router()


async def send_start(bot: Bot, user: User, is_admin: bool):
    text = fill(db.get_setting("start_text"), name=html.escape(user.first_name))
    markup = kb([btn("🎛 پنل مدیریت", "a:home")]) if is_admin else None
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


async def request_bundle(bot: Bot, user: User, code: str, is_admin: bool):
    b = await db.get_bundle(code)
    if not b or (not b["active"] and not is_admin):
        return await bot.send_message(user.id, "❌ این لینک نامعتبر است یا غیرفعال شده.")
    if not is_admin and db.flag("force_join"):
        missing = await missing_channels(bot, user.id)
        if missing:
            return await bot.send_message(user.id, db.get_setting("join_text"), reply_markup=join_kb(missing, code))
    await deliver(bot, user.id, b)


@router.message(CommandStart(deep_link=True))
async def start_with_code(m: Message, command: CommandObject, bot: Bot, is_admin: bool):
    await request_bundle(bot, m.from_user, command.args, is_admin)


@router.message(CommandStart())
async def start(m: Message, bot: Bot, is_admin: bool):
    if not is_admin and db.flag("force_join") and db.flag("join_on_start"):
        missing = await missing_channels(bot, m.from_user.id)
        if missing:
            return await m.answer(db.get_setting("join_text"), reply_markup=join_kb(missing, ""))
    await send_start(bot, m.from_user, is_admin)


@router.callback_query(F.data.startswith("join:"))
async def join_check(c: CallbackQuery, bot: Bot, is_admin: bool):
    if await missing_channels(bot, c.from_user.id):
        return await c.answer("❌ هنوز در همه کانال‌ها عضو نشده‌ای.", show_alert=True)
    await c.answer("✅ عضویت تایید شد")
    with suppress(TelegramAPIError):
        await c.message.delete()
    code = c.data[5:]
    if code:
        await request_bundle(bot, c.from_user, code, is_admin)
    else:
        await send_start(bot, c.from_user, is_admin)

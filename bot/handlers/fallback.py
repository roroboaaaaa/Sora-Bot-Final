from aiogram import Router
from aiogram.types import CallbackQuery, Message

from bot.utils import btn, kb

router = Router()


@router.message()
async def any_message(m: Message, is_admin: bool):
    if is_admin:
        return await m.answer("ورودی نامعتبر. برای لغو /cancel و برای پنل /panel را بزن.",
                              reply_markup=kb([btn("🎛 پنل مدیریت", "a:home")]))
    await m.answer("📥 برای دریافت فایل، روی لینک‌های داخل کانال بزن.")


@router.callback_query()
async def any_callback(c: CallbackQuery):
    await c.answer()

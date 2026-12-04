import asyncio
import logging
import time
from contextlib import suppress

from aiogram import Bot, F
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot import db
from bot.handlers.admin.common import BACK, S, admin_router
from bot.utils import btn, kb, retry, show

router = admin_router()
log = logging.getLogger(__name__)
_job = {"task": None, "stop": False}
STOP_KB = kb([btn("⏹ توقف ارسال", "bc:stop")])


@router.callback_query(F.data == "a:bc")
async def bc_start(c: CallbackQuery, state: FSMContext):
    if _job["task"] and not _job["task"].done():
        return await c.answer("⏳ یک ارسال همگانی در حال اجراست.", show_alert=True)
    await state.set_state(S.broadcast)
    await show(c, "📢 <b>ارسال همگانی</b>\n\nپیامی که می‌خواهی برای همه ارسال شود را بفرست "
                  "(متن، عکس، ویدیو، با دکمه یا هر چیز دیگر):", kb([btn("❌ لغو", "a:cancel")]))


@router.message(S.broadcast)
async def bc_message(m: Message, state: FSMContext):
    await state.update_data(src=m.message_id)
    n = len(await db.broadcast_targets())
    await m.reply(f"این پیام برای <b>{n}</b> کاربر ارسال شود؟\n\n"
                  "📋 <b>کپی</b>: بدون نام فرستنده\n↪️ <b>فوروارد</b>: با نام منبع (برای پست کانال مناسب است)",
                  reply_markup=kb([btn("📋 ارسال کپی", "bc:copy"), btn("↪️ فوروارد", "bc:fwd")],
                                  [btn("❌ لغو", "a:cancel")]))


@router.callback_query(F.data.in_({"bc:copy", "bc:fwd"}))
async def bc_go(c: CallbackQuery, state: FSMContext, bot: Bot):
    src = (await state.get_data()).get("src")
    if not src or (_job["task"] and not _job["task"].done()):
        return await c.answer("❌ منقضی شده یا ارسال دیگری در جریان است.", show_alert=True)
    await state.clear()
    await c.answer()
    progress = await c.message.answer("📢 شروع ارسال…", reply_markup=STOP_KB)
    _job["stop"] = False
    _job["task"] = asyncio.create_task(run(bot, c.from_user.id, src, c.data == "bc:fwd", progress))


@router.callback_query(F.data == "bc:stop")
async def bc_stop(c: CallbackQuery):
    _job["stop"] = True
    await c.answer("⏹ در حال توقف…")


async def run(bot: Bot, admin_chat: int, src: int, forward: bool, progress: Message):
    ids = await db.broadcast_targets()
    sent = failed = blocked = 0
    t0 = last = time.monotonic()
    send = bot.forward_message if forward else bot.copy_message

    def status(head):
        return (f"{head}\n\n✅ موفق: {sent}\n🚫 بلاک کرده: {blocked}\n❌ خطا: {failed}\n"
                f"📊 {sent + blocked + failed} از {len(ids)} — ⏱ {int(time.monotonic() - t0)} ثانیه")

    try:
        for uid in ids:
            if _job["stop"]:
                break
            try:
                await retry(send, chat_id=uid, from_chat_id=admin_chat, message_id=src)
                sent += 1
            except TelegramForbiddenError:
                blocked += 1
                await db.mark_blocked(uid)
            except TelegramAPIError:
                failed += 1
            if time.monotonic() - last > 3:
                last = time.monotonic()
                with suppress(TelegramAPIError):
                    await progress.edit_text(status("📢 در حال ارسال…"), reply_markup=STOP_KB)
            await asyncio.sleep(0.04)  # ~25 msg/s, under Telegram's ~30/s bot limit
    except Exception:
        log.exception("broadcast crashed")
    head = "⏹ ارسال متوقف شد." if _job["stop"] else "✅ ارسال همگانی تمام شد."
    with suppress(TelegramAPIError):
        await progress.edit_text(status(head), reply_markup=kb([BACK]))

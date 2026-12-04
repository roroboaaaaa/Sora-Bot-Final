"""Ads / broadcast: one or more messages (albums kept intact) copied or forwarded to every user."""
import asyncio
import logging
import time
from contextlib import suppress

from aiogram import Bot, F
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReactionTypeEmoji

from bot import db
from bot.handlers.admin.common import BACK, S, admin_router, bc_drafts
from bot.utils import btn, kb, retry, show

router = admin_router()
log = logging.getLogger(__name__)
_job = {"task": None, "stop": False}
STOP_KB = kb([btn("⏹ توقف ارسال", "bc:stop")])


def _running() -> bool:
    return bool(_job["task"] and not _job["task"].done())


@router.callback_query(F.data == "a:bc")
async def bc_start(c: CallbackQuery, state: FSMContext):
    if _running():
        return await c.answer("⏳ یک ارسال همگانی در حال اجراست.", show_alert=True)
    await state.set_state(S.broadcast)
    bc_drafts[c.from_user.id] = []
    await show(c, "📢 <b>تبلیغ / ارسال همگانی</b>\n\n"
                  "پیام‌های تبلیغ را بفرست؛ می‌توانی <b>چند پیام</b> پشت سر هم بفرستی "
                  "(متن، عکس، آلبوم، ویدیو یا فوروارد از کانال).\n"
                  "بعد «✅ پایان و پیش‌نمایش» را بزن.",
               kb([btn("✅ پایان و پیش‌نمایش", "bc:ready")], [btn("❌ لغو", "a:cancel")]))


@router.message(S.broadcast)
async def bc_collect(m: Message):
    bc_drafts.setdefault(m.from_user.id, []).append(m.message_id)
    with suppress(TelegramAPIError):
        await m.react([ReactionTypeEmoji(emoji="👍")])


@router.callback_query(F.data == "bc:ready")
async def bc_ready(c: CallbackQuery, state: FSMContext, bot: Bot):
    mids = sorted(bc_drafts.get(c.from_user.id) or [])
    if not mids:
        return await c.answer("هنوز پیامی نفرستادی!", show_alert=True)
    await state.set_state(None)  # stop collecting, keep the draft
    await c.answer()
    await c.message.answer("👇 <b>پیش‌نمایش تبلیغ</b> (کاربران دقیقا همین را می‌بینند):")
    await bot.copy_messages(c.from_user.id, c.from_user.id, mids)
    n = len(await db.broadcast_targets())
    await c.message.answer(
        f"☝️ این {len(mids)} پیام برای <b>{n}</b> کاربر ارسال شود؟\n\n"
        "📋 <b>کپی</b>: بدون نام فرستنده\n↪️ <b>فوروارد</b>: با نام منبع (برای پست کانال، بازدید کانال بالا می‌رود)",
        reply_markup=kb([btn("📋 ارسال کپی", "bc:copy"), btn("↪️ فوروارد", "bc:fwd")],
                        [btn("❌ لغو", "a:cancel")]))


@router.callback_query(F.data.in_({"bc:copy", "bc:fwd"}))
async def bc_go(c: CallbackQuery, bot: Bot):
    mids = sorted(bc_drafts.pop(c.from_user.id, None) or [])
    if not mids or _running():
        return await c.answer("❌ منقضی شده یا ارسال دیگری در جریان است.", show_alert=True)
    await c.answer()
    with suppress(TelegramAPIError):
        await c.message.edit_reply_markup(reply_markup=None)
    progress = await c.message.answer("📢 شروع ارسال…", reply_markup=STOP_KB)
    _job["stop"] = False
    _job["task"] = asyncio.create_task(run(bot, c.from_user.id, mids, c.data == "bc:fwd", progress))


@router.callback_query(F.data == "bc:stop")
async def bc_stop(c: CallbackQuery):
    _job["stop"] = True
    await c.answer("⏹ در حال توقف…")


async def run(bot: Bot, admin_chat: int, mids: list[int], forward: bool, progress: Message):
    ids = await db.broadcast_targets()
    sent = failed = blocked = 0
    t0 = last = time.monotonic()
    # plural methods keep albums grouped and send the whole ad in one API call per user
    send = bot.forward_messages if forward else bot.copy_messages

    def status(head):
        return (f"{head}\n\n✅ موفق: {sent}\n🚫 بلاک کرده: {blocked}\n❌ خطا: {failed}\n"
                f"📊 {sent + blocked + failed} از {len(ids)} — ⏱ {int(time.monotonic() - t0)} ثانیه")

    try:
        for uid in ids:
            if _job["stop"]:
                break
            try:
                await retry(send, chat_id=uid, from_chat_id=admin_chat, message_ids=mids)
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
            await asyncio.sleep(0.05 * len(mids))  # stay under Telegram's ~30 msg/s bot limit
    except Exception:
        log.exception("broadcast crashed")
    head = "⏹ ارسال متوقف شد." if _job["stop"] else "✅ ارسال همگانی تمام شد."
    with suppress(TelegramAPIError):
        await progress.edit_text(status(head), reply_markup=kb([BACK]))

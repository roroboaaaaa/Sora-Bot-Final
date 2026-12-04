"""Admin side of the anonymous support chat: the user never learns which admin answered."""
import html

from aiogram import Bot, F
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot import db
from bot.handlers.admin.common import S, admin_router
from bot.utils import btn, kb

router = admin_router()


async def send_reply(m: Message, bot: Bot, uid: int):
    try:
        await bot.send_message(uid, "📩 <b>پاسخ مدیریت:</b>")
        await bot.copy_message(uid, m.chat.id, m.message_id, reply_markup=kb([btn("💬 پاسخ دادن", "sup")]))
    except TelegramForbiddenError:
        return await m.reply("❌ کاربر ربات را بلاک کرده است.")
    except TelegramAPIError as e:
        return await m.reply(f"❌ ارسال نشد: {html.escape(str(e))}")
    await m.reply("✅ پاسخ ارسال شد.")
    # tell the other admins so two people don't answer the same message
    for aid in db.all_admin_ids() - {m.from_user.id}:
        try:
            await bot.send_message(aid, f"ℹ️ {html.escape(m.from_user.full_name)} به کاربر <code>{uid}</code> پاسخ داد.")
        except TelegramAPIError:
            pass


async def support_reply_filter(m: Message) -> dict | bool:
    if not m.reply_to_message:
        return False
    uid = await db.support_target(m.chat.id, m.reply_to_message.message_id)
    return {"target": uid} if uid else False


@router.message(support_reply_filter)
async def reply_by_swipe(m: Message, bot: Bot, target: int):
    await send_reply(m, bot, target)


@router.callback_query(F.data.startswith("r:"))
async def reply_button(c: CallbackQuery, state: FSMContext):
    uid = int(c.data[2:])
    await state.set_state(S.reply)
    await state.update_data(uid=uid)
    await c.answer()
    await c.message.answer(f"✍️ پاسخت به <code>{uid}</code> را بفرست (هر نوع پیامی):",
                           reply_markup=kb([btn("❌ لغو", "a:cancel")]))


@router.message(S.reply)
async def reply_by_state(m: Message, state: FSMContext, bot: Bot):
    uid = (await state.get_data())["uid"]
    await state.clear()
    await send_reply(m, bot, uid)

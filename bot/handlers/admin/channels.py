import html

from aiogram import Bot, F
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot import db
from bot.handlers.admin.common import BACK, S, admin_router
from bot.utils import ascii_digits, btn, kb, show

router = admin_router()


async def channels_view(ev):
    chans = await db.get_channels()
    rows = [[btn(f"📣 {c['title']}", url=c["link"]), btn("❌ حذف", f"a:chd:{c['chat_id']}")] for c in chans]
    rows += [[btn("➕ افزودن کانال / گروه", "a:cha")],
             [btn(f"جوین اجباری: {'✅ روشن' if db.flag('force_join') else '❌ خاموش'}", "a:chtog")],
             [BACK]]
    await show(ev, f"📣 <b>جوین اجباری</b> ({len(chans)} کانال)\n\n"
                   "ربات باید در هر کانال/گروه <b>ادمین</b> باشد تا بتواند عضویت را بررسی کند.", kb(*rows))


@router.callback_query(F.data == "a:ch")
async def channels(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await channels_view(c)


@router.callback_query(F.data == "a:chtog")
async def channels_toggle(c: CallbackQuery):
    await db.set_setting("force_join", "0" if db.flag("force_join") else "1")
    await channels_view(c)


@router.callback_query(F.data.startswith("a:chd:"))
async def channel_delete(c: CallbackQuery):
    await db.del_channel(int(c.data[6:]))
    await channels_view(c)


@router.callback_query(F.data == "a:cha")
async def channel_add_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(S.channel)
    await show(c, "➕ اول ربات را در کانال ادمین کن، بعد یکی از این‌ها را بفرست:\n\n"
                  "• یک پیام <b>فوروارد شده</b> از کانال\n"
                  "• یوزرنیم: <code>@channel</code>\n"
                  "• آیدی عددی: <code>-1001234567890</code>\n\n"
                  "برای کانال خصوصی یا لینک درخواست عضویت، می‌توانی لینک دلخواه را بعد از آن با فاصله بنویسی:\n"
                  "<code>-1001234567890 https://t.me/+AbCdEf</code>",
               kb([btn("❌ لغو", "a:ch")]))


@router.message(S.channel)
async def channel_add(m: Message, state: FSMContext, bot: Bot):
    link = None
    origin = getattr(m.forward_origin, "chat", None)
    if origin:
        ref = origin.id
    elif m.text:
        ref, *rest = m.text.split()
        link = rest[0] if rest else None
        ref = ascii_digits(ref)
        if ref.lstrip("-").isdigit():
            ref = int(ref)
    else:
        return await m.reply("❌ ورودی نامعتبر.")
    try:
        chat = await bot.get_chat(ref)
        me = await bot.get_chat_member(chat.id, bot.id)
        if me.status != ChatMemberStatus.ADMINISTRATOR:
            return await m.reply("❌ ربات در این چت ادمین نیست. اول ادمینش کن و دوباره بفرست.")
        if not link:
            link = (f"https://t.me/{chat.username}" if chat.username
                    else chat.invite_link or await bot.export_chat_invite_link(chat.id))
    except TelegramAPIError as e:
        return await m.reply(f"❌ دسترسی به این چت ممکن نیست (ربات عضو/ادمین نیست؟)\n<code>{html.escape(str(e))}</code>")
    if not link.startswith(("https://", "http://", "tg://")):
        return await m.reply("❌ لینک نامعتبر است.")
    await state.clear()
    await db.add_channel(chat.id, chat.title or str(chat.id), link)
    await m.answer(f"✅ «{html.escape(chat.title or '')}» اضافه شد.")
    await channels_view(m)

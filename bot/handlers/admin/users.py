import csv
import html
import io
from datetime import datetime

from aiogram import F
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from bot import db
from bot.config import OWNER_IDS
from bot.handlers.admin.common import BACK, S, admin_router
from bot.utils import ascii_digits, btn, kb, show

router = admin_router()


def _ts(t: int) -> str:
    return f"{datetime.fromtimestamp(t):%Y-%m-%d %H:%M}"


# ---------- users ----------
@router.callback_query(F.data == "a:users")
async def users_menu(c: CallbackQuery, state: FSMContext):
    await state.clear()
    s = await db.stats()
    await show(c, f"👥 <b>کاربران</b>\n\nکل: {s['users']}   فعال: {s['alive']}   مسدود: {s['banned']}",
               kb([btn("🔍 جستجو / مسدودسازی کاربر", "a:uf")], [btn("📤 خروجی CSV کاربران", "a:ux")], [BACK]))


@router.callback_query(F.data == "a:uf")
async def user_find_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(S.user_find)
    await show(c, "🔍 آیدی عددی، یوزرنیم (@user) یا یک پیام فوروارد شده از کاربر را بفرست.\n"
                  "(کاربر باید قبلا ربات را استارت کرده باشد)", kb([btn("❌ لغو", "a:users")]))


async def user_view(ev, u):
    status = "⛔️ مسدود" if u["banned"] else "🚫 ربات را بلاک کرده" if u["blocked"] else "✅ عادی"
    text = (f"👤 <b>{html.escape(u['first_name'] or '')}</b>\n"
            f"🆔 <code>{u['id']}</code>\n"
            f"یوزرنیم: {'@' + u['username'] if u['username'] else '—'}\n"
            f"عضویت: {_ts(u['joined_at'])}\nآخرین فعالیت: {_ts(u['last_seen'])}\nوضعیت: {status}")
    await show(ev, text, kb([btn("✅ رفع مسدودی" if u["banned"] else "🚫 مسدود کن", f"u:b:{u['id']}")],
                            [btn("🔙 کاربران", "a:users")]))


@router.message(S.user_find)
async def user_find(m: Message, state: FSMContext):
    sender = getattr(m.forward_origin, "sender_user", None)
    q = ascii_digits((m.text or "").strip())
    if sender:
        u = await db.get_user(sender.id)
    elif q.isdigit():
        u = await db.get_user(int(q))
    elif q:
        u = await db.find_user(q)
    else:
        u = None
    if not u:
        return await m.reply("❌ کاربر پیدا نشد. دوباره بفرست یا /cancel")
    await state.clear()
    await user_view(m, u)


@router.callback_query(F.data.startswith("u:b:"))
async def user_ban_toggle(c: CallbackQuery):
    uid = int(c.data[4:])
    if db.is_admin(uid):
        return await c.answer("❌ ادمین را نمی‌شود مسدود کرد.", show_alert=True)
    u = await db.get_user(uid)
    await db.set_banned(uid, not u["banned"])
    await user_view(c, await db.get_user(uid))


@router.callback_query(F.data == "a:ux")
async def users_export(c: CallbackQuery):
    await c.answer("⏳ در حال آماده‌سازی…")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "first_name", "username", "joined_at", "last_seen", "banned", "blocked"])
    for u in await db.all_users():
        w.writerow([u["id"], u["first_name"], u["username"], _ts(u["joined_at"]), _ts(u["last_seen"]),
                    u["banned"], u["blocked"]])
    data = buf.getvalue().encode("utf-8-sig")  # BOM so Excel shows Persian names correctly
    await c.message.answer_document(BufferedInputFile(data, f"users-{datetime.now():%Y%m%d}.csv"))


# ---------- admins (owners only can change) ----------
async def admins_view(ev):
    lines = [f"👑 <code>{i}</code> (مالک)" for i in sorted(OWNER_IDS)]
    rows = [[btn(f"❌ حذف {i}", f"a:admd:{i}")] for i in db.list_admins()]
    lines += [f"👮 <code>{i}</code>" for i in db.list_admins()]
    await show(ev, "👮 <b>ادمین‌ها</b>\n\n" + "\n".join(lines) + "\n\nفقط مالک‌ها (تعریف‌شده در .env) می‌توانند ادمین اضافه/حذف کنند.",
               kb(*rows, [btn("➕ افزودن ادمین", "a:adma")], [BACK]))


@router.callback_query(F.data == "a:adm")
async def admins(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await admins_view(c)


@router.callback_query(F.data.startswith("a:adm"))
async def admins_change(c: CallbackQuery, state: FSMContext):
    if c.from_user.id not in OWNER_IDS:
        return await c.answer("⛔️ فقط مالک ربات.", show_alert=True)
    if c.data == "a:adma":
        await state.set_state(S.admin_add)
        return await show(c, "➕ آیدی عددی ادمین جدید را بفرست (یا یک پیام از او فوروارد کن):",
                          kb([btn("❌ لغو", "a:adm")]))
    await db.del_admin(int(c.data[7:]))
    await admins_view(c)


@router.message(S.admin_add)
async def admin_add(m: Message, state: FSMContext):
    if m.from_user.id not in OWNER_IDS:
        return
    sender = getattr(m.forward_origin, "sender_user", None)
    q = ascii_digits((m.text or "").strip())
    uid = sender.id if sender else int(q) if q.isdigit() else None
    if not uid:
        return await m.reply("❌ آیدی عددی نامعتبر.")
    await state.clear()
    await db.add_admin(uid)
    await m.answer(f"✅ <code>{uid}</code> ادمین شد.")
    await admins_view(m)

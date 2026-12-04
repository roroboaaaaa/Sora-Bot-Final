import html
import os
from datetime import datetime

from aiogram import F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from bot import db
from bot.handlers.admin.common import (BACK, DURATION_HELP, HOME, S, admin_router, batches, bc_drafts, home_kb,
                                       timer_kb)
from bot.utils import MAX_DELETE_AFTER, btn, fmt_duration, kb, parse_duration, show

router = admin_router()


@router.message(Command("panel", "cancel"))
@router.callback_query(F.data.in_({"a:home", "a:cancel"}))
async def home(ev: Message | CallbackQuery, state: FSMContext):
    await state.clear()
    batches.pop(ev.from_user.id, None)
    bc_drafts.pop(ev.from_user.id, None)
    await show(ev, HOME, home_kb())


# ---------- stats ----------
@router.callback_query(F.data == "a:stats")
async def stats(c: CallbackQuery):
    s = await db.stats()
    top = await db.top_bundles(5)
    lines = "\n".join(f"{i}. {html.escape(b['title'][:35])} — ⬇️{b['downloads']}" for i, b in enumerate(top, 1))
    text = (f"📊 <b>آمار ربات</b>\n\n"
            f"👥 کل کاربران: <b>{s['users']}</b>\n"
            f"✅ فعال (ربات رو بلاک نکرده): {s['alive']}\n"
            f"🆕 عضو جدید ۲۴ ساعت: {s['new24']}\n"
            f"⚡️ فعال ۲۴ ساعت: {s['active24']}\n"
            f"⛔️ مسدود: {s['banned']}\n\n"
            f"🔗 تعداد لینک‌ها: {s['bundles']}\n"
            f"🗂 تعداد فایل‌ها: {s['items']}\n"
            f"⬇️ کل دریافت‌ها: {s['downloads']}\n\n"
            f"🏆 <b>پربازدیدترین‌ها</b>\n{lines or '—'}")
    await show(c, text, kb([btn("🔄 بروزرسانی", "a:stats")], [BACK]))


# ---------- settings ----------
TOGGLES = {
    "force_join": "📣 جوین اجباری",
    "join_on_start": "🚪 جوین اجباری از /start",
    "protect_content": "🔒 ضد فوروارد/ذخیره",
    "support": "📞 ارتباط با مدیریت",
    "maintenance": "🛠 حالت تعمیر",
}


async def settings_view(ev):
    rows = [[btn(f"⏱ زمان حذف: {fmt_duration(int(db.get_setting('delete_after')))}", "a:timer")]]
    rows += [[btn(f"{label}: {'✅' if db.flag(k) else '❌'}", f"a:tog:{k}")] for k, label in TOGGLES.items()]
    rows.append([BACK])
    text = ("⚙️ <b>تنظیمات</b>\n\n"
            "• <b>زمان حذف</b>: فایل‌ها بعد از این مدت از چت کاربر پاک می‌شوند (برای هر لینک جدا هم قابل تغییر است).\n"
            "• <b>جوین اجباری از /start</b>: علاوه بر دریافت فایل، برای استارت ربات هم عضویت لازم است.\n"
            "• <b>ضد فوروارد/ذخیره</b>: کاربر نمی‌تواند فایل را فوروارد یا در Saved Messages ذخیره کند. "
            "⚠️ با «ذخیره قبل از حذف» تداخل دارد.\n"
            "• <b>ارتباط با مدیریت</b>: دکمه‌ی چت ناشناس با ادمین‌ها برای کاربران.\n"
            "• <b>حالت تعمیر</b>: ربات فقط به ادمین‌ها جواب می‌دهد.")
    await show(ev, text, kb(*rows))


@router.callback_query(F.data == "a:set")
async def settings(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await settings_view(c)


@router.callback_query(F.data.startswith("a:tog:"))
async def toggle(c: CallbackQuery):
    key = c.data[6:]
    if key in TOGGLES:
        await db.set_setting(key, "0" if db.flag(key) else "1")
    await settings_view(c)


@router.callback_query(F.data == "a:timer")
async def timer_menu(c: CallbackQuery):
    await show(c, "⏱ <b>زمان حذف پیش‌فرض</b>\nفایل‌ها چقدر بعد از ارسال از چت کاربر پاک شوند؟",
               timer_kb("a:tm:", "a:set"))


@router.callback_query(F.data.startswith("a:tm:"))
async def timer_set(c: CallbackQuery, state: FSMContext):
    val = c.data[5:]
    if val == "custom":
        await state.set_state(S.timer)
        return await show(c, f"✍️ {DURATION_HELP}", kb([btn("❌ لغو", "a:set")]))
    await db.set_setting("delete_after", int(val))
    await settings_view(c)


@router.message(S.timer)
async def timer_custom(m: Message, state: FSMContext):
    sec = parse_duration(m.text or "")
    if sec is None or sec > MAX_DELETE_AFTER:
        return await m.reply(f"❌ نامعتبر. {DURATION_HELP}")
    await state.clear()
    await db.set_setting("delete_after", sec)
    await settings_view(m)


# ---------- editable texts ----------
TEXTS = {
    "start_text": ("👋 پیام خوش‌آمد", "{name} = نام کاربر"),
    "join_text": ("📣 پیام جوین اجباری", ""),
    "notice_text": ("⚠️ هشدار حذف فایل", "{time} = زمان باقی‌مانده"),
    "deleted_text": ("🗑 پیام بعد از حذف", ""),
    "maintenance_text": ("🛠 پیام حالت تعمیر", ""),
    "banned_text": ("⛔️ پیام کاربر مسدود", ""),
    "support_text": ("📞 پیام شروع گفتگو با مدیریت", ""),
}


@router.callback_query(F.data == "a:txt")
async def texts_menu(c: CallbackQuery, state: FSMContext):
    await state.clear()
    rows = [[btn(label, f"a:tx:{k}")] for k, (label, _) in TEXTS.items()]
    await show(c, "📝 <b>متن‌های ربات</b>\nکدام را می‌خواهی ویرایش کنی؟", kb(*rows, [BACK]))


@router.callback_query(F.data.startswith("a:tx:"))
async def text_edit(c: CallbackQuery, state: FSMContext):
    key = c.data[5:]
    label, hint = TEXTS[key]
    await state.set_state(S.text)
    await state.update_data(key=key)
    await show(c, f"{label}\n\n<b>متن فعلی:</b>\n{db.get_setting(key)}\n\n"
                  f"✍️ متن جدید را بفرست (بولد، لینک و ... حفظ می‌شود).\n{hint}",
               kb([btn("↩️ بازگردانی پیش‌فرض", f"a:txr:{key}")], [btn("🔙 بازگشت", "a:txt")]))


@router.callback_query(F.data.startswith("a:txr:"))
async def text_reset(c: CallbackQuery, state: FSMContext):
    await db.reset_setting(c.data[6:])
    await c.answer("✅ بازگردانی شد", show_alert=True)
    await texts_menu(c, state)


@router.message(S.text)
async def text_save(m: Message, state: FSMContext):
    if not m.text:
        return await m.reply("❌ فقط متن بفرست.")
    key = (await state.get_data())["key"]
    await state.clear()
    await db.set_setting(key, m.html_text)
    await m.answer("✅ ذخیره شد. پیش‌نمایش:")
    await m.answer(db.get_setting(key), reply_markup=kb([btn("🔙 متن‌ها", "a:txt")]))


# ---------- backup ----------
@router.callback_query(F.data == "a:backup")
async def backup(c: CallbackQuery):
    await c.answer("⏳ در حال تهیه بکاپ…")
    path = await db.snapshot()
    try:
        name = f"backup-{datetime.now():%Y%m%d-%H%M}.db"
        await c.message.answer_document(FSInputFile(path, filename=name),
                                        caption="💾 بکاپ کامل دیتابیس (کاربران، لینک‌ها، تنظیمات)")
    finally:
        os.remove(path)

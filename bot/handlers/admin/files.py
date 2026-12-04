import asyncio
import html
from contextlib import suppress

from aiogram import Bot, F
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReactionTypeEmoji

from bot import db
from bot.handlers.admin.common import BACK, DURATION_HELP, S, admin_router, batches, timer_kb
from bot.utils import (MAX_DELETE_AFTER, ascii_digits, btn, deep_link, extract_item, fmt_date, fmt_duration, fmt_size, kb, new_code,
                       parse_duration, send_item, share_url, show)

router = admin_router()
PAGE = 8
_albums: dict[str, list[Message]] = {}

KIND_NAMES = {"document": "فایل", "video": "ویدیو", "photo": "عکس", "audio": "موزیک", "voice": "ویس",
              "animation": "گیف", "video_note": "ویدیو مسیج", "sticker": "استیکر", "text": "متن"}


def guess_title(items: list[dict]) -> str:
    first = items[0]
    name = first["file_name"] or (first["text"] or "").split("\n")[0][:50] or KIND_NAMES[first["kind"]]
    return f"{name} (+{len(items) - 1})" if len(items) > 1 else name


async def save_and_reply(m: Message, items: list[dict], admin_id: int):
    code = new_code()
    await db.create_bundle(code, guess_title(items), admin_id, items)
    await m.answer(f"✅ <b>ذخیره شد</b> ({len(items)} مورد)\n\n🔗 لینک:\n<code>{deep_link(code)}</code>",
                   reply_markup=kb([btn("⚙️ مدیریت", f"b:{code}"), btn("📤 اشتراک", url=share_url(code))]))


# ---------- upload ----------
@router.message(StateFilter(None), F.media_group_id)
async def upload_album(m: Message):
    parts = _albums.setdefault(m.media_group_id, [])
    parts.append(m)
    if len(parts) > 1:
        return
    await asyncio.sleep(1.5)  # wait for the rest of the album
    msgs = sorted(_albums.pop(m.media_group_id), key=lambda x: x.message_id)
    await save_and_reply(m, [extract_item(x) for x in msgs], m.from_user.id)


@router.message(StateFilter(None))
async def upload_single(m: Message):
    it = extract_item(m)
    if not it or it["kind"] == "text":
        return await m.answer("برای ساخت لینک، فایل بفرست. برای متن از «آپلود گروهی» استفاده کن.",
                              reply_markup=kb([btn("🎛 پنل مدیریت", "a:home")]))
    await save_and_reply(m, [it], m.from_user.id)


@router.callback_query(F.data == "a:batch")
async def batch_start(c: CallbackQuery, state: FSMContext):
    await state.set_state(S.batch)
    batches[c.from_user.id] = []
    await show(c, "📦 <b>آپلود گروهی</b>\n\nهر تعداد فایل، آلبوم یا متن که می‌خوای بفرست "
                  "(به همین ترتیب به کاربر داده می‌شود)، بعد «✅ پایان» را بزن.",
               kb([btn("✅ پایان و ساخت لینک", "a:bdone")], [btn("❌ لغو", "a:cancel")]))


@router.message(S.batch)
async def batch_add(m: Message):
    it = extract_item(m)
    if not it:
        return await m.reply("❌ این نوع پیام پشتیبانی نمی‌شود.")
    batches.setdefault(m.from_user.id, []).append((m.message_id, it))
    with suppress(TelegramAPIError):
        await m.react([ReactionTypeEmoji(emoji="👍")])


@router.callback_query(F.data == "a:bdone")
async def batch_done(c: CallbackQuery, state: FSMContext):
    parts = batches.get(c.from_user.id)
    if not parts:
        return await c.answer("هنوز چیزی نفرستادی!", show_alert=True)
    del batches[c.from_user.id]
    await state.clear()
    await c.answer()
    await save_and_reply(c.message, [it for _, it in sorted(parts, key=lambda p: p[0])], c.from_user.id)


# ---------- list / search ----------
async def render_list(ev, page: int, search: str | None = None):
    total = await db.count_bundles(search)
    bundles = await db.list_bundles(page * PAGE, PAGE, search)
    rows = [[btn(f"{'🟢' if b['active'] else '🔴'}{'🔑' if b['password'] else ''} {b['title'][:40]} · ⬇️{b['downloads']}",
                 f"b:{b['code']}")]
            for b in bundles]
    if not search:
        nav = []
        if page > 0:
            nav.append(btn("⬅️ قبلی", f"a:files:{page - 1}"))
        if (page + 1) * PAGE < total:
            nav.append(btn("بعدی ➡️", f"a:files:{page + 1}"))
        rows.append(nav)
    rows.append([btn("🔍 جستجو", "a:fsearch"), BACK])
    title = f"🔍 نتایج «{html.escape(search)}»" if search else f"📁 <b>لینک‌ها</b> — صفحه {page + 1}"
    await show(ev, f"{title}\nتعداد: {total}" + ("" if total else "\n\nهنوز چیزی نیست."), kb(*rows))


@router.callback_query(F.data.startswith("a:files:"))
async def files_list(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await render_list(c, int(c.data.split(":")[2]))


@router.callback_query(F.data == "a:fsearch")
async def search_start(c: CallbackQuery, state: FSMContext):
    await state.set_state(S.search)
    await show(c, "🔍 بخشی از عنوان یا کد لینک را بفرست:", kb([btn("❌ لغو", "a:files:0")]))


@router.message(S.search, F.text)
async def search_do(m: Message, state: FSMContext):
    await state.clear()
    q = m.text.strip().rsplit("start=", 1)[-1]  # a pasted full link works too
    await render_list(m, 0, q)


# ---------- single bundle ----------
PROTECT_NAMES = {None: "پیش‌فرض", 1: "روشن", 0: "خاموش"}


async def bundle_view(ev, code: str):
    b = await db.get_bundle(code)
    if not b:
        return await show(ev, "❌ این لینک پیدا نشد.", kb([btn("🔙 لیست", "a:files:0")]))
    items = await db.get_items(code)
    size = sum(i["file_size"] or 0 for i in items)
    timer = "پیش‌فرض" if b["delete_after"] is None else fmt_duration(b["delete_after"])
    protect = PROTECT_NAMES[b["protect"]]
    uniq = await db.unique_downloads(code)
    cap = f"{uniq} از {b['max_downloads']}" if b["max_downloads"] else "نامحدود"
    pw = f"<code>{html.escape(b['password'])}</code>" if b["password"] else "ندارد"
    text = (f"📄 <b>{html.escape(b['title'])}</b>\n\n"
            f"🔗 <code>{deep_link(code)}</code>\n\n"
            f"🗂 تعداد: {len(items)}   💾 حجم: {fmt_size(size)}\n"
            f"⬇️ دریافت: {b['downloads']}   👤 یکتا: {uniq}\n"
            f"🎯 سقف دریافت: {cap}\n"
            f"🔑 رمز: {pw}\n"
            f"⏱ زمان حذف: {timer}\n"
            f"🔒 ضد فوروارد: {protect}\n"
            f"📅 ساخت: {fmt_date(b['created_at'])}\n"
            f"وضعیت: {'🟢 فعال' if b['active'] else '🔴 غیرفعال'}")
    await show(ev, text, kb(
        [btn("👁 پیش‌نمایش", f"bp:{code}"), btn("✏️ تغییر نام", f"bn:{code}")],
        [btn("⏱ زمان حذف", f"bt:{code}"), btn(f"🔒 ضد فوروارد: {protect}", f"bpr:{code}")],
        [btn("🔑 رمز", f"bpw:{code}"), btn("🎯 سقف دریافت", f"bcap:{code}")],
        [btn("🔴 غیرفعال کن" if b["active"] else "🟢 فعال کن", f"ba:{code}"), btn("🗑 حذف", f"bd:{code}")],
        [btn("📤 اشتراک لینک", url=share_url(code))],
        [btn("🔙 لیست", "a:files:0")],
    ))


@router.callback_query(F.data.startswith("b:"))
async def bundle_open(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await bundle_view(c, c.data[2:])


@router.callback_query(F.data.startswith("bp:"))
async def bundle_preview(c: CallbackQuery, bot: Bot):
    await c.answer()
    for it in await db.get_items(c.data[3:]):
        with suppress(TelegramAPIError):
            await send_item(bot, c.from_user.id, it, False)


@router.callback_query(F.data.startswith("ba:"))
async def bundle_toggle_active(c: CallbackQuery):
    code = c.data[3:]
    b = await db.get_bundle(code)
    if b:
        await db.update_bundle(code, active=0 if b["active"] else 1)
    await bundle_view(c, code)


@router.callback_query(F.data.startswith("bpr:"))
async def bundle_toggle_protect(c: CallbackQuery):
    code = c.data[4:]
    b = await db.get_bundle(code)
    if b:
        await db.update_bundle(code, protect={None: 1, 1: 0, 0: None}[b["protect"]])
    await bundle_view(c, code)


@router.callback_query(F.data.startswith("bd:"))
async def bundle_delete_ask(c: CallbackQuery):
    code = c.data[3:]
    await show(c, "🗑 این لینک و فایل‌هایش برای همیشه حذف شود؟",
               kb([btn("✅ بله، حذف کن", f"bdy:{code}"), btn("❌ نه", f"b:{code}")]))


@router.callback_query(F.data.startswith("bdy:"))
async def bundle_delete(c: CallbackQuery):
    await db.delete_bundle(c.data[4:])
    await c.answer("🗑 حذف شد", show_alert=True)
    await render_list(c, 0)


@router.callback_query(F.data.startswith("bn:"))
async def bundle_rename_ask(c: CallbackQuery, state: FSMContext):
    code = c.data[3:]
    await state.set_state(S.bundle_name)
    await state.update_data(code=code)
    await show(c, "✏️ عنوان جدید را بفرست:", kb([btn("❌ لغو", f"b:{code}")]))


@router.message(S.bundle_name, F.text)
async def bundle_rename(m: Message, state: FSMContext):
    code = (await state.get_data())["code"]
    await state.clear()
    await db.update_bundle(code, title=m.text[:100])
    await bundle_view(m, code)


@router.callback_query(F.data.startswith("bt:"))
async def bundle_timer(c: CallbackQuery, state: FSMContext):
    _, code, *val = c.data.split(":")
    if not val:
        return await show(c, "⏱ <b>زمان حذف این لینک</b>", timer_kb(f"bt:{code}:", f"b:{code}", True))
    if val[0] == "custom":
        await state.set_state(S.bundle_timer)
        await state.update_data(code=code)
        return await show(c, f"✍️ {DURATION_HELP}", kb([btn("❌ لغو", f"b:{code}")]))
    await db.update_bundle(code, delete_after=None if val[0] == "d" else int(val[0]))
    await bundle_view(c, code)


@router.message(S.bundle_timer)
async def bundle_timer_custom(m: Message, state: FSMContext):
    sec = parse_duration(m.text or "")
    if sec is None or sec > MAX_DELETE_AFTER:
        return await m.reply(f"❌ نامعتبر. {DURATION_HELP}")
    code = (await state.get_data())["code"]
    await state.clear()
    await db.update_bundle(code, delete_after=sec)
    await bundle_view(m, code)


# ---------- password / download cap ----------
@router.callback_query(F.data.startswith("bpw:"))
async def bundle_password_ask(c: CallbackQuery, state: FSMContext):
    code = c.data[4:]
    await state.set_state(S.bundle_pass)
    await state.update_data(code=code)
    await show(c, "🔑 رمز جدید این لینک را بفرست (حداکثر ۶۴ کاراکتر).\n"
                  "کاربری که قبلا این لینک را گرفته، دوباره رمز نمی‌خواهد.",
               kb([btn("🗑 حذف رمز", f"bpwx:{code}")], [btn("❌ لغو", f"b:{code}")]))


@router.callback_query(F.data.startswith("bpwx:"))
async def bundle_password_remove(c: CallbackQuery, state: FSMContext):
    await state.clear()
    code = c.data[5:]
    await db.update_bundle(code, password=None)
    await bundle_view(c, code)


@router.message(S.bundle_pass, F.text)
async def bundle_password_set(m: Message, state: FSMContext):
    if len(m.text) > 64:
        return await m.reply("❌ حداکثر ۶۴ کاراکتر.")
    code = (await state.get_data())["code"]
    await state.clear()
    await db.update_bundle(code, password=m.text.strip())
    await bundle_view(m, code)


@router.callback_query(F.data.startswith("bcap:"))
async def bundle_cap_ask(c: CallbackQuery, state: FSMContext):
    code = c.data[5:]
    await state.set_state(S.bundle_cap)
    await state.update_data(code=code)
    await show(c, "🎯 حداکثر چند <b>کاربر</b> بتوانند این لینک را بگیرند؟ عدد بفرست (0 = نامحدود).\n"
                  "کسی که قبلا گرفته، با دریافت دوباره از ظرفیت کم نمی‌کند.",
               kb([btn("♾ نامحدود", f"bcapx:{code}")], [btn("❌ لغو", f"b:{code}")]))


@router.callback_query(F.data.startswith("bcapx:"))
async def bundle_cap_remove(c: CallbackQuery, state: FSMContext):
    await state.clear()
    code = c.data[6:]
    await db.update_bundle(code, max_downloads=None)
    await bundle_view(c, code)


@router.message(S.bundle_cap, F.text)
async def bundle_cap_set(m: Message, state: FSMContext):
    n = ascii_digits(m.text.strip())
    if not n.isdigit():
        return await m.reply("❌ فقط عدد بفرست.")
    code = (await state.get_data())["code"]
    await state.clear()
    await db.update_bundle(code, max_downloads=int(n) or None)
    await bundle_view(m, code)

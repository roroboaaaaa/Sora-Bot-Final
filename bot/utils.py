import asyncio
import logging
import re
import secrets
from contextlib import suppress
from urllib.parse import quote

from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramRetryAfter
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot import db

log = logging.getLogger(__name__)

BOT_USERNAME = ""  # set at startup
MAX_DELETE_AFTER = 47 * 3600  # bots can't delete messages older than 48h


# ---------- keyboards ----------
def btn(text: str, data: str | None = None, url: str | None = None) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data, url=url)


def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows if r])


async def show(ev: Message | CallbackQuery, text: str, markup=None):
    """Edit the panel message for callbacks, send a new one for messages."""
    if isinstance(ev, CallbackQuery):
        with suppress(TelegramBadRequest):
            await ev.answer()
        try:
            return await ev.message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return
            return await ev.message.answer(text, reply_markup=markup)
    return await ev.answer(text, reply_markup=markup)


# ---------- links ----------
def new_code() -> str:
    return secrets.token_urlsafe(6)


def deep_link(code: str) -> str:
    return f"https://t.me/{BOT_USERNAME}?start={code}"


def share_url(code: str) -> str:
    return f"https://t.me/share/url?url={quote(deep_link(code))}"


# ---------- formatting ----------
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_UNITS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}


def ascii_digits(s: str) -> str:
    return s.translate(_DIGITS)


def parse_duration(s: str) -> int | None:
    m = re.fullmatch(r"(\d+)\s*([smhd]?)", ascii_digits(s.strip().lower()))
    return int(m[1]) * _UNITS[m[2]] if m else None


def fmt_duration(sec: int) -> str:
    if sec <= 0:
        return "بدون حذف"
    parts = []
    for n, name in ((86400, "روز"), (3600, "ساعت"), (60, "دقیقه"), (1, "ثانیه")):
        if sec >= n:
            parts.append(f"{sec // n} {name}")
            sec %= n
    return " و ".join(parts)


def fmt_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def fill(text: str, **kw) -> str:
    # plain replace, not str.format: admin-written texts may contain stray braces
    for k, v in kw.items():
        text = text.replace("{" + k + "}", str(v))
    return text


# ---------- items ----------
# animation before document: animation messages also carry .document
KINDS = ("animation", "video", "photo", "audio", "voice", "video_note", "sticker", "document")


def extract_item(m: Message) -> dict | None:
    for k in KINDS:
        obj = getattr(m, k)
        if obj:
            if k == "photo":
                obj = obj[-1]
            return {"kind": k, "file_id": obj.file_id, "text": m.html_text or None,
                    "file_size": getattr(obj, "file_size", None), "file_name": getattr(obj, "file_name", None)}
    if m.text:
        return {"kind": "text", "file_id": None, "text": m.html_text, "file_size": None, "file_name": None}
    return None


async def retry(fn, *a, **kw):
    for _ in range(3):
        try:
            return await fn(*a, **kw)
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
    return await fn(*a, **kw)


async def send_item(bot: Bot, chat_id: int, it, protect: bool) -> Message:
    kind = it["kind"]
    if kind == "text":
        return await retry(bot.send_message, chat_id, it["text"], protect_content=protect)
    kw = {kind: it["file_id"], "protect_content": protect}
    if kind not in ("sticker", "video_note"):
        kw["caption"] = it["text"]
    return await retry(getattr(bot, f"send_{kind}"), chat_id, **kw)


# ---------- force join ----------
async def missing_channels(bot: Bot, user_id: int) -> list:
    out = []
    for c in await db.get_channels():
        try:
            mem = await bot.get_chat_member(c["chat_id"], user_id)
        except TelegramAPIError as e:
            # bot lost admin rights: don't lock users out, just log it
            log.warning("join check failed for %s: %s", c["chat_id"], e)
            continue
        if mem.status in (ChatMemberStatus.LEFT, ChatMemberStatus.KICKED) or (
                mem.status == ChatMemberStatus.RESTRICTED and not mem.is_member):
            out.append(c)
    return out


def join_kb(channels, code: str) -> InlineKeyboardMarkup:
    rows = [[btn(f"📣 {c['title']}", url=c["link"])] for c in channels]
    rows.append([btn("✅ عضو شدم", f"join:{code}")])
    return kb(*rows)

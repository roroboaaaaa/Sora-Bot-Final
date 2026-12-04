"""Background loop that removes delivered files once their timer runs out."""
import asyncio
import logging
from collections import defaultdict
from contextlib import suppress

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from bot import db
from bot.utils import btn, deep_link, kb

log = logging.getLogger(__name__)


async def tick(bot: Bot):
    rows = await db.due_deletes()
    if not rows:
        return
    by_chat = defaultdict(list)
    for r in rows:
        if r["notice_code"]:
            with suppress(TelegramAPIError):
                await bot.edit_message_text(
                    db.get_setting("deleted_text"), chat_id=r["chat_id"], message_id=r["message_id"],
                    reply_markup=kb([btn("🔄 دریافت دوباره", url=deep_link(r["notice_code"]))]))
        else:
            by_chat[r["chat_id"]].append(r["message_id"])
    for chat_id, mids in by_chat.items():
        for i in range(0, len(mids), 100):
            with suppress(TelegramAPIError):  # user may have deleted them already
                await bot.delete_messages(chat_id, mids[i:i + 100])
    await db.clear_deletes([r["rowid"] for r in rows])


async def run(bot: Bot):
    while True:
        try:
            await tick(bot)
        except Exception:
            log.exception("deleter tick failed")
        await asyncio.sleep(3)

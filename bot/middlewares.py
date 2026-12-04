import time

from aiogram import BaseMiddleware
from aiogram.filters import Filter
from aiogram.types import CallbackQuery

from bot import db

THROTTLE = 0.6  # seconds between two actions of a normal user


class UserMiddleware(BaseMiddleware):
    """Private chats only: registers users, applies ban / maintenance / anti-flood, sets is_admin."""

    def __init__(self):
        # shortcut: in-memory, grows by one float per user; move to Redis if you run several bot processes
        self.last: dict[int, float] = {}

    async def __call__(self, handler, event, data):
        user, chat = data.get("event_from_user"), data.get("event_chat")
        if not user or user.is_bot or (chat and chat.type != "private"):
            return
        banned = await db.touch_user(user)
        admin = db.is_admin(user.id)
        data["is_admin"] = admin
        if not admin:
            key = "banned_text" if banned else "maintenance_text" if db.flag("maintenance") else None
            if key:
                if isinstance(event, CallbackQuery):
                    await event.answer()
                return await data["bot"].send_message(user.id, db.get_setting(key))
            t = time.monotonic()
            if t - self.last.get(user.id, 0) < THROTTLE:
                if isinstance(event, CallbackQuery):
                    await event.answer("⏳ کمی آهسته‌تر…")
                return
            self.last[user.id] = t
        return await handler(event, data)


class IsAdmin(Filter):
    async def __call__(self, event, is_admin: bool = False) -> bool:
        return is_admin

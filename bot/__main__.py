import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from bot import config, db, deleter, utils
from bot.handlers import fallback, user
from bot.handlers.admin import routers as admin_routers
from bot.middlewares import UserMiddleware


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not config.BOT_TOKEN or not config.OWNER_IDS:
        raise SystemExit("BOT_TOKEN and ADMIN_IDS must be set in .env (see .env.example)")

    await db.init()
    bot = Bot(config.BOT_TOKEN,
              session=AiohttpSession(proxy=config.PROXY) if config.PROXY else None,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    utils.BOT_USERNAME = (await bot.me()).username

    dp = Dispatcher(storage=MemoryStorage())
    mw = UserMiddleware()
    dp.message.outer_middleware(mw)
    dp.callback_query.outer_middleware(mw)
    dp.include_routers(user.router, *admin_routers, fallback.router)

    await bot.set_my_commands([BotCommand(command="start", description="شروع")])
    cleaner = asyncio.create_task(deleter.run(bot))
    logging.info("Bot @%s started", utils.BOT_USERNAME)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        cleaner.cancel()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

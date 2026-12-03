import asyncio
import os

from aiogram import Bot, Dispatcher

from db.init_db import close_db, init_db
from handlers.default import router as default_router
from handlers.add_content import router as add_router
from handlers.get_content import router as get_status
from handlers.edit import router as edit
from handlers.stats import router as stats
from dotenv import load_dotenv

load_dotenv()

async def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN не заданий у змінних оточення")

    await init_db()  # до polling: таблиці мають існувати до першого апдейта

    bot = Bot(token)
    dp = Dispatcher()

    dp.include_router(default_router)
    dp.include_router(add_router)
    dp.include_router(get_status)
    dp.include_router(edit)
    dp.include_router(stats)



    try:
        await dp.start_polling(bot)  # сесію закриває сам (close_bot_session=True)
    finally:
        await close_db()  # закриває спільне з'єднання, відкрите в get_db()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
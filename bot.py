import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from config import BOT_TOKEN
from db.engine import init_db
from handlers import start, tasks, categories, shared
from services.scheduler import scheduler_loop


async def main():
    logging.basicConfig(level=logging.INFO)

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()

    dp.include_router(start.router)
    dp.include_router(tasks.router)
    dp.include_router(categories.router)
    dp.include_router(shared.router)

    await init_db()

    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="add", description="Добавить задачу"),
        BotCommand(command="list", description="Список задач"),
        BotCommand(command="categories", description="Категории"),
        BotCommand(command="addcategory", description="Создать категорию"),
        BotCommand(command="deletecategory", description="Удалить категорию"),
        BotCommand(command="sharecategory", description="Поделиться категорией"),
        BotCommand(command="edit", description="Изменить задачу"),
        BotCommand(command="done", description="Отметить выполненной"),
        BotCommand(command="delete", description="Удалить задачу(и)"),
        BotCommand(command="stats", description="Статистика"),
        BotCommand(command="help", description="Помощь"),
    ])

    await bot.delete_webhook(drop_pending_updates=True)

    asyncio.create_task(scheduler_loop(bot))

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
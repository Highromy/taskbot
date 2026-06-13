import asyncio
from datetime import datetime, timedelta

from aiogram import Bot
from sqlalchemy import select

from db.engine import async_session
from db.models import Task
from services.utils import recur_label, desc_label
from handlers.shared import notify_shared_users


async def check_reminders(bot: Bot):
    """Запускается периодически, проверяет задачи и шлёт напоминания."""
    async with async_session() as session:
        result = await session.execute(
            select(Task).where(
                Task.is_done == False,
                Task.next_remind_at != None,
                Task.next_remind_at <= datetime.now(),
            )
        )
        tasks = result.scalars().all()

        for task in tasks:
            text = (
                f"🔔 Напоминание!\n\n"
                f"📌 <b>{task.title}</b> {'⭐' * task.priority}{recur_label(task)}{desc_label(task)}\n"
                f"⏰ Дедлайн: {task.deadline.strftime('%d.%m.%Y %H:%M')}"
            )

            await bot.send_message(
                task.user_id,
                f"{text}\n\nОтметить выполненной: /done {task.id}"
            )
            await notify_shared_users(bot, session, task.category_id, task.user_id, text)

            now = datetime.now()
            remaining = (task.deadline - now).total_seconds()
            next_in = remaining / 2
            min_interval = 60  # не чаще раза в минуту

            if next_in < min_interval:
                task.next_remind_at = None
            else:
                task.current_remind_step = next_in / 3600
                task.next_remind_at = now + timedelta(seconds=next_in)

        await session.commit()


async def scheduler_loop(bot: Bot, interval_seconds: int = 60):
    """Бесконечный цикл проверки напоминаний."""
    while True:
        try:
            await check_reminders(bot)
        except Exception as e:
            print(f"Ошибка в scheduler_loop: {e}")
        await asyncio.sleep(interval_seconds)
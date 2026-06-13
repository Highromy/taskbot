from aiogram import Router, types
from aiogram.filters import Command
from sqlalchemy import select

from db.engine import async_session
from db.models import Category, User, SharedCategory

router = Router()


async def notify_shared_users(bot, session, category_id, exclude_user_id, text):
    if category_id is None:
        return

    result = await session.execute(
        select(SharedCategory).where(SharedCategory.category_id == category_id)
    )
    shared_entries = result.scalars().all()

    # плюс владелец категории
    category = await session.get(Category, category_id)
    recipient_ids = {s.shared_with_user_id for s in shared_entries}
    if category:
        recipient_ids.add(category.user_id)

    recipient_ids.discard(exclude_user_id)

    for uid in recipient_ids:
        try:
            await bot.send_message(uid, text)
        except Exception:
            pass


@router.message(Command("sharecategory"))
async def share_category(message: types.Message):
    parts = message.text.split()
    if len(parts) != 3 or not parts[1].lstrip("#").isdigit() or not parts[2].startswith("@"):
        await message.answer(
            "Использование: /sharecategory номер @username\n"
            "Например: /sharecategory 2 @friend_username"
        )
        return

    category_id = int(parts[1].lstrip("#"))
    username = parts[2].lstrip("@")

    async with async_session() as session:
        category = await session.get(Category, category_id)

        if category is None or category.user_id != message.from_user.id:
            await message.answer("❌ Категория не найдена.")
            return

        result = await session.execute(
            select(User).where(User.username == username)
        )
        target_user = result.scalar_one_or_none()

        if target_user is None:
            await message.answer(
                f"❌ Пользователь @{username} не найден.\n"
                f"Он должен хотя бы раз написать боту /start."
            )
            return

        if target_user.id == message.from_user.id:
            await message.answer("❌ Нельзя поделиться с самим собой.")
            return

        result = await session.execute(
            select(SharedCategory).where(
                SharedCategory.category_id == category_id,
                SharedCategory.shared_with_user_id == target_user.id,
            )
        )
        if result.scalar_one_or_none():
            await message.answer("ℹ️ Уже поделились этой категорией с этим пользователем.")
            return

        shared = SharedCategory(category_id=category_id, shared_with_user_id=target_user.id)
        session.add(shared)
        await session.commit()
        category_name = category.name

    await message.answer(f"🤝 Категория «{category_name}» теперь доступна @{username}")

    try:
        await message.bot.send_message(
            target_user.id,
            f"🤝 @{message.from_user.username} поделился(-ась) с вами категорией «{category_name}»\n\n"
            f"Посмотреть задачи: /list"
        )
    except Exception:
        pass
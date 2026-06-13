from aiogram import Router, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select

from db.engine import async_session
from db.models import Category, Task
from services.utils import color_emoji
from keyboards.inline import categories_keyboard, color_palette_keyboard

router = Router()


class AddCategory(StatesGroup):
    name = State()
    color = State()
    priority = State()


async def send_categories_overview(bot, chat_id, user_id):
    async with async_session() as session:
        result = await session.execute(
            select(Category).where(Category.user_id == user_id)
        )
        categories = result.scalars().all()

        result = await session.execute(
            select(Task.id).where(Task.user_id == user_id, Task.category_id.is_(None))
        )
        has_uncategorized = result.first() is not None

    if not categories and not has_uncategorized:
        await bot.send_message(chat_id, "📁 У вас пока нет категорий.\n\nСоздать: /addcategory")
        return

    text_lines = ["📁 <b>Ваши категории</b>\n", "Нажмите на категорию, чтобы открыть список задач в ней.\n"]
    for c in categories:
            text_lines.append(f"{color_emoji(c.color)} #{c.id} [{'⭐' * c.priority}] {c.name.upper()}")

    text_lines.append("\nСоздать новую: /addcategory")
    text_lines.append("Удалить: /deletecategory номер")
    text_lines.append("Поделиться: /sharecategory номер @username")

    await bot.send_message(
        chat_id,
        "\n".join(text_lines),
        reply_markup=categories_keyboard(categories, has_uncategorized),
    )


@router.message(Command("categories"))
async def list_categories(message: types.Message):
    await send_categories_overview(message.bot, message.chat.id, message.from_user.id)


@router.callback_query(F.data.startswith("cat:"))
async def cb_open_category(callback: types.CallbackQuery):
    from handlers.tasks import send_category_tasks

    value = callback.data.split(":", 1)[1]
    category_id = None if value == "none" else int(value)

    await callback.answer()
    await send_category_tasks(callback.bot, callback.message.chat.id, callback.from_user.id, category_id)


@router.message(Command("addcategory"))
async def add_category_start(message: types.Message, state: FSMContext):
    await state.set_state(AddCategory.name)
    await message.answer("📁 Введите название категории:")


@router.message(AddCategory.name)
async def add_category_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.set_state(AddCategory.color)
    await message.answer(
        "🎨 Выберите цвет категории:",
        reply_markup=color_palette_keyboard(),
    )


@router.callback_query(AddCategory.color, F.data.startswith("setcolor:"))
async def add_category_color(callback: types.CallbackQuery, state: FSMContext):
    value = callback.data.split(":", 1)[1]
    color = None if value == "none" else f"#{value}"

    await state.update_data(color=color)
    await state.set_state(AddCategory.priority)
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer("⭐ Приоритет категории от 1 до 5 (5 — самый высокий):")


@router.message(AddCategory.priority)
async def add_category_priority(message: types.Message, state: FSMContext):
    text = message.text.strip()

    if not text.isdigit() or not (1 <= int(text) <= 5):
        await message.answer("❌ Введите число от 1 до 5.")
        return

    priority = int(text)
    data = await state.get_data()

    async with async_session() as session:
        category = Category(
            user_id=message.from_user.id,
            name=data["name"],
            color=data.get("color"),
            priority=priority,
        )
        session.add(category)
        await session.commit()
        category_id = category.id

    await state.clear()
    await message.answer(f"✅ Категория #{category_id} «{data['name']}» создана!")


@router.message(Command("deletecategory"))
async def delete_category(message: types.Message):
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].lstrip("#").isdigit():
        await message.answer("Использование: /deletecategory номер\nНапример: /deletecategory 2")
        return

    category_id = int(parts[1].lstrip("#"))

    async with async_session() as session:
        category = await session.get(Category, category_id)

        if category is None or category.user_id != message.from_user.id:
            await message.answer("❌ Категория не найдена.")
            return

        # отвязываем задачи от категории
        result = await session.execute(
            select(Task).where(Task.category_id == category_id)
        )
        tasks = result.scalars().all()
        for task in tasks:
            task.category_id = None

        await session.delete(category)
        await session.commit()

    await message.answer(
        f"🗑 Категория «{category.name}» удалена.\n"
        f"Задачи ({len(tasks)}) остались без категории."
    )
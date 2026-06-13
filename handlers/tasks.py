from datetime import datetime, timedelta
from aiogram import Router, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select

from db.engine import async_session
from services.parser import parse_deadline_with_default_time
from services.utils import recur_label, desc_label, task_text, color_emoji
from db.models import Task, Category, SharedCategory, User
from handlers.shared import notify_shared_users
from keyboards.inline import (
    task_keyboard, edit_menu_keyboard, back_to_categories_keyboard, edit_category_keyboard,
)

router = Router()


class AddTask(StatesGroup):
    title = State()
    description = State()
    deadline = State()
    remind_x = State()
    category = State()
    priority = State()
    recurring = State()


class EditTask(StatesGroup):
    waiting_value = State()


EDIT_FIELD_PROMPTS = {
    "title": "📝 Введите новое название:",
    "description": "📄 Введите новое описание (или отправьте `-`, чтобы убрать):",
    "deadline": (
        "⏰ Введите новый дедлайн, например:\n"
        "«завтра в 18:00», «в пятницу в 9:30», «25.06.2026 14:00», «завтра» (время = 12:00)"
    ),
    "remind": "⏳ За сколько часов напоминать? (число, или `-` для авто 24ч → 12ч → 6ч ...)",
}


@router.message(Command("add"))
async def add_task_start(message: types.Message, state: FSMContext):
    await state.set_state(AddTask.title)
    await message.answer("📝 Введите название задачи:")


@router.message(AddTask.title)
async def add_task_title(message: types.Message, state: FSMContext):
    await state.update_data(title=message.text)
    await state.set_state(AddTask.description)
    await message.answer("📄 Введите описание (или отправьте `-`, если без описания):")


@router.message(AddTask.description)
async def add_task_description(message: types.Message, state: FSMContext):
    description = None if message.text.strip() == "-" else message.text
    await state.update_data(description=description)
    await state.set_state(AddTask.deadline)
    await message.answer(
        "⏰ Когда дедлайн?\n"
        "Можно написать естественно, например:\n"
        "«завтра в 18:00», «в пятницу в 9:30», «25.06.2026 14:00», «завтра» (время будет 12:00)"
    )


@router.message(AddTask.deadline)
async def add_task_deadline(message: types.Message, state: FSMContext):
    deadline, has_time = parse_deadline_with_default_time(message.text)

    if deadline is None:
        await message.answer(
            "❌ Не получилось распознать дату. Попробуйте ещё раз, например: "
            "«завтра в 18:00» или «25.06.2026 14:00»"
        )
        return

    if deadline < datetime.now():
        await message.answer("❌ Это время уже прошло, укажите корректное время.")
        return

    await state.update_data(deadline=deadline, has_time=has_time)
    await state.set_state(AddTask.remind_x)
    await message.answer(
        f"✅ Дедлайн: {deadline.strftime('%d.%m.%Y %H:%M')}\n\n"
        "⏳ За сколько часов напоминать о задаче?\n"
        "Введите число (например, 5), или отправьте `-` для автоматических напоминаний "
        "(24ч → 12ч → 6ч → 3ч → 1.5ч ...)"
    )


@router.message(AddTask.remind_x)
async def add_task_remind(message: types.Message, state: FSMContext):
    text = message.text.strip()

    remind_first = None
    if text != "-":
        try:
            remind_first = float(text.replace(",", "."))
            if remind_first <= 0:
                raise ValueError
        except ValueError:
            await message.answer("❌ Введите положительное число или `-`.")
            return

    await state.update_data(remind_first=remind_first)

    async with async_session() as session:
        result = await session.execute(
            select(Category).where(Category.user_id == message.from_user.id)
        )
        categories = result.scalars().all()

    if not categories:
        await state.update_data(category_id=None)
        await state.set_state(AddTask.priority)
        await message.answer("⭐ Приоритет задачи от 1 до 5 (5 — самый высокий):")
        return

    lines = ["📁 Выберите категорию (введите номер) или `-`, если без категории:\n"]
    for c in categories:
        lines.append(f"{color_emoji(c.color)} #{c.id} — {c.name}")

    await state.set_state(AddTask.category)
    await message.answer("\n".join(lines))


@router.message(AddTask.category)
async def add_task_category(message: types.Message, state: FSMContext):
    text = message.text.strip()
    category_id = None

    if text != "-":
        if not text.lstrip("#").isdigit():
            await message.answer("❌ Введите номер категории или `-`.")
            return

        category_id = int(text.lstrip("#"))

        async with async_session() as session:
            category = await session.get(Category, category_id)
            if category is None or category.user_id != message.from_user.id:
                await message.answer("❌ Категория не найдена. Введите номер или `-`.")
                return

    await state.update_data(category_id=category_id)
    await state.set_state(AddTask.priority)
    await message.answer("⭐ Приоритет задачи от 1 до 5 (5 — самый высокий):")


@router.message(AddTask.priority)
async def add_task_priority(message: types.Message, state: FSMContext):
    text = message.text.strip()

    if not text.isdigit() or not (1 <= int(text) <= 5):
        await message.answer("❌ Введите число от 1 до 5.")
        return

    await state.update_data(priority=int(text))
    await state.set_state(AddTask.recurring)
    await message.answer(
        "🔁 Повторять задачу?\n"
        "Введите `daily`, `weekly` или `-`, если не нужно повторять:"
    )


@router.message(AddTask.recurring)
async def add_task_recurring(message: types.Message, state: FSMContext):
    text = message.text.strip().lower()

    if text not in ("daily", "weekly", "-"):
        await message.answer("❌ Введите `daily`, `weekly` или `-`.")
        return

    is_recurring = text != "-"
    recur_interval = text if is_recurring else None

    data = await state.get_data()
    deadline: datetime = data["deadline"]
    remind_first = data.get("remind_first")
    priority = data["priority"]
    has_time = data.get("has_time", True)

    default_step = 24.0 if has_time else 1.0
    first_step = remind_first if remind_first is not None else default_step
    next_remind_at = deadline - timedelta(hours=first_step)

    async with async_session() as session:
        task = Task(
            user_id=message.from_user.id,
            category_id=data.get("category_id"),
            title=data["title"],
            description=data["description"],
            deadline=deadline,
            priority=priority,
            remind_first=remind_first,
            current_remind_step=first_step,
            next_remind_at=next_remind_at,
            is_recurring=is_recurring,
            recur_interval=recur_interval,
        )
        session.add(task)
        await session.commit()
        task_id = task.id

    await state.clear()

    async with async_session() as session:
        await notify_shared_users(
            message.bot, session, data.get("category_id"), message.from_user.id,
            f"➕ @{message.from_user.username} добавил(а) новую задачу в общую категорию:\n\n"
            f"📌 {data['title']}{recur_label(task)}{desc_label(task)}\n"
            f"⏰ Дедлайн: {deadline.strftime('%d.%m.%Y %H:%M')}"
        )

    await message.answer(
        f"✅ Задача #{task_id} добавлена!\n\n"
        f"📌 {data['title']}{recur_label(task)}{desc_label(task)}\n"
        f"⏰ Дедлайн: {deadline.strftime('%d.%m.%Y %H:%M')}\n"
        f"⭐ Приоритет: {priority}\n"
        f"🔔 Первое напоминание: {next_remind_at.strftime('%d.%m.%Y %H:%M')}"
    )


async def send_task_groups(bot, chat_id, user_id):
    """Отправляет задачи пользователя, сгруппированные по категориям, плюс общие задачи."""
    async with async_session() as session:
        result = await session.execute(
            select(Task)
            .where(Task.user_id == user_id, Task.is_done == False)
            .order_by(Task.deadline)
        )
        own_tasks = result.scalars().all()

        result = await session.execute(
            select(SharedCategory).where(SharedCategory.shared_with_user_id == user_id)
        )
        shared_category_ids = [s.category_id for s in result.scalars().all()]

        shared_tasks = []
        if shared_category_ids:
            result = await session.execute(
                select(Task)
                .where(Task.category_id.in_(shared_category_ids), Task.is_done == False)
                .order_by(Task.deadline)
            )
            shared_tasks = result.scalars().all()

        cat_ids = {t.category_id for t in own_tasks if t.category_id} | set(shared_category_ids)
        categories = {}
        if cat_ids:
            result = await session.execute(select(Category).where(Category.id.in_(cat_ids)))
            categories = {c.id: c for c in result.scalars().all()}

        owners = {}
        owner_ids = {t.user_id for t in shared_tasks}
        if owner_ids:
            result = await session.execute(select(User).where(User.id.in_(owner_ids)))
            owners = {u.id: u.username for u in result.scalars().all()}

    if not own_tasks and not shared_tasks:
        await bot.send_message(chat_id, "📭 У вас нет активных задач.")
        return

    own_groups: dict = {}
    for t in own_tasks:
        own_groups.setdefault(t.category_id, []).append(t)

    for cat_id, tasks_in_cat in own_groups.items():
        if cat_id is None:
            header = "📂 <b>БЕЗ КАТЕГОРИИ</b>"
        else:
            c = categories.get(cat_id)
            header = f"{color_emoji(c.color)} <b>{c.name.upper()}</b>" if c else "📁 <b>КАТЕГОРИЯ</b>"
        await bot.send_message(chat_id, f"\n{header}")
        for t in tasks_in_cat:
            await bot.send_message(chat_id, task_text(t), reply_markup=task_keyboard(t.id))

    shared_groups: dict = {}
    for t in shared_tasks:
        shared_groups.setdefault(t.category_id, []).append(t)

    for cat_id, tasks_in_cat in shared_groups.items():
        c = categories.get(cat_id)
        owner_name = owners.get(c.user_id) if c else "неизвестно"
        cat_label = f"{color_emoji(c.color)} {c.name.upper()}" if c else "📁 КАТЕГОРИЯ"
        header = f"🤝 <b>{cat_label}</b> (от @{owner_name})"
        await bot.send_message(chat_id, f"\n{header}")
        for t in tasks_in_cat:
            await bot.send_message(chat_id, task_text(t))


async def send_category_tasks(bot, chat_id, user_id, category_id: int | None):
    """Отправляет задачи пользователя из конкретной категории (или без категории)."""
    async with async_session() as session:
        query = select(Task).where(Task.user_id == user_id, Task.is_done == False)
        if category_id is None:
            query = query.where(Task.category_id.is_(None))
        else:
            query = query.where(Task.category_id == category_id)
        result = await session.execute(query.order_by(Task.deadline))
        tasks = result.scalars().all()

        category = None
        if category_id is not None:
            category = await session.get(Category, category_id)

    if category_id is None:
        header = "📂 <b>БЕЗ КАТЕГОРИИ</b>"
    elif category:
        header = f"{color_emoji(category.color)} <b>{category.name.upper()}</b>"
    else:
        header = "📁 <b>КАТЕГОРИЯ</b>"

    await bot.send_message(chat_id, header)

    if not tasks:
        await bot.send_message(chat_id, "📭 В этой категории нет активных задач.")
    else:
        for t in tasks:
            await bot.send_message(chat_id, task_text(t), reply_markup=task_keyboard(t.id))

    await bot.send_message(chat_id, "—", reply_markup=back_to_categories_keyboard())


@router.message(Command("list"))
async def list_tasks(message: types.Message):
    await send_task_groups(message.bot, message.chat.id, message.from_user.id)


async def perform_done(bot, user_id: int, username: str, task_id: int) -> str | None:
    """Отмечает задачу выполненной. Возвращает текст ответа или None, если не найдена."""
    async with async_session() as session:
        task = await session.get(Task, task_id)

        if task is None or task.user_id != user_id:
            return None

        if task.is_done:
            return "✅ Эта задача уже отмечена выполненной."

        task.is_done = True
        task.completed_at = datetime.now()

        await notify_shared_users(
            bot, session, task.category_id, user_id,
            f"✅ @{username} отметил(а) задачу выполненной:\n\n"
            f"📌 {task.title}{recur_label(task)}{desc_label(task)}"
        )

        next_task_id = None
        if task.is_recurring:
            delta = timedelta(days=1) if task.recur_interval == "daily" else timedelta(weeks=1)
            new_deadline = task.deadline + delta
            first_step = task.remind_first if task.remind_first is not None else 24.0

            new_task = Task(
                user_id=task.user_id,
                category_id=task.category_id,
                title=task.title,
                description=task.description,
                deadline=new_deadline,
                priority=task.priority,
                remind_first=task.remind_first,
                current_remind_step=first_step,
                next_remind_at=new_deadline - timedelta(hours=first_step),
                is_recurring=True,
                recur_interval=task.recur_interval,
            )
            session.add(new_task)
            await session.flush()
            next_task_id = new_task.id

        text = f"🎉 Задача #{task_id} отмечена выполненной!{recur_label(task)}"
        if next_task_id:
            text += f"\n🔁 Создана следующая повторяющаяся задача #{next_task_id}"

        await session.commit()

    return text


@router.message(Command("done"))
async def done_task(message: types.Message):
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Использование: /done номер_задачи\nНапример: /done 5")
        return

    task_id = int(parts[1])
    result = await perform_done(message.bot, message.from_user.id, message.from_user.username, task_id)

    if result is None:
        await message.answer("❌ Задача не найдена.")
        return

    await message.answer(result)


async def perform_delete(bot, user_id: int, username: str, task_id: int) -> str | None:
    """Удаляет задачу навсегда. Возвращает название удалённой задачи или None, если не найдена."""
    async with async_session() as session:
        task = await session.get(Task, task_id)

        if task is None or task.user_id != user_id:
            return None

        title = task.title

        await notify_shared_users(
            bot, session, task.category_id, user_id,
            f"🗑 @{username} удалил(а) задачу:\n\n"
            f"📌 {task.title}{recur_label(task)}{desc_label(task)}"
        )

        await session.delete(task)
        await session.commit()

    return title


@router.message(Command("delete"))
async def delete_task(message: types.Message):
    parts = message.text.split()[1:]
    if not parts or not all(p.isdigit() for p in parts):
        await message.answer(
            "Использование: /delete номер_задачи [номер2 ...]\n"
            "Например: /delete 5 или /delete 1 2 3"
        )
        return

    task_ids = [int(p) for p in parts]
    deleted, not_found = [], []

    for task_id in task_ids:
        title = await perform_delete(message.bot, message.from_user.id, message.from_user.username, task_id)
        if title is None:
            not_found.append(task_id)
        else:
            deleted.append(task_id)

    lines = []
    if deleted:
        lines.append("🗑 Удалено навсегда: " + ", ".join(f"#{i}" for i in deleted))
    if not_found:
        lines.append("❌ Не найдено или не ваше: " + ", ".join(f"#{i}" for i in not_found))

    await message.answer("\n".join(lines))


async def apply_edit_field(task: Task, field: str, value: str) -> str | None:
    """Применяет изменение поля задачи. Возвращает текст ошибки или None при успехе."""
    if field == "title":
        task.title = value

    elif field == "description":
        task.description = None if value == "-" else value

    elif field == "deadline":
        new_deadline, has_time = parse_deadline_with_default_time(value)
        if new_deadline is None:
            return (
                "❌ Не получилось распознать дату. Попробуйте, например: "
                "«завтра в 18:00» или «25.06.2026 14:00»"
            )
        if new_deadline < datetime.now():
            return "❌ Это время уже прошло, укажите корректное время."
        task.deadline = new_deadline
        default_step = 24.0 if has_time else 1.0
        first_step = task.remind_first if task.remind_first is not None else default_step
        task.current_remind_step = first_step
        task.next_remind_at = new_deadline - timedelta(hours=first_step)

    elif field == "priority":
        if not value.isdigit() or not (1 <= int(value) <= 5):
            return "❌ Приоритет должен быть числом от 1 до 5."
        task.priority = int(value)

    elif field == "remind":
        if value == "-":
            task.remind_first = None
        else:
            try:
                remind_first = float(value.replace(",", "."))
                if remind_first <= 0:
                    raise ValueError
            except ValueError:
                return "❌ Введите положительное число или `-`."
            task.remind_first = remind_first

        first_step = task.remind_first if task.remind_first is not None else 24.0
        task.current_remind_step = first_step
        task.next_remind_at = task.deadline - timedelta(hours=first_step)

    elif field == "recurring":
        value_l = value.lower()
        if value_l not in ("daily", "weekly", "-", "none"):
            return "❌ Введите `daily`, `weekly` или `-`."
        task.is_recurring = value_l not in ("-", "none")
        task.recur_interval = value_l if task.is_recurring else None

    return None


@router.message(Command("edit"))
async def edit_task(message: types.Message):
    parts = message.text.split(maxsplit=3)
    valid_fields = {"title", "description", "deadline", "priority", "remind", "recurring"}

    if len(parts) < 3 or not parts[1].isdigit() or parts[2].lower() not in valid_fields:
        await message.answer(
            "Использование: /edit номер поле новое_значение\n\n"
            "Поля:\n"
            "• title — название\n"
            "• description — описание (или -, чтобы убрать)\n"
            "• deadline — дедлайн, например «завтра в 18:00»\n"
            "• priority — приоритет 1-5\n"
            "• remind — напоминание за X часов (или - для авто)\n"
            "• recurring — daily/weekly/-\n\n"
            "Например: /edit 5 priority 4\n\n"
            "Также можно редактировать задачи через /list и кнопку «✏️ Изменить»."
        )
        return

    task_id = int(parts[1])
    field = parts[2].lower()
    value = parts[3].strip() if len(parts) > 3 else ""

    if not value:
        await message.answer("❌ Укажите новое значение.")
        return

    async with async_session() as session:
        task = await session.get(Task, task_id)

        if task is None or task.user_id != message.from_user.id:
            await message.answer("❌ Задача не найдена.")
            return

        error = await apply_edit_field(task, field, value)
        if error:
            await message.answer(error)
            return

        await notify_shared_users(
            message.bot, session, task.category_id, message.from_user.id,
            f"✏️ @{message.from_user.username} изменил(а) задачу:\n\n{task_text(task)}"
        )

        await session.commit()
        reply = f"✏️ Задача обновлена!\n\n{task_text(task)}"

    await message.answer(reply)


async def get_stats_text(user_id: int) -> str:
    now = datetime.now()
    week_ago = now - timedelta(days=7)

    async with async_session() as session:
        result = await session.execute(
            select(Task).where(
                Task.user_id == user_id,
                Task.is_done == True,
                Task.completed_at >= week_ago,
                Task.completed_at <= now,
            )
        )
        done_count = len(result.scalars().all())

        result = await session.execute(
            select(Task).where(
                Task.user_id == user_id,
                Task.is_done == False,
                Task.deadline < now,
            )
        )
        overdue = result.scalars().all()

        result = await session.execute(
            select(Task).where(
                Task.user_id == user_id,
                Task.is_done == False,
            )
        )
        active_count = len(result.scalars().all())

    lines = [
        "📊 <b>Статистика за неделю</b>\n",
        f"✅ Выполнено: {done_count}",
        f"📋 Активных задач: {active_count}",
        f"⏰ Просрочено: {len(overdue)}",
    ]

    if overdue:
        lines.append("\n<b>Просроченные задачи:</b>")
        for t in overdue[:10]:
            lines.append(f"#{t.id} {t.title}{recur_label(t)} (дедлайн: {t.deadline.strftime('%d.%m %H:%M')})")

    return "\n".join(lines)


@router.message(Command("stats"))
async def stats(message: types.Message):
    await message.answer(await get_stats_text(message.from_user.id))


# ---------- Inline-кнопки ----------

@router.callback_query(F.data.startswith("done:"))
async def cb_done(callback: types.CallbackQuery):
    task_id = int(callback.data.split(":")[1])
    result = await perform_done(callback.bot, callback.from_user.id, callback.from_user.username, task_id)

    if result is None:
        await callback.answer("Задача не найдена.", show_alert=True)
        return

    await callback.answer("Готово!")
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(result)


@router.callback_query(F.data.startswith("del:"))
async def cb_delete(callback: types.CallbackQuery):
    task_id = int(callback.data.split(":")[1])
    title = await perform_delete(callback.bot, callback.from_user.id, callback.from_user.username, task_id)

    if title is None:
        await callback.answer("Задача не найдена.", show_alert=True)
        return

    await callback.answer("Удалено")
    await callback.message.edit_text(f"🗑 Удалено навсегда: «{title}»", reply_markup=None)


@router.callback_query(F.data.startswith("editmenu:"))
async def cb_edit_menu(callback: types.CallbackQuery):
    task_id = int(callback.data.split(":")[1])

    async with async_session() as session:
        task = await session.get(Task, task_id)
        if task is None or task.user_id != callback.from_user.id:
            await callback.answer("Задача не найдена.", show_alert=True)
            return

    await callback.answer()
    await callback.message.answer(
        f"✏️ Что изменить в задаче?\n\n{task_text(task)}",
        reply_markup=edit_menu_keyboard(task_id),
    )


@router.callback_query(F.data.startswith("editcancel:"))
async def cb_edit_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer("Отменено")
    await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data.startswith("editf:"))
async def cb_edit_field(callback: types.CallbackQuery, state: FSMContext):
    _, task_id, field = callback.data.split(":")

    async with async_session() as session:
        task = await session.get(Task, int(task_id))
        if task is None or task.user_id != callback.from_user.id:
            await callback.answer("Задача не найдена.", show_alert=True)
            return

    await state.set_state(EditTask.waiting_value)
    await state.update_data(task_id=int(task_id), field=field)

    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(EDIT_FIELD_PROMPTS[field])


@router.callback_query(F.data.startswith("editpri:"))
async def cb_edit_priority(callback: types.CallbackQuery):
    _, task_id, value = callback.data.split(":")
    await _apply_quick_edit(callback, int(task_id), "priority", value)


@router.callback_query(F.data.startswith("editrec:"))
async def cb_edit_recurring(callback: types.CallbackQuery):
    _, task_id, value = callback.data.split(":")
    await _apply_quick_edit(callback, int(task_id), "recurring", value)


async def _apply_quick_edit(callback: types.CallbackQuery, task_id: int, field: str, value: str):
    async with async_session() as session:
        task = await session.get(Task, task_id)
        if task is None or task.user_id != callback.from_user.id:
            await callback.answer("Задача не найдена.", show_alert=True)
            return

        error = await apply_edit_field(task, field, value)
        if error:
            await callback.answer(error, show_alert=True)
            return

        await notify_shared_users(
            callback.bot, session, task.category_id, callback.from_user.id,
            f"✏️ @{callback.from_user.username} изменил(а) задачу:\n\n{task_text(task)}"
        )

        await session.commit()
        reply = f"✏️ Задача обновлена!\n\n{task_text(task)}"

    await callback.answer("Сохранено")
    await callback.message.edit_text(reply, reply_markup=None)


@router.message(EditTask.waiting_value)
async def edit_task_value(message: types.Message, state: FSMContext):
    data = await state.get_data()
    task_id = data["task_id"]
    field = data["field"]
    value = message.text.strip()

    async with async_session() as session:
        task = await session.get(Task, task_id)

        if task is None or task.user_id != message.from_user.id:
            await message.answer("❌ Задача не найдена.")
            await state.clear()
            return

        error = await apply_edit_field(task, field, value)
        if error:
            await message.answer(error)
            return

        await notify_shared_users(
            message.bot, session, task.category_id, message.from_user.id,
            f"✏️ @{message.from_user.username} изменил(а) задачу:\n\n{task_text(task)}"
        )

        await session.commit()
        reply = f"✏️ Задача обновлена!\n\n{task_text(task)}"

    await state.clear()
    await message.answer(reply)


@router.callback_query(F.data.startswith("editcatmenu:"))
async def cb_edit_category_menu(callback: types.CallbackQuery):
    task_id = int(callback.data.split(":")[1])

    async with async_session() as session:
        task = await session.get(Task, task_id)
        if task is None or task.user_id != callback.from_user.id:
            await callback.answer("Задача не найдена.", show_alert=True)
            return

        result = await session.execute(
            select(Category).where(Category.user_id == callback.from_user.id)
        )
        categories = result.scalars().all()

    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        "📁 Выберите категорию для задачи:",
        reply_markup=edit_category_keyboard(task_id, categories, show_uncategorized=True),
    )


@router.callback_query(F.data.startswith("editcat:"))
async def cb_edit_category(callback: types.CallbackQuery):
    _, task_id, value = callback.data.split(":")
    task_id = int(task_id)
    category_id = None if value == "none" else int(value)

    async with async_session() as session:
        task = await session.get(Task, task_id)
        if task is None or task.user_id != callback.from_user.id:
            await callback.answer("Задача не найдена.", show_alert=True)
            return

        if category_id is not None:
            category = await session.get(Category, category_id)
            if category is None or category.user_id != callback.from_user.id:
                await callback.answer("Категория не найдена.", show_alert=True)
                return

        task.category_id = category_id

        await notify_shared_users(
            callback.bot, session, task.category_id, callback.from_user.id,
            f"✏️ @{callback.from_user.username} изменил(а) задачу:\n\n{task_text(task)}"
        )

        await session.commit()
        reply = f"✏️ Задача обновлена!\n\n{task_text(task)}"

    await callback.answer("Сохранено")
    await callback.message.edit_text(reply, reply_markup=None)


@router.callback_query(F.data == "cats")
async def cb_back_to_categories(callback: types.CallbackQuery):
    from handlers.categories import send_categories_overview

    await callback.answer()
    await send_categories_overview(callback.bot, callback.message.chat.id, callback.from_user.id)

from aiogram import Router, types, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from sqlalchemy import delete, select

from db.engine import async_session
from db.models import User, Task, Category, SharedCategory
from keyboards.inline import main_menu_keyboard, reset_confirm_keyboard

router = Router()


HELP_TEXT = (
    "📖 <b>Как пользоваться ботом</b>\n\n"

    "<b>Добавление задачи</b> — /add\n"
    "Бот спросит название, описание, дедлайн (можно естественно: "
    "«завтра в 18:00», «в пятницу в 9:30», или просто «завтра» — время "
    "поставится на 12:00), время напоминания, категорию, приоритет и повтор.\n\n"

    "<b>🔔 Как работают напоминания</b>\n"
    "Если указал X часов — напомнит за X до дедлайна, потом за X/2, "
    "X/4 и так далее, пока не отметишь выполненной.\n"
    "Если не указал (отправил «-») — по умолчанию: 24ч → 12ч → 6ч → "
    "3ч → 1.5ч и т.д. (а если дедлайн без времени — 1ч → 30мин → 15мин и т.д.)\n\n"

    "<b>🔁 Повторяющиеся задачи</b>\n"
    "При создании можно указать `daily` или `weekly`. После /done "
    "бот автоматически создаст следующую задачу со сдвинутым дедлайном.\n\n"

    "<b>📋 Просмотр и управление</b>\n"
    "/list — задачи по категориям, под каждой — кнопки "
    "✅ Готово / ✏️ Изменить / 🗑 Удалить\n"
    "/done номер — отметить выполненной (если повторяющаяся — создаст следующую)\n"
    "/delete номер [номер2 ...] — удалить одну или несколько задач навсегда "
    "(без создания повтора)\n"
    "Например: /delete 5 или /delete 1 2 3\n\n"

    "<b>✏️ Редактирование задачи</b>\n"
    "Проще всего — кнопка «✏️ Изменить» под задачей в /list или /categories. "
    "Там же можно переместить задачу в другую категорию.\n"
    "Также можно командой: /edit номер поле значение\n"
    "Поля: title, description, deadline, priority, remind, recurring\n"
    "Например: /edit 5 priority 4\n"
    "/edit 5 deadline завтра в 18:00\n"
    "/edit 5 description - (убрать описание)\n\n"

    "<b>📁 Категории</b>\n"
    "/categories — список категорий с кнопками: нажмите на категорию, "
    "чтобы открыть её как папку со своими задачами и кнопками управления\n"
    "/addcategory — создать категорию (название, цвет из палитры, приоритет)\n"
    "/deletecategory номер — удалить категорию (задачи останутся без категории)\n"
    "/sharecategory номер @username — открыть доступ другому пользователю\n\n"

    "<b>🤝 Общие задачи</b>\n"
    "Если категория расшарена, пользователю приходят уведомления о новых, "
    "выполненных, изменённых и удалённых задачах в ней, а также напоминания.\n\n"

    "<b>📊 Прочее</b>\n"
    "/stats — статистика за неделю\n"
    "/start — главное меню"
)


@router.message(CommandStart())
async def cmd_start(message: types.Message):
    async with async_session() as session:
        user = await session.get(User, message.from_user.id)
        if user is None:
            user = User(
                id=message.from_user.id,
                username=message.from_user.username,
            )
            session.add(user)
            await session.commit()

    await message.answer(
        "👋 Привет! Я бот для управления задачами.\n\n"
        "Выберите действие в меню ниже или используйте команды (кнопка «Menu»).",
        reply_markup=main_menu_keyboard(),
    )


@router.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(HELP_TEXT)


@router.callback_query(F.data == "menu:help")
async def cb_menu_help(callback: types.CallbackQuery):
    await callback.answer()
    await callback.message.answer(HELP_TEXT)


@router.callback_query(F.data == "menu:list")
async def cb_menu_list(callback: types.CallbackQuery):
    from handlers.tasks import send_task_groups

    await callback.answer()
    await send_task_groups(callback.bot, callback.message.chat.id, callback.from_user.id)


@router.callback_query(F.data == "menu:categories")
async def cb_menu_categories(callback: types.CallbackQuery):
    from handlers.categories import send_categories_overview

    await callback.answer()
    await send_categories_overview(callback.bot, callback.message.chat.id, callback.from_user.id)


@router.callback_query(F.data == "menu:stats")
async def cb_menu_stats(callback: types.CallbackQuery):
    from handlers.tasks import get_stats_text

    await callback.answer()
    await callback.message.answer(await get_stats_text(callback.from_user.id))


@router.callback_query(F.data == "menu:add")
async def cb_menu_add(callback: types.CallbackQuery, state: FSMContext):
    from handlers.tasks import AddTask

    await state.set_state(AddTask.title)
    await callback.answer()
    await callback.message.answer("📝 Введите название задачи:")


@router.callback_query(F.data == "menu:addcategory")
async def cb_menu_addcategory(callback: types.CallbackQuery, state: FSMContext):
    from handlers.categories import AddCategory

    await state.set_state(AddCategory.name)
    await callback.answer()
    await callback.message.answer("📁 Введите название категории:")


@router.callback_query(F.data == "menu:reset")
async def cb_menu_reset(callback: types.CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        "⚠️ Это удалит ВСЕ ваши задачи, категории и статистику без возможности восстановления.\n\n"
        "Сам чат с ботом останется. Продолжить?",
        reply_markup=reset_confirm_keyboard(),
    )


@router.callback_query(F.data == "reset:cancel")
async def cb_reset_cancel(callback: types.CallbackQuery):
    await callback.answer("Отменено")
    await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data == "reset:confirm")
async def cb_reset_confirm(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id

    async with async_session() as session:
        result = await session.execute(
            select(Category.id).where(Category.user_id == user_id)
        )
        own_category_ids = [c for c in result.scalars().all()]

        if own_category_ids:
            await session.execute(
                delete(SharedCategory).where(SharedCategory.category_id.in_(own_category_ids))
            )

        await session.execute(
            delete(SharedCategory).where(SharedCategory.shared_with_user_id == user_id)
        )

        await session.execute(delete(Task).where(Task.user_id == user_id))
        await session.execute(delete(Category).where(Category.user_id == user_id))

        await session.commit()

    await state.clear()
    await callback.answer("Готово")
    await callback.message.edit_text("🧹 Все ваши задачи, категории и статистика удалены.", reply_markup=None)

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from services.utils import color_emoji, COLOR_PALETTE


def main_menu_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Добавить задачу", callback_data="menu:add")
    builder.button(text="📋 Список задач", callback_data="menu:list")
    builder.button(text="📁 Категории", callback_data="menu:categories")
    builder.button(text="🗂 Создать категорию", callback_data="menu:addcategory")
    builder.button(text="📊 Статистика", callback_data="menu:stats")
    builder.button(text="📖 Помощь", callback_data="menu:help")
    builder.button(text="🧹 Сбросить мои данные", callback_data="menu:reset")
    builder.adjust(1)
    return builder.as_markup()


def reset_confirm_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="⚠️ Да, удалить всё", callback_data="reset:confirm")
    builder.button(text="❌ Отмена", callback_data="reset:cancel")
    builder.adjust(1)
    return builder.as_markup()


def color_palette_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for emoji, hex_color in COLOR_PALETTE:
        builder.button(text=emoji, callback_data=f"setcolor:{hex_color}")
    builder.button(text="⬜ Без цвета", callback_data="setcolor:none")
    builder.adjust(3)
    return builder.as_markup()


def task_keyboard(task_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Готово", callback_data=f"done:{task_id}")
    builder.button(text="✏️ Изменить", callback_data=f"editmenu:{task_id}")
    builder.button(text="🗑 Удалить", callback_data=f"del:{task_id}")
    builder.adjust(3)
    return builder.as_markup()


def edit_menu_keyboard(task_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Название", callback_data=f"editf:{task_id}:title")
    builder.button(text="📄 Описание", callback_data=f"editf:{task_id}:description")
    builder.button(text="⏰ Дедлайн", callback_data=f"editf:{task_id}:deadline")
    builder.button(text="⏳ Напоминание", callback_data=f"editf:{task_id}:remind")
    builder.button(text="📁 Категория", callback_data=f"editcatmenu:{task_id}")
    builder.adjust(2)

    for n in range(1, 6):
        builder.button(text=f"⭐{n}", callback_data=f"editpri:{task_id}:{n}")
    builder.adjust(2, 2, 1, 5)

    builder.row(
        InlineKeyboardButton(text="🔁 Ежедневно", callback_data=f"editrec:{task_id}:daily"),
        InlineKeyboardButton(text="🔁 Еженедельно", callback_data=f"editrec:{task_id}:weekly"),
    )
    builder.row(
        InlineKeyboardButton(text="🚫 Без повтора", callback_data=f"editrec:{task_id}:none"),
    )
    builder.row(
        InlineKeyboardButton(text="❌ Отмена", callback_data=f"editcancel:{task_id}"),
    )
    return builder.as_markup()


def edit_category_keyboard(task_id: int, categories, show_uncategorized: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for c in categories:
        builder.button(text=f"{color_emoji(c.color)} {c.name}", callback_data=f"editcat:{task_id}:{c.id}")
    if show_uncategorized:
        builder.button(text="📂 Без категории", callback_data=f"editcat:{task_id}:none")
    builder.adjust(1)
    builder.row(InlineKeyboardButton(text="❌ Отмена", callback_data=f"editcancel:{task_id}"))
    return builder.as_markup()


def cancel_edit_keyboard(task_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data=f"editcancel:{task_id}")
    return builder.as_markup()


def categories_keyboard(categories, show_uncategorized: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for c in categories:
        builder.button(text=f"{color_emoji(c.color)} {c.name}", callback_data=f"cat:{c.id}")
    if show_uncategorized:
        builder.button(text="📂 Без категории", callback_data="cat:none")
    builder.adjust(1)
    return builder.as_markup()


def back_to_categories_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ К категориям", callback_data="cats")
    return builder.as_markup()

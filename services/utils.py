def task_text(task, owner_name: str | None = None) -> str:
    owner_part = f" (от @{owner_name})" if owner_name else ""
    return (
        f"#{task.id} <b>{task.title}</b> {'⭐' * task.priority}{recur_label(task)}{owner_part}"
        f"{desc_label(task)}\n"
        f"⏰ {task.deadline.strftime('%d.%m.%Y %H:%M')}"
    )


def recur_label(task) -> str:
    if not task.is_recurring:
        return ""
    return " 🔁 (ежедневно)" if task.recur_interval == "daily" else " 🔁 (еженедельно)"


def desc_label(task) -> str:
    if not task.description:
        return ""
    return f"\n📄 {task.description}"


_EMOJI_COLORS = {
    "🔴": (255, 0, 0),
    "🟠": (255, 165, 0),
    "🟡": (255, 255, 0),
    "🟢": (0, 128, 0),
    "🔵": (0, 0, 255),
    "🟣": (128, 0, 128),
    "🟤": (139, 69, 19),
    "⚫": (0, 0, 0),
    "⚪": (255, 255, 255),
}


COLOR_PALETTE = [
    ("🔴", "E74C3C"),
    ("🟠", "E67E22"),
    ("🟡", "F1C40F"),
    ("🟢", "2ECC71"),
    ("🔵", "3498DB"),
    ("🟣", "9B59B6"),
    ("🟤", "795548"),
    ("⚫", "000000"),
    ("⚪", "FFFFFF"),
]


def color_emoji(hex_color: str | None) -> str:
    """Подбирает цветной квадратик-эмодзи, ближайший к заданному HEX-цвету."""
    if not hex_color:
        return "⬜"

    hex_color = hex_color.lstrip("#")
    try:
        r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
    except ValueError:
        return "⬜"

    best_emoji, best_dist = "⬜", None
    for emoji, (er, eg, eb) in _EMOJI_COLORS.items():
        dist = (r - er) ** 2 + (g - eg) ** 2 + (b - eb) ** 2
        if best_dist is None or dist < best_dist:
            best_emoji, best_dist = emoji, dist

    return best_emoji

import re
from datetime import datetime
import dateparser

_TIME_RE = re.compile(
    r"\d{1,2}:\d{2}|"
    r"\bв\s*\d{1,2}\s*час|"
    r"\bутра\b|\bвечера\b|\bдня\b|\bночи\b|\bполдень\b|\bполночь\b",
    re.IGNORECASE,
)


def parse_deadline(text: str) -> datetime | None:
    result = dateparser.parse(
        text,
        languages=["ru"],
        settings={
            "PREFER_DATES_FROM": "future",
            "RELATIVE_BASE": datetime.now(),
        },
    )
    return result


def has_time_component(text: str) -> bool:
    """Проверяет, указал ли пользователь время, а не только дату."""
    return bool(_TIME_RE.search(text))


def parse_deadline_with_default_time(text: str) -> tuple[datetime | None, bool]:
    """Парсит дедлайн. Если время не указано — ставит 12:00.
    Возвращает (дедлайн, указано_ли_время)."""
    result = parse_deadline(text)
    if result is None:
        return None, False

    has_time = has_time_component(text)
    if not has_time:
        result = result.replace(hour=12, minute=0, second=0, microsecond=0)

    return result, has_time
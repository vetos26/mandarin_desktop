"""Мелкие помощники: даты, телефоны, обрезка текста."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

MONTHS_GENITIVE = (
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)

WEEKDAYS_SHORT = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")


# --------------------------------------------------------------------------
# Даты и время
# --------------------------------------------------------------------------
def parse_iso(value: Any) -> datetime | None:
    """RFC 3339 → локальное время; None, если строки нет или она битая."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone()


def _day_start(moment: datetime) -> datetime:
    return moment.replace(hour=0, minute=0, second=0, microsecond=0)


def human_time(moment: datetime | None) -> str:
    return moment.strftime("%H:%M") if moment else ""


def day_label(moment: datetime | None) -> str:
    if moment is None:
        return ""
    today = _day_start(datetime.now().astimezone())
    day = _day_start(moment)
    delta = (today - day).days
    if delta == 0:
        return "Сегодня"
    if delta == 1:
        return "Вчера"
    if 1 < delta < 7:
        return WEEKDAYS_SHORT[day.weekday()]
    if day.year == today.year:
        return f"{day.day} {MONTHS_GENITIVE[day.month - 1]}"
    return day.strftime("%d.%m.%Y")


def conversation_time(moment: datetime | None) -> str:
    """Время в списке чатов: сегодня — часы, на этой неделе — день, дальше — дата."""
    if moment is None:
        return ""
    today = _day_start(datetime.now().astimezone())
    day = _day_start(moment)
    delta = (today - day).days
    if delta <= 0:
        return moment.strftime("%H:%M")
    if delta == 1:
        return "Вчера"
    if delta < 7:
        return WEEKDAYS_SHORT[day.weekday()]
    if day.year == today.year:
        return moment.strftime("%d.%m")
    return moment.strftime("%d.%m.%y")


def last_seen_text(moment: datetime | None) -> str:
    if moment is None:
        return "не в сети"
    today = _day_start(datetime.now().astimezone())
    day = _day_start(moment)
    delta = (today - day).days
    if delta == 0:
        return f"был(а) в {moment.strftime('%H:%M')}"
    if delta == 1:
        return f"был(а) вчера в {moment.strftime('%H:%M')}"
    if delta < 7:
        weekday = WEEKDAYS_SHORT[moment.weekday()].lower()
        return f"был(а) {weekday} в {moment.strftime('%H:%M')}"
    return f"был(а) {moment.day} {MONTHS_GENITIVE[moment.month - 1]}"


# --------------------------------------------------------------------------
# Телефоны
# --------------------------------------------------------------------------
def digits_only(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def normalize_phone(raw: str, default_country: str = "7") -> str:
    """Приводит ввод к E.164. Пустая строка, если номер не похож на телефон."""
    digits = digits_only(raw)
    if not digits:
        return ""
    if len(digits) == 11 and digits[0] in ("7", "8"):
        digits = default_country + digits[1:] if digits[0] == "8" else digits
    elif len(digits) == 10 and default_country == "7":
        digits = default_country + digits
    if not (8 <= len(digits) <= 15):
        return ""
    return "+" + digits


def format_phone_input(raw: str) -> str:
    """Форматирует ввод как +7 916 123-45-67, не мешая стирать символы."""
    digits = digits_only(raw)
    if not digits:
        return ""
    if digits[0] not in ("7", "8") and len(digits) <= 10:
        digits = "7" + digits
    if digits[0] == "8":
        digits = "7" + digits[1:]
    if len(digits) > 11:
        digits = digits[:11]
    parts = ["+" + digits[0]]
    if len(digits) > 1:
        parts.append(" " + digits[1:4])
    if len(digits) > 4:
        parts.append(" " + digits[4:7])
    if len(digits) > 7:
        parts.append("-" + digits[7:9])
    if len(digits) > 9:
        parts.append("-" + digits[9:11])
    return "".join(parts)


def phone_is_valid(normalized: str) -> bool:
    return bool(normalized) and 8 <= len(digits_only(normalized)) <= 15


# --------------------------------------------------------------------------
# Прочее
# --------------------------------------------------------------------------
def initials(title: str, fallback: str = "?") -> str:
    title = (title or "").strip()
    if not title:
        return fallback
    words = [word for word in re.split(r"\s+", title) if word]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    if title.startswith("+"):
        tail = digits_only(title)[-2:]
        return ("+" + tail) if tail else fallback
    return title[0].upper()


def elide(text: str, limit: int = 60) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def preview_text(message: Any, own_user_id: int | None = None) -> str:
    """Короткое описание сообщения для списка чатов."""
    if message is None:
        return ""
    kind = getattr(message, "kind", "text")
    if getattr(message, "deleted", False):
        return "Сообщение удалено"
    if kind == "file":
        payload = getattr(message, "payload", {}) or {}
        if payload.get("voice"):
            return "Голосовое сообщение"
        return payload.get("name") or "Файл"
    if kind == "transfer":
        return "Файл передан напрямую"
    if kind == "call":
        return "Звонок"
    text = getattr(message, "text", "") or ""
    return elide(text, 80)


def plural_ru(count: int, one: str, few: str, many: str) -> str:
    count = abs(int(count))
    if count % 10 == 1 and count % 100 != 11:
        return one
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return few
    return many


def relative_seconds(seconds: int) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} с"
    minutes = seconds // 60
    return f"{minutes} мин"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def days_ago(days: int) -> datetime:
    return now_utc() - timedelta(days=days)

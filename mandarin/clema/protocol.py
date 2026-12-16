"""Конверт, клиентские метаданные и тексты ошибок протокола CLEMA 2.0.

Спецификация: https://mandarin.im/docs/clema/
"""

from __future__ import annotations

import platform as _platform
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from mandarin import APP_NAME, CLIENT_BUILD, __version__

PROTOCOL_VERSION = "2.0.0"
LINK_BASE = "https://mandarin.im"
DEFAULT_SERVER_URL = "wss://mandarin.im/ws"

# Типы, которые клиент действительно обрабатывает. Отправляются в connection.hello.
REQUEST_TYPES: tuple[str, ...] = (
    "connection.ping",
    "connection.close",
    "auth.code",
    "code.get",
    "auth.phone",
    "auth.qr",
    "auth.token",
    "auth.refresh",
    "auth.logout",
    "account.get",
    "session.list",
    "activity.set",
    "conversation.list",
    "conversation.get",
    "conversation.search",
    "message.list",
    "message.send",
    "message.edit",
    "message.delete",
    "message.react",
    "message.search",
    "read.set",
    "delivery.set",
    "typing.set",
    "presence.get",
    "presence.set",
    "profile.get",
    "contact.list",
    "user.search",
    "pin.list",
)

EVENT_TYPES: tuple[str, ...] = (
    "connection.pong",
    "connection.closing",
    "code.updated",
    "qr.accepted",
    "session.revoked",
    "message.created",
    "message.edited",
    "message.deleted",
    "message.cleared",
    "message.reacted",
    "read.updated",
    "read.reached",
    "conversation.created",
    "conversation.updated",
    "conversation.deleted",
    "typing.changed",
    "presence.online",
    "presence.offline",
    "presence.updated",
    "presence.self",
    "profile.updated",
    "contact.added",
    "contact.deleted",
    "contact.requested",
    "file.updated",
    "announcement.updated",
    "announcement.removed",
)

HELLO_TYPES: tuple[str, ...] = REQUEST_TYPES + EVENT_TYPES


# --------------------------------------------------------------------------
# Конверт
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Frame:
    """Разобранный кадр протокола: ответ на запрос или событие."""

    raw: dict[str, Any] = field(default_factory=dict)
    id: str | None = None
    type: str = ""
    ok: bool | None = None
    data: dict[str, Any] = field(default_factory=dict)
    error: dict[str, Any] | None = None
    seq: str | None = None
    conversation_id: str | None = None

    @classmethod
    def parse(cls, payload: Any) -> Frame:
        if not isinstance(payload, dict):
            raise TypeError("Кадр протокола должен быть JSON-объектом")
        raw_type = payload.get("type")
        if not isinstance(raw_type, str) or not raw_type:
            raise ValueError("В кадре нет поля type")
        data = payload.get("data")
        error = payload.get("error")
        return cls(
            raw=payload,
            id=str(payload["id"]) if payload.get("id") is not None else None,
            type=raw_type,
            ok=payload.get("ok") if isinstance(payload.get("ok"), bool) else None,
            data=data if isinstance(data, dict) else {},
            error=error if isinstance(error, dict) else None,
            seq=str(payload["seq"]) if payload.get("seq") is not None else None,
            conversation_id=(
                str(payload["conversation_id"])
                if payload.get("conversation_id") is not None
                else None
            ),
        )

    @property
    def is_response(self) -> bool:
        return self.ok is not None

    @property
    def error_code(self) -> str:
        return str((self.error or {}).get("code") or "")

    @property
    def error_message(self) -> str:
        return str((self.error or {}).get("message") or "")

    def describe_error(self) -> str:
        return describe_error(self.error)


class CLEMAError(Exception):
    """Ошибка протокола с машинным кодом и человеческим текстом."""

    def __init__(
        self, code: str, message: str = "", *, raw: dict[str, Any] | None = None
    ):
        self.code = code or "internal_error"
        self.message = message
        self.raw = raw or {}
        super().__init__(f"{self.code}: {self.message}" if self.message else self.code)


# --------------------------------------------------------------------------
# Клиентские метаданные
# --------------------------------------------------------------------------
def client_platform() -> str:
    """Платформа из списка протокола (Android, iOS, macOS, Windows, Web).

    Для Linux и прочих систем отправляем Web: так сервер знает, кому слать
    объявления и обновления, а неизвестная строка не попала бы ни в одну группу.
    """
    if sys.platform.startswith("win"):
        return "Windows"
    if sys.platform == "darwin":
        return "macOS"
    return "Web"


def device_name() -> str:
    host = _platform.node().strip()
    return (host or "Desktop")[:80]


def client_info(language: str = "ru-RU") -> dict[str, Any]:
    return {
        "device_name": device_name(),
        "platform": client_platform(),
        "name": APP_NAME,
        "version": __version__,
        "build": CLIENT_BUILD,
        "language": language,
    }


# --------------------------------------------------------------------------
# Построение запросов
# --------------------------------------------------------------------------
def new_request_id() -> str:
    return "r" + uuid.uuid4().hex[:12]


def new_operation_id() -> str:
    return str(uuid.uuid4())


def request(
    type_: str, data: dict[str, Any] | None = None, request_id: str | None = None
) -> dict[str, Any]:
    message: dict[str, Any] = {"id": request_id or new_request_id(), "type": type_}
    if data is not None:
        message["data"] = data
    return message


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------
# Человеческие тексты ошибок
# --------------------------------------------------------------------------
ERROR_TEXT: dict[str, str] = {
    "timeout": "Сервер не ответил. Проверьте соединение и повторите.",
    "offline": "Нет соединения с сервером.",
    "network": "Сетевая ошибка. Проверьте интернет.",
    "internal_error": "Внутренняя ошибка сервера. Попробуйте позже.",
    "invalid_format": "Некорректные данные запроса.",
    "invalid_state": "Действие сейчас недоступно.",
    "invalid_code": "Неверный код. Проверьте цифры и попробуйте снова.",
    "verification_expired": "Код истёк. Запросите новый.",
    "delivery_failed": "Не удалось отправить код. Попробуйте другой способ.",
    "not_supported": "Способ отправки кода недоступен для этого номера.",
    "invalid_phone": "Номер телефона указан неверно.",
    "rate_limited": "Слишком много попыток. Подождите немного.",
    "too_many_requests": "Слишком много запросов. Подождите немного.",
    "invalid_token": "Сессия истекла. Войдите снова.",
    "not_authorized": "Недостаточно прав для этого действия.",
    "not_found": "Не найдено.",
    "user_not_found": "Пользователь не найден.",
    "conflict": "Конфликт данных. Обновите и повторите.",
    "blocked": "Пользователь заблокирован.",
    "privacy": "Настройки приватности не позволяют это действие.",
    "slow_mode": "Включён медленный режим. Подождите.",
    "client_outdated": "Версия клиента больше не поддерживается.",
    "file_too_large": "Файл слишком большой.",
    "session_expired": "Сессия истекла. Войдите снова.",
}


def describe_error(error: dict[str, Any] | None) -> str:
    """Текст ошибки для интерфейса: сначала наш словарь, потом ответ сервера."""
    if not error:
        return "Неизвестная ошибка."
    code = str(error.get("code") or "").strip()
    if code in ERROR_TEXT:
        return ERROR_TEXT[code]
    message = str(error.get("message") or "").strip()
    if message:
        return message
    if code:
        return f"Ошибка: {code}"
    return "Неизвестная ошибка."


CLOSING_TEXT: dict[str, str] = {
    "timeout": "Сервер закрыл соединение из-за неактивности.",
    "maintenance": "Сервис на техническом обслуживании.",
    "restart": "Сервер перезапускается.",
    "client_outdated": "Версия клиента больше не поддерживается.",
}


def describe_closing(reason: str, message: str = "") -> str:
    text = CLOSING_TEXT.get(reason)
    if text:
        return text
    if message:
        return message
    return "Соединение закрыто сервером."

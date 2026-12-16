"""Модели данных CLEMA: беседа и сообщение.

Модели не зависят от Qt и легко тестируются: это тонкая обёртка над JSON
сервера с удобными свойствами для интерфейса.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from mandarin.utils import elide, initials, parse_iso


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


# --------------------------------------------------------------------------
# Сообщение
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Message:
    msg_id: str
    conversation_id: str
    sender_id: int
    kind: str
    payload: dict[str, Any]
    time: datetime | None
    revision: int
    reactions: list[dict[str, Any]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Message:
        payload = data.get("payload")
        reactions = data.get("reactions")
        return cls(
            msg_id=_as_str(data.get("msg_id")),
            conversation_id=_as_str(data.get("conversation_id")),
            sender_id=_as_int(data.get("from")),
            kind=_as_str(data.get("kind"), "text"),
            payload=payload if isinstance(payload, dict) else {},
            time=parse_iso(data.get("time")),
            revision=_as_int(data.get("revision"), 1),
            reactions=list(reactions) if isinstance(reactions, list) else [],
            raw=dict(data),
        )

    @property
    def text(self) -> str:
        return _as_str(self.payload.get("text"))

    @property
    def deleted(self) -> bool:
        return self.raw.get("deleted") is True or self.payload.get("deleted") is True

    @property
    def forwarded(self) -> bool:
        return bool(self.raw.get("forwarded_from"))

    @property
    def as_conversation(self) -> bool:
        return bool(self.raw.get("as_conversation"))

    @property
    def is_file(self) -> bool:
        return self.kind == "file"

    @property
    def is_voice(self) -> bool:
        return self.kind == "file" and bool(self.payload.get("voice"))

    @property
    def is_system(self) -> bool:
        return self.kind in ("transfer", "call")

    @property
    def file_name(self) -> str:
        return _as_str(self.payload.get("name"))

    @property
    def file_size(self) -> int:
        return _as_int(self.payload.get("size"))

    @property
    def media_kind(self) -> str:
        media = self.payload.get("media")
        if isinstance(media, dict):
            return _as_str(media.get("kind"))
        return ""

    @property
    def preview(self) -> str:
        if self.deleted:
            return "Сообщение удалено"
        if self.is_voice:
            return "Голосовое сообщение"
        if self.is_file:
            return elide(self.file_name or "Файл", 70)
        if self.kind == "transfer":
            return "Файл передан напрямую"
        if self.kind == "call":
            return "Звонок"
        return elide(self.text, 90)

    def reaction_total(self) -> int:
        return sum(len(_as_int_list(item.get("user_ids"))) for item in self.reactions)

    def sort_key(self) -> tuple[int, str]:
        return (_as_int(self.msg_id), self.msg_id)


def _as_int_list(value: Any) -> list[int]:
    if not isinstance(value, list):
        return []
    return [_as_int(item) for item in value]


# --------------------------------------------------------------------------
# Беседа
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Conversation:
    conversation_id: str
    kind: str
    seq: str
    shared: dict[str, Any]
    membership: dict[str, Any]
    read: dict[str, Any]
    personal: dict[str, Any]
    raw: dict[str, Any] = field(default_factory=dict)
    last_message: Message | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Conversation:
        last = data.get("last_message") or data.get("last")
        return cls(
            conversation_id=_as_str(data.get("conversation_id")),
            kind=_as_str(data.get("kind"), "direct"),
            seq=_as_str(data.get("seq"), "0"),
            shared=dict(data.get("shared") or {}),
            membership=dict(data.get("membership") or {}),
            read=dict(data.get("read") or {}),
            personal=dict(data.get("personal") or {}),
            raw=dict(data),
            last_message=Message.from_dict(last) if isinstance(last, dict) else None,
        )

    # ------------------------------ Заголовок ------------------------------
    @property
    def title(self) -> str:
        title = _as_str(self.shared.get("title")).strip()
        if title:
            return title
        peer = self.peer_id
        if peer:
            return f"+{peer}" if self.is_direct else str(peer)
        return "Без названия"

    @property
    def avatar_hash(self) -> str:
        return _as_str(self.shared.get("avatar_hash"))

    @property
    def initials(self) -> str:
        if self.is_channel:
            return "#"
        return initials(self.title)

    @property
    def description(self) -> str:
        return _as_str(self.shared.get("description"))

    @property
    def member_count(self) -> int:
        return _as_int(self.shared.get("member_count"))

    # ------------------------------- Типы ----------------------------------
    @property
    def is_direct(self) -> bool:
        return self.kind == "direct"

    @property
    def is_group(self) -> bool:
        return self.kind == "group"

    @property
    def is_channel(self) -> bool:
        return self.kind == "channel"

    @property
    def kind_label(self) -> str:
        return {"direct": "Личный чат", "group": "Группа", "channel": "Канал"}.get(
            self.kind, "Чат"
        )

    @property
    def peer_id(self) -> int:
        return _as_int(self.shared.get("peer_id"))

    @property
    def peer_bot(self) -> bool:
        return bool(self.shared.get("peer_bot"))

    @property
    def peer_official(self) -> bool:
        return bool(self.shared.get("peer_official"))

    @property
    def peer_deleted(self) -> bool:
        return bool(self.shared.get("peer_deleted"))

    @property
    def is_saved_messages(self) -> bool:
        return self.is_direct and self.peer_id != 0

    # --------------------------- Права и статусы ---------------------------
    @property
    def role(self) -> str:
        return _as_str(self.membership.get("role"), "member")

    @property
    def capabilities(self) -> set[str]:
        caps = self.membership.get("capabilities")
        return set(caps) if isinstance(caps, list) else set()

    @property
    def can_send(self) -> bool:
        if self.peer_deleted:
            return False
        return "message.send" in self.capabilities

    @property
    def can_write_here(self) -> bool:
        """Можно ли писать с учётом роли в канале."""
        if not self.can_send:
            return False
        return not (self.is_channel and self.role not in ("owner", "admin", "editor"))

    # ----------------------------- Прочитано -------------------------------
    @property
    def unread_count(self) -> int:
        return _as_int(self.read.get("unread_count"))

    @property
    def unread_mention_count(self) -> int:
        return _as_int(self.read.get("unread_mention_count"))

    @property
    def read_through(self) -> str:
        return _as_str(self.read.get("read_through"))

    @property
    def peer_read_through(self) -> str:
        return _as_str(self.read.get("peer_read_through"))

    @property
    def muted(self) -> bool:
        notification = self.personal.get("notification")
        if not isinstance(notification, dict):
            return False
        level = notification.get("level")
        if level != "all":
            return True
        return bool(notification.get("mute_until"))

    @property
    def draft(self) -> str:
        draft = self.personal.get("draft")
        if isinstance(draft, dict):
            return _as_str(draft.get("text"))
        return ""

    @property
    def updated_at(self) -> datetime | None:
        return parse_iso(self.shared.get("updated_at"))

    @property
    def activity_time(self) -> datetime | None:
        """Время последней активности — по данным сервера (обновление беседы)."""
        return parse_iso(self.shared.get("updated_at"))

    # ------------------------------ Обновления -----------------------------
    def merged(self, update: dict[str, Any]) -> Conversation:
        """Новый снимок: присутствующие группы заменяются целиком."""
        allowed = ("shared", "membership", "read", "personal")
        data = dict(self.raw)
        for group in allowed:
            if isinstance(update.get(group), dict):
                data[group] = update[group]
        for key in ("conversation_id", "kind", "seq"):
            if key in update:
                data[key] = update[key]
        if isinstance(update.get("last_message"), dict):
            data["last_message"] = update["last_message"]
        return Conversation.from_dict(data)


def sort_conversations(
    conversations: Iterable[Conversation], last_times: dict[str, datetime | None]
) -> list[Conversation]:
    """Сортировка по последней активности (свежие сверху)."""

    def key(conversation: Conversation):
        moment = last_times.get(conversation.conversation_id) or conversation.updated_at
        return (moment.timestamp() if moment else 0.0, conversation.conversation_id)

    return sorted(conversations, key=key, reverse=True)

"""Хранилище состояния клиента: беседы, сообщения, присутствие, набор текста.

Слой между протоколом и интерфейсом. UI подписывается на сигналы и
перерисовывается, а вся логика слияния событий живёт здесь.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from mandarin.clema.models import Conversation, Message
from mandarin.utils import last_seen_text, parse_iso, plural_ru

log = logging.getLogger(__name__)

TYPING_TTL_SECONDS = 6.0


class ChatStore(QObject):
    conversations_changed = Signal()
    messages_changed = Signal(str)
    presence_changed = Signal()
    typing_changed = Signal(str)
    self_changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._conversations: dict[str, Conversation] = {}
        self._messages: dict[str, list[Message]] = {}
        self._has_more: dict[str, bool] = {}
        self._presence: dict[int, dict[str, Any]] = {}
        self._typing: dict[str, dict[int, float]] = {}
        self._typing_timers: dict[str, QTimer] = {}
        self._active_conversation_id: str | None = None

        self.self_user_id: int | None = None
        self.self_name: str = "Вы"
        self.self_avatar_hash: str = ""

    # ------------------------------------------------------------------
    # Пользователь
    # ------------------------------------------------------------------
    def set_self(
        self, user_id: int | None, name: str | None = None, avatar_hash: str = ""
    ) -> None:
        changed = False
        if user_id is not None and user_id != self.self_user_id:
            self.self_user_id = user_id
            changed = True
        if name and name != self.self_name:
            self.self_name = name
            changed = True
        if avatar_hash and avatar_hash != self.self_avatar_hash:
            self.self_avatar_hash = avatar_hash
            changed = True
        if changed:
            self.self_changed.emit()

    def set_self_profile(self, data: dict[str, Any]) -> None:
        profile = data.get("profile") or data.get("user") or data
        if not isinstance(profile, dict):
            return
        name = profile.get("nick") or profile.get("name") or profile.get("title")
        avatar = profile.get("avatar_hash") or ""
        user_id = profile.get("user_id")
        try:
            user_id_int = int(user_id) if user_id is not None else None
        except (TypeError, ValueError):
            user_id_int = None
        self.set_self(
            user_id_int or self.self_user_id, str(name) if name else None, str(avatar)
        )

    # ------------------------------------------------------------------
    # Беседы
    # ------------------------------------------------------------------
    def conversations(self) -> list[Conversation]:
        return list(self._conversations.values())

    def conversation(self, conversation_id: str | None) -> Conversation | None:
        if not conversation_id:
            return None
        return self._conversations.get(conversation_id)

    def sorted_conversations(self) -> list[Conversation]:
        def key(conversation: Conversation) -> float:
            moment = self.last_activity(conversation.conversation_id)
            return moment.timestamp() if moment else 0.0

        return sorted(self._conversations.values(), key=key, reverse=True)

    def set_conversations(self, items: Iterable[Conversation]) -> None:
        fresh = {item.conversation_id: item for item in items if item.conversation_id}
        # Сохраняем уже загруженные последние сообщения, если сервер их не прислал
        for conversation_id, conversation in fresh.items():
            if conversation.last_message is None:
                cached = self.last_message(conversation_id)
                if cached is not None:
                    conversation.last_message = cached
        self._conversations = fresh
        self.conversations_changed.emit()

    def upsert_conversation(self, raw: dict[str, Any]) -> Conversation | None:
        if not isinstance(raw, dict) or not raw.get("conversation_id"):
            return None
        conversation_id = str(raw["conversation_id"])
        existing = self._conversations.get(conversation_id)
        if existing is None:
            conversation = Conversation.from_dict(raw)
            conversation.last_message = self.last_message(conversation_id)
        else:
            conversation = existing.merged(raw)
            if conversation.last_message is None:
                conversation.last_message = existing.last_message or self.last_message(
                    conversation_id
                )
        self._conversations[conversation_id] = conversation
        self.conversations_changed.emit()
        return conversation

    def remove_conversation(self, conversation_id: str) -> None:
        if conversation_id in self._conversations:
            del self._conversations[conversation_id]
            self._messages.pop(conversation_id, None)
            self._has_more.pop(conversation_id, None)
            if self._active_conversation_id == conversation_id:
                self._active_conversation_id = None
            self.conversations_changed.emit()
            self.messages_changed.emit(conversation_id)

    def set_read_state(self, conversation_id: str, **values: Any) -> None:
        conversation = self._conversations.get(conversation_id)
        if conversation is None:
            return
        conversation.read.update(values)
        self.conversations_changed.emit()

    def apply_read_update(self, data: dict[str, Any]) -> None:
        conversation_raw = data.get("conversation")
        if isinstance(conversation_raw, dict) and conversation_raw.get(
            "conversation_id"
        ):
            self.upsert_conversation(conversation_raw)
        read = data.get("read")
        if isinstance(read, dict):
            conversation_id = str(read.get("conversation_id") or "")
            if conversation_id:
                self.set_read_state(
                    conversation_id,
                    read_through=str(read.get("through") or ""),
                    read_at=read.get("read_at") or "",
                    unread_count=0,
                    unread_mention_count=0,
                )

    def last_message(self, conversation_id: str) -> Message | None:
        messages = self._messages.get(conversation_id)
        if messages:
            return messages[-1]
        conversation = self._conversations.get(conversation_id)
        return conversation.last_message if conversation else None

    def last_activity(self, conversation_id: str):
        message = self.last_message(conversation_id)
        if message is not None and message.time is not None:
            return message.time
        conversation = self._conversations.get(conversation_id)
        if conversation is not None:
            return conversation.activity_time
        return None

    def display_name(self, user_id: int | None) -> str:
        """Имя пользователя: своё, из личного чата или запасной вариант."""
        if not user_id:
            return "Неизвестный"
        if user_id == self.self_user_id:
            return self.self_name
        for conversation in self._conversations.values():
            if conversation.is_direct and conversation.peer_id == user_id:
                return conversation.title
        return f"Пользователь {user_id}"

    def total_unread(self) -> int:
        return sum(item.unread_count for item in self._conversations.values())

    # ------------------------------------------------------------------
    # Сообщения
    # ------------------------------------------------------------------
    def messages(self, conversation_id: str) -> list[Message]:
        return list(self._messages.get(conversation_id, []))

    def has_more(self, conversation_id: str) -> bool:
        return bool(self._has_more.get(conversation_id))

    def set_messages(
        self, conversation_id: str, messages: Iterable[Message], has_more: bool = False
    ) -> None:
        ordered = sorted(
            (item for item in messages if item.msg_id),
            key=lambda item: int(item.msg_id) if item.msg_id.isdigit() else 0,
        )
        self._messages[conversation_id] = ordered
        self._has_more[conversation_id] = has_more
        conversation = self._conversations.get(conversation_id)
        if conversation is not None and ordered:
            conversation.last_message = ordered[-1]
        self.messages_changed.emit(conversation_id)
        self.conversations_changed.emit()

    def prepend_messages(
        self, conversation_id: str, messages: Iterable[Message], has_more: bool
    ) -> None:
        current = self._messages.get(conversation_id, [])
        known = {item.msg_id for item in current}
        older = [item for item in messages if item.msg_id and item.msg_id not in known]
        merged = sorted(
            older + current,
            key=lambda item: int(item.msg_id) if item.msg_id.isdigit() else 0,
        )
        self._messages[conversation_id] = merged
        self._has_more[conversation_id] = has_more
        self.messages_changed.emit(conversation_id)

    def add_message(self, raw: dict[str, Any]) -> Message | None:
        message = Message.from_dict(raw)
        if not message.msg_id or not message.conversation_id:
            return None
        conversation_id = message.conversation_id
        current = self._messages.setdefault(conversation_id, [])
        replaced = False
        for index, existing in enumerate(current):
            if existing.msg_id == message.msg_id:
                current[index] = message
                replaced = True
                break
        if not replaced:
            current.append(message)
            current.sort(
                key=lambda item: int(item.msg_id) if item.msg_id.isdigit() else 0
            )
        conversation = self._conversations.get(conversation_id)
        if conversation is not None:
            conversation.last_message = current[-1]
            self.conversations_changed.emit()
        self.messages_changed.emit(conversation_id)
        if conversation is None:
            # Сообщение из беседы, которой ещё нет в списке — подгружаем снимок
            self.conversations_changed.emit()
        return message

    def update_message(self, raw: dict[str, Any]) -> Message | None:
        return self.add_message(raw)

    def delete_message(self, data: dict[str, Any]) -> None:
        conversation_id = str(data.get("conversation_id") or "")
        msg_id = str(data.get("msg_id") or "")
        message_raw = data.get("message")
        if isinstance(message_raw, dict):
            if not conversation_id:
                conversation_id = str(message_raw.get("conversation_id") or "")
            if not msg_id:
                msg_id = str(message_raw.get("msg_id") or "")
        if not conversation_id and msg_id:
            for candidate_id, messages in self._messages.items():
                if any(item.msg_id == msg_id for item in messages):
                    conversation_id = candidate_id
                    break
        if not conversation_id:
            return
        messages = self._messages.get(conversation_id, [])
        for index, item in enumerate(messages):
            if item.msg_id == msg_id:
                if isinstance(message_raw, dict):
                    messages[index] = Message.from_dict(message_raw)
                else:
                    messages.pop(index)
                break
        else:
            if isinstance(message_raw, dict):
                messages.append(Message.from_dict(message_raw))
        self._messages[conversation_id] = messages
        conversation = self._conversations.get(conversation_id)
        if conversation is not None:
            conversation.last_message = (
                messages[-1] if messages else conversation.last_message
            )
            self.conversations_changed.emit()
        self.messages_changed.emit(conversation_id)

    def clear_messages(self, conversation_id: str, through: str) -> None:
        if not conversation_id:
            return
        limit = int(through) if through.isdigit() else 0
        kept = [
            item
            for item in self._messages.get(conversation_id, [])
            if not (item.msg_id.isdigit() and int(item.msg_id) <= limit)
        ]
        self._messages[conversation_id] = kept
        self.messages_changed.emit(conversation_id)
        self.conversations_changed.emit()

    def mark_read_local(self, conversation_id: str, through: str | None = None) -> None:
        conversation = self._conversations.get(conversation_id)
        if conversation is None:
            return
        if through and through.isdigit():
            conversation.read["read_through"] = through
        conversation.read["unread_count"] = 0
        conversation.read["unread_mention_count"] = 0
        self.conversations_changed.emit()

    def set_active_conversation(self, conversation_id: str | None) -> None:
        self._active_conversation_id = conversation_id
        if conversation_id:
            self.mark_read_local(conversation_id)

    @property
    def active_conversation_id(self) -> str | None:
        return self._active_conversation_id

    # ------------------------------------------------------------------
    # Присутствие
    # ------------------------------------------------------------------
    def set_presence(self, statuses: Iterable[dict[str, Any]]) -> None:
        for status in statuses:
            if not isinstance(status, dict):
                continue
            user_id = status.get("user_id")
            try:
                user_id_int = int(user_id)
            except (TypeError, ValueError):
                continue
            self._presence[user_id_int] = status
        self.presence_changed.emit()

    def update_presence(self, status: dict[str, Any]) -> None:
        try:
            user_id = int(status.get("user_id"))
        except (TypeError, ValueError):
            return
        merged = dict(self._presence.get(user_id, {}))
        merged.update(status)
        self._presence[user_id] = merged
        self.presence_changed.emit()

    def presence(self, user_id: int | None) -> dict[str, Any] | None:
        if user_id is None:
            return None
        return self._presence.get(user_id)

    def presence_text(self, conversation: Conversation) -> str:
        if conversation.is_group:
            count = conversation.member_count
            return (
                f"{count} {plural_ru(count, 'участник', 'участника', 'участников')}"
                if count
                else "Группа"
            )
        if conversation.is_channel:
            count = conversation.member_count
            return (
                f"{count} {plural_ru(count, 'подписчик', 'подписчика', 'подписчиков')}"
                if count
                else "Канал"
            )
        if conversation.peer_bot or conversation.peer_official:
            return "бот" if conversation.peer_bot else "официальный аккаунт"
        status = self.presence(conversation.peer_id)
        if not status:
            return "личный чат"
        if status.get("invisible"):
            return "невидимый"
        if status.get("online") and status.get("active"):
            return "в сети"
        last_active = parse_iso(status.get("last_active_at"))
        if last_active is not None:
            return last_seen_text(last_active)
        last_seen = status.get("last_seen")
        if last_seen == "recently":
            return "недавно"
        if last_seen == "week":
            return "на этой неделе"
        if last_seen == "month":
            return "в этом месяце"
        if last_seen == "long_ago":
            return "давно"
        return "не в сети"

    def is_online_user(self, user_id: int | None) -> bool:
        status = self.presence(user_id)
        return bool(status and status.get("online") and status.get("active"))

    # ------------------------------------------------------------------
    # Набор текста
    # ------------------------------------------------------------------
    def set_typing(self, conversation_id: str, user_id: int, typing: bool) -> None:
        if not conversation_id or not user_id:
            return
        users = self._typing.setdefault(conversation_id, {})
        if typing:
            users[user_id] = time.monotonic() + TYPING_TTL_SECONDS
            timer = self._typing_timers.get(conversation_id)
            if timer is None:
                timer = QTimer(self)
                timer.setInterval(int(TYPING_TTL_SECONDS * 1000))
                timer.timeout.connect(
                    lambda conv=conversation_id: self._expire_typing(conv)
                )
                self._typing_timers[conversation_id] = timer
            timer.start()
        else:
            users.pop(user_id, None)
        self.typing_changed.emit(conversation_id)

    def _expire_typing(self, conversation_id: str) -> None:
        users = self._typing.get(conversation_id, {})
        now = time.monotonic()
        expired = [user_id for user_id, deadline in users.items() if deadline <= now]
        for user_id in expired:
            users.pop(user_id, None)
        if expired:
            self.typing_changed.emit(conversation_id)
        timer = self._typing_timers.get(conversation_id)
        if timer is not None and not users:
            timer.stop()

    def typing_users(self, conversation_id: str) -> list[int]:
        users = self._typing.get(conversation_id, {})
        now = time.monotonic()
        return [user_id for user_id, deadline in users.items() if deadline > now]

    # ------------------------------------------------------------------
    # Сброс при выходе
    # ------------------------------------------------------------------
    def reset(self) -> None:
        self._conversations.clear()
        self._messages.clear()
        self._has_more.clear()
        self._presence.clear()
        self._typing.clear()
        self._active_conversation_id = None
        self.self_user_id = None
        self.self_name = "Вы"
        self.conversations_changed.emit()
        self.presence_changed.emit()

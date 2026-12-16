"""Область чата: заголовок, лента сообщений и поле ввода."""

from __future__ import annotations

import html
import re
from typing import Any

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from mandarin import theme
from mandarin.clema.models import Conversation, Message
from mandarin.state import ChatStore
from mandarin.ui import icons
from mandarin.ui.composer import Composer
from mandarin.ui.widgets import Avatar, ElidedLabel, IconButton, repolish
from mandarin.utils import day_label, human_time

_URL_RE = re.compile(r"(https?://[^\s<]+|www\.[^\s<]+)")


def human_size(size: int) -> str:
    if size <= 0:
        return ""
    if size < 1024:
        return f"{size} Б"
    if size < 1024 * 1024:
        return f"{size / 1024:.0f} КБ"
    if size < 1024 * 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} МБ"
    return f"{size / (1024 * 1024 * 1024):.1f} ГБ"


def _linkify(text: str, own: bool) -> str:
    color = "#FFFFFF" if own else theme.ORANGE_DARK
    escaped = html.escape(text)

    def replace(match: re.Match[str]) -> str:
        raw = match.group(1)
        href = raw if raw.startswith("http") else "https://" + raw
        return (
            f'<a href="{html.escape(href, quote=True)}" '
            f'style="color:{color}; text-decoration: underline;">{raw}</a>'
        )

    return _URL_RE.sub(replace, escaped).replace("\n", "<br>")


def _fit_label(label: QLabel, text: str, *, max_width: int) -> tuple[int, int]:
    """Подбирает ширину и высоту для переносимого QLabel.

    Без этого QVBoxLayout не умеет считать height-for-width и пузыри
    сообщений наезжают друг на друга.
    """
    label.ensurePolished()
    metrics = label.fontMetrics()
    longest_line = max(
        (metrics.horizontalAdvance(line) for line in (text or "").split("\n")),
        default=0,
    )
    width = max(72, min(max_width, longest_line + 2))
    height = label.heightForWidth(width)
    if height <= 0:
        rect = metrics.boundingRect(
            QRect(0, 0, width, 10000),
            int(Qt.TextFlag.TextWordWrap),
            text,
        )
        height = rect.height()
    return width, max(18, height)


def _icon_label(name: str, color: str, size: int = 16) -> QLabel:
    label = QLabel()
    label.setPixmap(icons.pixmap(name, color, size))
    label.setFixedSize(size, size)
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return label


class MessageBubble(QFrame):
    """Пузырь одного сообщения."""

    def __init__(
        self,
        message: Message,
        conversation: Conversation,
        store: ChatStore,
        *,
        own: bool,
        show_author: bool,
        read_through: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("BubbleMine" if own else "BubbleOther")
        self.setMaximumWidth(560)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 9, 14, 7)
        layout.setSpacing(4)

        if show_author and not own:
            author_name = (
                conversation.title
                if message.as_conversation
                else store.display_name(message.sender_id)
            )
            author = QLabel(author_name)
            author.setObjectName("BubbleAuthor")
            layout.addWidget(author)

        if message.forwarded:
            forwarded = QLabel("↪ Переслано")
            forwarded.setStyleSheet(
                "background: transparent; font-size: 10.5px; color: "
                + ("rgba(255,255,255,0.85)" if own else theme.MUTED)
            )
            layout.addWidget(forwarded)

        reply_to = message.raw.get("reply_to")
        if reply_to:
            reply = QLabel("↩ Ответ на сообщение")
            reply.setStyleSheet(
                "background: transparent; font-size: 10.5px; color: "
                + ("rgba(255,255,255,0.85)" if own else theme.MUTED)
            )
            layout.addWidget(reply)

        layout.addWidget(self._content(message, own))

        if message.reactions:
            layout.addLayout(self._reactions(message.reactions, own))

        meta = QHBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(4)
        meta.addStretch(1)

        time_label = QLabel(human_time(message.time))
        time_label.setObjectName("BubbleMetaMine" if own else "BubbleMeta")
        meta.addWidget(time_label)

        if own and not message.is_system:
            is_read = bool(
                read_through.isdigit()
                and message.msg_id.isdigit()
                and int(message.msg_id) <= int(read_through)
            )
            tick = QLabel()
            tick.setPixmap(
                icons.pixmap(
                    "checks" if is_read else "check",
                    "#FFFFFF" if is_read else "#FFD3AE",
                    14,
                )
            )
            tick.setFixedSize(15, 14)
            tick.setToolTip("Прочитано" if is_read else "Отправлено")
            meta.addWidget(tick)

        layout.addLayout(meta)

    # ------------------------------------------------------------------
    def _content(self, message: Message, own: bool) -> QWidget:
        if message.deleted:
            label = QLabel("Сообщение удалено")
            label.setStyleSheet(
                "background: transparent; font-size: 13px; font-style: italic; color: "
                + ("rgba(255,255,255,0.8)" if own else theme.MUTED)
            )
            return label

        if message.kind == "file":
            return self._file_content(message, own)

        text = message.text if message.kind == "text" else message.preview
        if message.kind in ("transfer", "call"):
            text = message.preview

        label = QLabel()
        label.setObjectName("BubbleTextMine" if own else "BubbleText")
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setText(_linkify(text, own))
        label.setWordWrap(True)
        label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        label.setOpenExternalLinks(True)
        label.setStyleSheet("background: transparent;")
        width, height = _fit_label(label, text, max_width=440)
        label.setFixedSize(width, height)
        return label

    def _file_content(self, message: Message, own: bool) -> QWidget:
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        icon_tile = QLabel()
        icon_tile.setFixedSize(38, 38)
        icon_tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_tile.setPixmap(
            icons.pixmap("attach", "#FFFFFF" if own else theme.ORANGE, 18)
        )
        icon_tile.setStyleSheet(
            "border-radius: 11px; background: "
            + ("rgba(255,255,255,0.22)" if own else theme.ORANGE_TINT)
        )
        row.addWidget(icon_tile)

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(1)

        name = QLabel(
            ("Голосовое сообщение" if message.is_voice else message.file_name) or "Файл"
        )
        name.setWordWrap(True)
        name_text = name.text()
        name_width, name_height = _fit_label(name, name_text, max_width=320)
        name.setFixedSize(name_width, name_height)
        name.setStyleSheet(
            "background: transparent; font-size: 13px; font-weight: 600; color: "
            + ("#FFFFFF" if own else theme.INK)
        )
        text_column.addWidget(name)

        details = []
        if message.file_size:
            details.append(human_size(message.file_size))
        if message.is_voice:
            voice = message.payload.get("voice") or {}
            duration = int(voice.get("duration_ms") or 0) // 1000
            if duration:
                details.append(f"{duration // 60}:{duration % 60:02d}")
        subtitle = QLabel(" · ".join(details) or "файл")
        subtitle.setStyleSheet(
            "background: transparent; font-size: 11px; color: "
            + ("rgba(255,255,255,0.85)" if own else theme.MUTED)
        )
        text_column.addWidget(subtitle)
        row.addLayout(text_column, 1)
        return container

    def _reactions(self, reactions: list[dict[str, Any]], own: bool) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 2, 0, 0)
        row.setSpacing(4)
        for item in reactions[:6]:
            if not isinstance(item, dict):
                continue
            emoji = str(item.get("reaction") or "")
            users = item.get("user_ids") or []
            count = len(users) if isinstance(users, list) else 0
            pill = QLabel(f"{emoji} {count}".strip())
            pill.setObjectName("ReactionPill")
            pill_style = (
                "background: rgba(255,255,255,0.9); "
                "border: 1px solid rgba(255,255,255,0.4);"
            )
            pill.setStyleSheet(pill_style if own else "")
            row.addWidget(pill)
        row.addStretch(1)
        return row


class MessageRow(QWidget):
    """Сообщение с аватаром и выравниванием по стороне отправителя."""

    def __init__(
        self,
        message: Message,
        conversation: Conversation,
        store: ChatStore,
        *,
        own: bool,
        show_avatar: bool,
        show_author: bool,
        read_through: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        bubble = MessageBubble(
            message,
            conversation,
            store,
            own=own,
            show_author=show_author,
            read_through=read_through,
        )

        if own:
            layout.addStretch(1)
            layout.addWidget(bubble, 0, Qt.AlignmentFlag.AlignRight)
            layout.addSpacing(2)
        else:
            if show_avatar:
                avatar = Avatar(
                    32, store.display_name(message.sender_id), conversation.kind
                )
                layout.addWidget(avatar, 0, Qt.AlignmentFlag.AlignTop)
            else:
                layout.addSpacing(40)
            layout.addWidget(bubble, 0, Qt.AlignmentFlag.AlignLeft)
            layout.addStretch(1)


class ChatHeader(QFrame):
    """Верхняя панель беседы."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ChatHeader")
        self.setFixedHeight(76)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 10, 16, 10)
        layout.setSpacing(12)

        self._avatar = Avatar(44, "", "direct")
        layout.addWidget(self._avatar, 0)

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        self._title = ElidedLabel("")
        self._title.setObjectName("ChatTitle")
        column.addWidget(self._title)
        self._subtitle = QLabel("")
        self._subtitle.setObjectName("ChatSubtitle")
        column.addWidget(self._subtitle)
        layout.addLayout(column, 1)

        self._search = IconButton(
            "search", theme.MUTED, 38, 19, "Поиск по чату — скоро"
        )
        self._phone = IconButton("phone", theme.MUTED, 38, 19, "Звонки — скоро")
        self._info = IconButton(
            "info", theme.MUTED, 38, 19, "Информация о чате — скоро"
        )
        for button in (self._search, self._phone, self._info):
            layout.addWidget(button, 0)

    @property
    def buttons(self) -> tuple[IconButton, IconButton, IconButton]:
        return self._search, self._phone, self._info

    def update_for(self, conversation: Conversation | None, store: ChatStore) -> None:
        if conversation is None:
            return
        online: bool | None = None
        if conversation.is_direct and not (
            conversation.peer_bot or conversation.peer_official
        ):
            online = store.is_online_user(conversation.peer_id)
        self._avatar.set_title(conversation.title)
        self._avatar.set_kind(conversation.kind)
        self._avatar.set_online(online)
        self._title.set_full_text(conversation.title)

        typing = store.typing_users(conversation.conversation_id)
        if typing:
            self._subtitle.setText("печатает…")
            self._subtitle.setProperty("typing", "true")
        else:
            self._subtitle.setProperty("typing", "false")
            self._subtitle.setText(store.presence_text(conversation))
        repolish(self._subtitle)


class MessagesArea(QScrollArea):
    """Прокручиваемая лента сообщений."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MessageScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self._canvas = QWidget()
        self._canvas.setObjectName("MessageCanvas")
        self._layout = QVBoxLayout(self._canvas)
        self._layout.setContentsMargins(24, 14, 24, 16)
        self._layout.setSpacing(0)
        # Растяжка сверху прижимает сообщения к полю ввода, как в мессенджерах
        self._layout.addStretch(1)
        self.setWidget(self._canvas)

    def clear(self) -> None:
        # Первый элемент — растяжка, её оставляем
        while self._layout.count() > 1:
            item = self._layout.takeAt(1)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
            else:
                child_layout = item.layout()
                if child_layout is not None:
                    child_layout.deleteLater()

    def add(self, widget: QWidget, spacing_before: int = 0) -> None:
        if spacing_before:
            self._layout.addSpacing(spacing_before)
        self._layout.addWidget(widget)

    def scroll_to_bottom(self) -> None:
        bar = self.verticalScrollBar()
        QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))

    def is_near_bottom(self) -> bool:
        bar = self.verticalScrollBar()
        return bar.value() >= bar.maximum() - 140

    def save_position(self) -> tuple[int, int]:
        bar = self.verticalScrollBar()
        return bar.value(), bar.maximum()

    def restore_position(self, saved: tuple[int, int], at_bottom: bool) -> None:
        bar = self.verticalScrollBar()
        value, maximum = saved

        def apply() -> None:
            if at_bottom:
                bar.setValue(bar.maximum())
            else:
                bar.setValue(
                    min(bar.maximum(), value + max(0, bar.maximum() - maximum))
                )

        QTimer.singleShot(0, apply)


def _day_pill(text: str) -> QWidget:
    wrapper = QWidget()
    layout = QHBoxLayout(wrapper)
    layout.setContentsMargins(0, 12, 0, 10)
    layout.addStretch(1)
    pill = QFrame()
    pill.setObjectName("DayPill")
    pill_layout = QHBoxLayout(pill)
    pill_layout.setContentsMargins(12, 5, 12, 5)
    label = QLabel(text)
    label.setObjectName("DayText")
    pill_layout.addWidget(label)
    layout.addWidget(pill)
    layout.addStretch(1)
    return wrapper


def _unread_pill(text: str) -> QWidget:
    wrapper = QWidget()
    layout = QHBoxLayout(wrapper)
    layout.setContentsMargins(0, 10, 0, 10)
    layout.addStretch(1)
    label = QLabel(text)
    label.setObjectName("UnreadPill")
    layout.addWidget(label)
    layout.addStretch(1)
    return wrapper


class EmptyState(QWidget):
    """Заглушка, когда чат не выбран."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(10)
        layout.addStretch(1)

        logo = QLabel()
        logo.setPixmap(icons.logo_pixmap(88, dpr=2))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(logo)

        title = QLabel("Выберите чат")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"color: {theme.INK}; font-size: 20px; font-weight: 600; margin-top: 10px;"
        )
        layout.addWidget(title)

        subtitle = QLabel("Слева — ваши беседы. Или начните новую кнопкой «＋».")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px;")
        layout.addWidget(subtitle)
        layout.addStretch(1)


class ChatView(QWidget):
    """Чат целиком: заголовок, предупреждения, сообщения, ввод."""

    send_requested = Signal(str)
    load_older_requested = Signal()
    typing_changed = Signal(bool)
    reconnect_requested = Signal()
    notice = Signal(str)

    def __init__(self, store: ChatStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._conversation: Conversation | None = None
        self._offline = False
        self._loading_older = False
        self._banner_timer = QTimer(self)
        self._banner_timer.setSingleShot(True)
        self._banner_timer.timeout.connect(self._hide_banner)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._empty = EmptyState()
        layout.addWidget(self._empty, 1)

        self._chat = QWidget()
        self._chat.setObjectName("ChatPanel")
        chat_layout = QVBoxLayout(self._chat)
        chat_layout.setContentsMargins(0, 0, 0, 0)
        chat_layout.setSpacing(0)

        self.header = ChatHeader()
        chat_layout.addWidget(self.header)

        self._banner_wrap = QWidget()
        banner_outer = QVBoxLayout(self._banner_wrap)
        banner_outer.setContentsMargins(18, 10, 18, 0)
        self._banner = QFrame()
        self._banner.setObjectName("Banner")
        banner_layout = QHBoxLayout(self._banner)
        banner_layout.setContentsMargins(14, 8, 10, 8)
        banner_layout.setSpacing(10)
        self._banner_label = QLabel("")
        self._banner_label.setObjectName("BannerText")
        self._banner_label.setWordWrap(True)
        banner_layout.addWidget(self._banner_label, 1)
        self._banner_action = QPushButton("Повторить")
        self._banner_action.setObjectName("LinkButton")
        self._banner_action.setCursor(Qt.CursorShape.PointingHandCursor)
        self._banner_action.clicked.connect(self.reconnect_requested.emit)
        banner_layout.addWidget(self._banner_action, 0)
        banner_outer.addWidget(self._banner)
        self._banner_wrap.setVisible(False)
        chat_layout.addWidget(self._banner_wrap)

        self.messages = MessagesArea()
        chat_layout.addWidget(self.messages, 1)

        self.composer = Composer()
        self.composer.send_requested.connect(self.send_requested.emit)
        self.composer.typing_changed.connect(self.typing_changed.emit)
        self.composer.notice.connect(self.notice.emit)
        chat_layout.addWidget(self.composer, 0)

        self._chat.setVisible(False)
        layout.addWidget(self._chat, 1)

        for button in self.header.buttons:
            button.clicked.connect(
                lambda: self.notice.emit(
                    "Эта возможность появится в следующих версиях."
                )
            )

        store.messages_changed.connect(self._on_messages_changed)
        store.presence_changed.connect(self._on_presence_changed)
        store.typing_changed.connect(self._on_typing_changed)
        store.conversations_changed.connect(self._on_conversations_changed)

    # ------------------------------------------------------------------
    @property
    def conversation(self) -> Conversation | None:
        return self._conversation

    def show_conversation(self, conversation: Conversation | None) -> None:
        self._conversation = conversation
        has_chat = conversation is not None
        self._chat.setVisible(has_chat)
        self._empty.setVisible(not has_chat)
        if conversation is None:
            return
        self.header.update_for(conversation, self._store)
        reason = self._compose_reason(conversation)
        self.composer.set_enabled_state(reason is None, reason or "")
        self._render_messages()
        if reason is None:
            self.composer.focus_input()

    def _compose_reason(self, conversation: Conversation) -> str | None:
        if conversation.peer_deleted:
            return "Аккаунт собеседника удалён"
        shared = conversation.shared.get("blocked")
        if shared:
            return "Беседа заблокирована модерацией"
        if conversation.is_channel and conversation.role not in (
            "owner",
            "admin",
            "editor",
        ):
            return "В канале пишут только владельцы и админы"
        if not conversation.can_send:
            return "В этом чате нельзя отправлять сообщения"
        return None

    def refresh(self) -> None:
        if self._conversation is None:
            return
        self.header.update_for(self._conversation, self._store)
        self._render_messages()

    def flash_notice(self, text: str, *, error: bool = False) -> None:
        self._banner_label.setText(text)
        self._banner_label.setStyleSheet(
            f"color: {theme.RED}; font-size: 12px; font-weight: 600;" if error else ""
        )
        self._banner_action.setVisible(False)
        self._banner_wrap.setVisible(True)
        self._banner_timer.start(5000)

    def set_online(self, online: bool) -> None:
        self._offline = not online
        if not online:
            self.show_banner(
                "Нет соединения с сервером. Переподключаемся…",
                retry=True,
            )
        elif self._banner_label.text().startswith("Нет соединения"):
            self._hide_banner()

    def show_banner(self, text: str, *, retry: bool = False) -> None:
        self._banner_timer.stop()
        self._banner_label.setText(text)
        self._banner_label.setStyleSheet("")
        self._banner_action.setVisible(retry)
        self._banner_wrap.setVisible(True)

    def _hide_banner(self) -> None:
        if self._offline:
            return
        self._banner_wrap.setVisible(False)

    def set_loading_older(self, loading: bool) -> None:
        self._loading_older = loading
        if self._conversation is not None:
            self._render_messages()

    # ------------------------------------------------------------------
    def _on_messages_changed(self, conversation_id: str) -> None:
        if (
            self._conversation is None
            or conversation_id != self._conversation.conversation_id
        ):
            return
        self._render_messages(scroll_to_new=True)

    def _on_presence_changed(self) -> None:
        if self._conversation is not None:
            self.header.update_for(self._conversation, self._store)

    def _on_typing_changed(self, conversation_id: str) -> None:
        if (
            self._conversation is not None
            and conversation_id == self._conversation.conversation_id
        ):
            self.header.update_for(self._conversation, self._store)

    def _on_conversations_changed(self) -> None:
        if self._conversation is None:
            return
        fresh = self._store.conversation(self._conversation.conversation_id)
        if fresh is None:
            self.show_conversation(None)
            return
        self._conversation = fresh
        self.header.update_for(fresh, self._store)

    # ------------------------------------------------------------------
    def _render_messages(self, *, scroll_to_new: bool = False) -> None:
        conversation = self._conversation
        if conversation is None:
            return
        store = self._store
        conversation_id = conversation.conversation_id
        messages = store.messages(conversation_id)

        at_bottom = self.messages.is_near_bottom()
        saved = self.messages.save_position()
        self.messages.clear()

        if store.has_more(conversation_id):
            wrapper = QWidget()
            row = QHBoxLayout(wrapper)
            row.setContentsMargins(0, 8, 0, 4)
            row.addStretch(1)
            button = QPushButton(
                "Загружаем историю…" if self._loading_older else "Загрузить ещё"
            )
            button.setObjectName("LinkButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setEnabled(not self._loading_older)
            button.clicked.connect(self.load_older_requested.emit)
            row.addWidget(button)
            row.addStretch(1)
            self.messages.add(wrapper)

        if not messages:
            empty = QLabel("Сообщений пока нет. Напишите первым!")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(
                f"color: {theme.MUTED}; font-size: 12.5px; margin: 30px;"
            )
            self.messages.add(empty, 20)
            self.messages.restore_position(saved, True)
            return

        previous_day = None
        previous_sender: int | None = None
        previous_time = None
        unread_boundary = None
        if conversation.unread_count > 0 and conversation.read_through.isdigit():
            unread_boundary = int(conversation.read_through)
        unread_marked = False

        for message in messages:
            day = message.time.date() if message.time else None
            if day != previous_day:
                self.messages.add(_day_pill(day_label(message.time)))
                previous_day = day
                previous_sender = None

            if (
                unread_boundary is not None
                and not unread_marked
                and message.msg_id.isdigit()
                and int(message.msg_id) > unread_boundary
                and message.sender_id != store.self_user_id
            ):
                self.messages.add(_unread_pill("Непрочитанные сообщения"))
                unread_marked = True
                previous_sender = None

            own = message.sender_id == store.self_user_id
            same_group = (
                previous_sender == message.sender_id
                and previous_time is not None
                and message.time is not None
                and (message.time - previous_time).total_seconds() < 300
                and day == previous_day
            )
            show_avatar = not same_group and not own
            show_author = (
                not same_group
                and not own
                and (
                    conversation.is_group
                    or conversation.is_channel
                    or message.as_conversation
                )
            )
            row = MessageRow(
                message,
                conversation,
                store,
                own=own,
                show_avatar=show_avatar,
                show_author=show_author,
                read_through=conversation.peer_read_through,
            )
            self.messages.add(row, 2 if same_group else 8)

            previous_sender = message.sender_id
            previous_time = message.time

        self.messages.restore_position(saved, at_bottom or scroll_to_new)

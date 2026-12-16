"""Список бесед в левой панели."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from mandarin.clema.models import Conversation
from mandarin.state import ChatStore
from mandarin.ui.widgets import Avatar, Badge, ElidedLabel, MentionBadge, repolish
from mandarin.utils import conversation_time, elide


class ConversationRow(QWidget):
    """Одна строка списка чатов."""

    clicked = Signal(str)

    def __init__(
        self,
        conversation: Conversation,
        store: ChatStore,
        *,
        selected: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._conversation_id = conversation.conversation_id
        self.setObjectName("ConversationRow")
        self.setProperty("selected", "true" if selected else "false")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(74)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(12)

        avatar = Avatar(48, conversation.title, conversation.kind)
        if conversation.is_direct and not (
            conversation.peer_bot or conversation.peer_official
        ):
            avatar.set_online(store.is_online_user(conversation.peer_id))
        layout.addWidget(avatar)

        column = QVBoxLayout()
        column.setContentsMargins(0, 2, 0, 2)
        column.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(6)
        title = ElidedLabel(conversation.title)
        title.setObjectName("RowTitle")
        top.addWidget(title, 1)
        time_label = QLabel(
            conversation_time(store.last_activity(conversation.conversation_id))
        )
        time_label.setObjectName("RowTime")
        time_label.setProperty(
            "unread", "true" if conversation.unread_count > 0 else "false"
        )
        time_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        top.addWidget(time_label, 0)
        column.addLayout(top)

        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        preview = ElidedLabel(self._preview(conversation, store))
        preview.setObjectName("RowPreview")
        bottom.addWidget(preview, 1)
        if conversation.unread_mention_count:
            mention = MentionBadge()
            mention.set_count(conversation.unread_mention_count)
            bottom.addWidget(mention, 0)
        badge = Badge()
        badge.set_count(conversation.unread_count)
        bottom.addWidget(badge, 0)
        column.addLayout(bottom)

        layout.addLayout(column, 1)

    def _preview(self, conversation: Conversation, store: ChatStore) -> str:
        conversation_id = conversation.conversation_id
        if store.typing_users(conversation_id):
            return "печатает…"
        draft = conversation.draft
        if draft:
            return "Черновик: " + elide(draft, 48)
        message = store.last_message(conversation_id)
        if message is None:
            return "Нет сообщений"
        prefix = ""
        if message.sender_id == store.self_user_id:
            prefix = "Вы: "
        elif conversation.is_group and not message.as_conversation:
            prefix = store.display_name(message.sender_id) + ": "
        return prefix + message.preview

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", "true" if selected else "false")
        repolish(self)

    def mouseReleaseEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._conversation_id)
        super().mouseReleaseEvent(event)


class ConversationList(QWidget):
    """Прокручиваемый список бесед с поиском."""

    conversation_selected = Signal(str)

    def __init__(self, store: ChatStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._filter = ""
        self._selected_id: str | None = None
        self._rebuild_pending = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 8)
        layout.setSpacing(6)

        self._section = QLabel("ЧАТЫ")
        self._section.setObjectName("SectionTitle")
        self._section.setContentsMargins(10, 4, 0, 2)
        layout.addWidget(self._section)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("ConversationScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        self._canvas = QWidget()
        self._canvas.setObjectName("ConversationCanvas")
        self._canvas_layout = QVBoxLayout(self._canvas)
        self._canvas_layout.setContentsMargins(0, 0, 0, 0)
        self._canvas_layout.setSpacing(2)
        self._canvas_layout.addStretch(1)
        self._scroll.setWidget(self._canvas)
        layout.addWidget(self._scroll, 1)

        self._empty = QLabel("Пока нет чатов")
        self._empty.setObjectName("EmptyList")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setVisible(False)
        layout.addWidget(self._empty)

        store.conversations_changed.connect(self.schedule_rebuild)
        store.presence_changed.connect(self.schedule_rebuild)
        store.typing_changed.connect(lambda _cid: self.schedule_rebuild())
        store.self_changed.connect(self.schedule_rebuild)

    # ------------------------------------------------------------------
    def set_filter(self, text: str) -> None:
        self._filter = (text or "").strip().lower()
        self.schedule_rebuild()

    def select(self, conversation_id: str | None, *, notify: bool = False) -> None:
        self._selected_id = conversation_id
        self._update_selection()
        if notify and conversation_id:
            self.conversation_selected.emit(conversation_id)

    def schedule_rebuild(self) -> None:
        if self._rebuild_pending:
            return
        self._rebuild_pending = True
        QTimer.singleShot(0, self.rebuild)

    def _update_selection(self) -> None:
        for index in range(self._canvas_layout.count()):
            widget = self._canvas_layout.itemAt(index).widget()
            if isinstance(widget, ConversationRow):
                widget.set_selected(widget._conversation_id == self._selected_id)

    # ------------------------------------------------------------------
    def rebuild(self) -> None:
        self._rebuild_pending = False
        bar = self._scroll.verticalScrollBar()
        scroll_value = bar.value()
        scroll_max = bar.maximum()

        while self._canvas_layout.count() > 1:
            item = self._canvas_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        conversations = [
            conversation
            for conversation in self._store.sorted_conversations()
            if not self._filter or self._filter in conversation.title.lower()
        ]
        unread = self._store.total_unread()
        self._section.setText(f"ЧАТЫ · {unread}" if unread else "ЧАТЫ")

        for conversation in conversations:
            row = ConversationRow(
                conversation,
                self._store,
                selected=conversation.conversation_id == self._selected_id,
            )
            row.clicked.connect(self._on_row_clicked)
            self._canvas_layout.insertWidget(self._canvas_layout.count() - 1, row)

        self._empty.setVisible(not conversations)
        if self._filter and not conversations:
            self._empty.setText("Ничего не найдено")
        else:
            self._empty.setText("Пока нет чатов")

        if scroll_value >= scroll_max - 4:
            QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))
        else:
            QTimer.singleShot(0, lambda: bar.setValue(min(scroll_value, bar.maximum())))

    def _on_row_clicked(self, conversation_id: str) -> None:
        self._selected_id = conversation_id
        self._update_selection()
        self.conversation_selected.emit(conversation_id)

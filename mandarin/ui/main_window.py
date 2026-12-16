"""Главное окно: список чатов и область переписки."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mandarin import __version__, theme
from mandarin.clema.client import (
    STATE_OFFLINE,
    STATE_READY,
    STATE_RECONNECTING,
    ClemaClient,
)
from mandarin.state import ChatStore
from mandarin.ui import icons
from mandarin.ui.chat_view import ChatView
from mandarin.ui.conversation_list import ConversationList
from mandarin.ui.widgets import Avatar, ElidedLabel, IconButton, StatusDot


class SettingsDialog(QDialog):
    """Настройки подключения и выход из аккаунта."""

    logout_requested = Signal()
    saved = Signal()

    def __init__(
        self,
        client: ClemaClient,
        *,
        demo: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._client = client
        self._demo = demo
        self.setObjectName("Settings")
        self.setWindowTitle("Настройки")
        self.setModal(True)
        self.setFixedWidth(500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(0)

        title = QLabel("Настройки")
        title.setObjectName("SettingsTitle")
        layout.addWidget(title)
        subtitle = QLabel("Подключение и аккаунт")
        subtitle.setObjectName("HintText")
        layout.addWidget(subtitle)

        layout.addSpacing(20)
        label = QLabel("АДРЕС СЕРВЕРА")
        label.setObjectName("FieldLabel")
        layout.addWidget(label)
        self._url = QLineEdit(client.server_url)
        self._url.setObjectName("Field")
        self._url.setPlaceholderText("wss://mandarin.im/ws")
        self._url.setEnabled(not demo)
        layout.addWidget(self._url)
        hint = QLabel(
            "Демо-режим использует локальный сервер."
            if demo
            else "WebSocket-адрес вида wss://host/ws (протокол CLEMA 2.0)."
        )
        hint.setObjectName("HintText")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        layout.addSpacing(14)
        self._ignore_ssl = QCheckBox("Не проверять сертификат TLS (для своих серверов)")
        self._ignore_ssl.setChecked(client.ignore_ssl)
        self._ignore_ssl.setEnabled(not demo)
        layout.addWidget(self._ignore_ssl)

        layout.addSpacing(18)
        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        layout.addWidget(divider)

        layout.addSpacing(16)
        user_id = client.user_id
        who = user_id if user_id else "неизвестен"
        session_id = client.session.get("session_id", "—")
        account = QLabel(f"Аккаунт: {who} · сессия {session_id}")
        account.setObjectName("HintText")
        account.setWordWrap(True)
        layout.addWidget(account)

        layout.addSpacing(18)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self._logout = QPushButton("Выйти из аккаунта")
        self._logout.setObjectName("Ghost")
        self._logout.setCursor(Qt.CursorShape.PointingHandCursor)
        self._logout.clicked.connect(self._on_logout)
        buttons.addWidget(self._logout, 0)
        buttons.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("Ghost")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel, 0)
        save = QPushButton("Сохранить")
        save.setObjectName("Primary")
        save.setCursor(Qt.CursorShape.PointingHandCursor)
        save.clicked.connect(self._on_save)
        buttons.addWidget(save, 0)
        layout.addLayout(buttons)

        layout.addSpacing(10)
        version = QLabel(f"Mandarin Desktop {__version__} · CLEMA 2.0 · Qt 6")
        version.setObjectName("HintText")
        layout.addWidget(version)

    def _on_save(self) -> None:
        url = self._url.text().strip()
        if not url.startswith(("ws://", "wss://")):
            self._url.setStyleSheet(f"border: 1px solid {theme.RED};")
            return
        self._url.setStyleSheet("")
        self.saved.emit()
        self.accept()

    def _on_logout(self) -> None:
        answer = QMessageBox.question(
            self,
            "Выход",
            "Выйти из аккаунта на этом устройстве?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.logout_requested.emit()
            self.accept()

    def values(self) -> dict[str, Any]:
        return {
            "server_url": self._url.text().strip(),
            "ignore_ssl": self._ignore_ssl.isChecked(),
        }


class NewChatDialog(QDialog):
    """Диалог открытия личного чата по ID пользователя."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Settings")
        self.setWindowTitle("Новый чат")
        self.setModal(True)
        self.setFixedWidth(420)
        self.user_id: int | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(0)

        title = QLabel("Новый чат")
        title.setObjectName("SettingsTitle")
        layout.addWidget(title)
        subtitle = QLabel("Введите ID пользователя Mandarin.")
        subtitle.setObjectName("HintText")
        layout.addWidget(subtitle)

        layout.addSpacing(18)
        self._field = QLineEdit()
        self._field.setObjectName("Field")
        self._field.setPlaceholderText("Например, 1001")
        self._field.returnPressed.connect(self._submit)
        layout.addWidget(self._field)

        self._error = QLabel("")
        self._error.setObjectName("ErrorText")
        self._error.setVisible(False)
        layout.addWidget(self._error)

        layout.addSpacing(14)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("Ghost")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        open_button = QPushButton("Открыть чат")
        open_button.setObjectName("Primary")
        open_button.clicked.connect(self._submit)
        buttons.addWidget(open_button)
        layout.addLayout(buttons)
        self._field.setFocus()

    def _submit(self) -> None:
        text = self._field.text().strip()
        if not text.isdigit() or int(text) <= 0:
            self._error.setText("ID — это положительное число")
            self._error.setVisible(True)
            return
        self.user_id = int(text)
        self.accept()


class MainWindow(QMainWindow):
    """Главное окно приложения."""

    logged_out = Signal()
    closed = Signal()

    def __init__(
        self, client: ClemaClient, store: ChatStore, demo: bool = False
    ) -> None:
        super().__init__()
        self._client = client
        self._store = store
        self._demo = demo
        self._current_id: str | None = None
        self._loaded: set[str] = set()

        self.setWindowTitle("Mandarin Desktop")
        self.setWindowIcon(icons.app_icon())
        self.resize(1240, 800)
        self.setMinimumSize(980, 640)

        central = QWidget()
        central.setObjectName("Root")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_sidebar(), 0)
        self.chat = ChatView(store)
        root.addWidget(self.chat, 1)

        self._wire()
        self._update_self()
        self._update_connection_state(client.state)

    # ------------------------------------------------------------------
    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(344)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 14, 14, 10)
        layout.setSpacing(10)

        header = QWidget()
        header.setObjectName("SidebarHeader")
        row = QHBoxLayout(header)
        row.setContentsMargins(6, 2, 2, 4)
        row.setSpacing(10)

        self._self_avatar = Avatar(44, "Вы")
        self._self_avatar.set_kind("direct")
        row.addWidget(self._self_avatar, 0)

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(1)
        self._self_name = ElidedLabel("Вы")
        self._self_name.setObjectName("SelfName")
        column.addWidget(self._self_name)
        self._self_status = QLabel("Mandarin Desktop")
        self._self_status.setObjectName("SelfStatus")
        column.addWidget(self._self_status)
        row.addLayout(column, 1)

        self._compose_button = IconButton(
            "compose", theme.ORANGE_DARK, 32, 18, "Новый чат"
        )
        self._settings_button = IconButton(
            "settings", theme.ORANGE_DARK, 32, 18, "Настройки"
        )
        self._logout_button = IconButton("logout", theme.ORANGE_DARK, 32, 18, "Выйти")
        row.addWidget(self._compose_button, 0)
        row.addWidget(self._settings_button, 0)
        row.addWidget(self._logout_button, 0)
        layout.addWidget(header)

        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Поиск по чатам")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(
            icons.icon("search", theme.MUTED, 16),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self.search.textChanged.connect(self._on_search)
        layout.addWidget(self.search)

        self.conversations = ConversationList(self._store)
        layout.addWidget(self.conversations, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(8, 4, 8, 2)
        footer.setSpacing(7)
        self._status_dot = StatusDot(8)
        footer.addWidget(self._status_dot, 0)
        self._connection_label = QLabel("Подключение…")
        self._connection_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 11px;")
        footer.addWidget(self._connection_label, 1)
        version = QLabel(f"v{__version__}")
        version.setStyleSheet("color: #C4B7AA; font-size: 10px;")
        footer.addWidget(version, 0)
        layout.addLayout(footer)

        return sidebar

    # ------------------------------------------------------------------
    def _wire(self) -> None:
        self.conversations.conversation_selected.connect(self.open_conversation)
        self.chat.send_requested.connect(self._on_send)
        self.chat.load_older_requested.connect(self._on_load_older)
        self.chat.typing_changed.connect(self._on_typing)
        self.chat.reconnect_requested.connect(self._client.reconnect_now)
        self.chat.notice.connect(lambda text: self.chat.flash_notice(text))

        self._compose_button.clicked.connect(self._open_new_chat)
        self._settings_button.clicked.connect(self._open_settings)
        self._logout_button.clicked.connect(self._open_settings)

        self._client.state_changed.connect(self._update_connection_state)
        self._client.notice.connect(lambda text: self.chat.flash_notice(text))

        self._store.self_changed.connect(self._update_self)
        self._store.messages_changed.connect(self._on_messages_changed)

        for sequence, slot in (
            (QKeySequence.StandardKey.Find, self._focus_search),
            (QKeySequence("Ctrl+N"), self._open_new_chat),
            (QKeySequence("Ctrl+,"), self._open_settings),
        ):
            shortcut = QShortcut(sequence, self)
            shortcut.activated.connect(slot)

    def _focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def _on_search(self, text: str) -> None:
        self.conversations.set_filter(text)

    @property
    def current_conversation_id(self) -> str | None:
        return self._current_id

    # ------------------------------------------------------------------
    def _update_self(self) -> None:
        name = self._store.self_name or "Вы"
        self._self_name.set_full_text(name)
        self._self_avatar.set_title(name)
        user_id = self._store.self_user_id
        self._self_status.setText(
            "в сети" if self._client.is_ready else "Mandarin Desktop"
        )
        if user_id:
            self._self_avatar.setToolTip(f"Ваш ID: {user_id}")

    def _update_connection_state(self, state: str) -> None:
        online = state in (STATE_READY, "online")
        self.chat.set_online(online)
        if state == STATE_READY:
            self._status_dot.set_color(theme.GREEN)
            self._connection_label.setText("Подключено · CLEMA 2.0")
            self._connection_label.setStyleSheet(
                f"color: {theme.MUTED}; font-size: 11px;"
            )
        elif state == STATE_RECONNECTING:
            self._status_dot.set_color(theme.ORANGE)
            self._connection_label.setText("Переподключение…")
            self._connection_label.setStyleSheet(
                f"color: {theme.ORANGE_DARK}; font-size: 11px; font-weight: 600;"
            )
        elif state == STATE_OFFLINE or state == "closed":
            self._status_dot.set_color(theme.RED)
            self._connection_label.setText("Нет соединения")
            self._connection_label.setStyleSheet(
                f"color: {theme.RED}; font-size: 11px; font-weight: 600;"
            )
        else:
            self._status_dot.set_color(theme.ORANGE_SOFT)
            self._connection_label.setText("Подключение…")
            self._connection_label.setStyleSheet(
                f"color: {theme.MUTED}; font-size: 11px;"
            )
        self._update_self()

    # ------------------------------------------------------------------
    def open_conversation(self, conversation_id: str) -> None:
        conversation = self._store.conversation(conversation_id)
        if conversation is None:
            return
        self._current_id = conversation_id
        self._store.set_active_conversation(conversation_id)
        self.conversations.select(conversation_id)
        self.chat.show_conversation(conversation)
        if conversation_id not in self._loaded:
            self._load_history(conversation_id)
        else:
            self._maybe_mark_read()

    def _load_history(
        self, conversation_id: str, *, older_than: str | None = None
    ) -> None:
        limit = 50

        def done(frame: Any) -> None:
            if frame.ok:
                messages = self._client_messages(frame)
                has_more = bool(frame.data.get("has_more"))
                if older_than:
                    self._store.prepend_messages(conversation_id, messages, has_more)
                    self.chat.set_loading_older(False)
                else:
                    self._store.set_messages(conversation_id, messages, has_more)
                    self._loaded.add(conversation_id)
                    if conversation_id == self._current_id:
                        self._maybe_mark_read()
            else:
                self.chat.set_loading_older(False)
                self.chat.flash_notice(frame.describe_error(), error=True)

        self._client.load_messages(
            conversation_id, before=older_than, limit=limit, callback=done
        )

    @staticmethod
    def _client_messages(frame: Any) -> list[Any]:
        from mandarin.clema.models import Message

        raw = frame.data.get("messages")
        return [
            Message.from_dict(item)
            for item in (raw if isinstance(raw, list) else [])
            if isinstance(item, dict)
        ]

    def _on_load_older(self) -> None:
        if not self._current_id:
            return
        messages = self._store.messages(self._current_id)
        if not messages:
            return
        self.chat.set_loading_older(True)
        self._load_history(self._current_id, older_than=messages[0].msg_id)

    # ------------------------------------------------------------------
    def _on_send(self, text: str) -> None:
        conversation_id = self._current_id
        if not conversation_id:
            return
        if not self._client.is_ready:
            self.chat.flash_notice(
                "Нет соединения — сообщение не отправлено.", error=True
            )
            self.chat.composer.set_text(text)
            return

        def done(frame: Any) -> None:
            if not frame.ok:
                self.chat.flash_notice(frame.describe_error(), error=True)
                self.chat.composer.set_text(text)

        self._client.send_text(conversation_id, text, callback=done)

    def _on_typing(self, typing: bool) -> None:
        if self._current_id and self._client.is_ready:
            self._client.set_typing(self._current_id, typing)

    def _on_messages_changed(self, conversation_id: str) -> None:
        if conversation_id != self._current_id:
            return
        if self.isActiveWindow():
            self._maybe_mark_read()

    def _maybe_mark_read(self) -> None:
        if not self._current_id or not self._client.is_ready:
            return
        messages = self._store.messages(self._current_id)
        if not messages:
            return
        last = messages[-1].msg_id
        conversation = self._store.conversation(self._current_id)
        if conversation is None:
            return
        if (
            conversation.read_through.isdigit()
            and last.isdigit()
            and int(last) <= int(conversation.read_through)
        ):
            return
        self._store.mark_read_local(self._current_id, last)
        self._client.mark_read(last)

    # ------------------------------------------------------------------
    def _open_settings(self) -> None:
        dialog = SettingsDialog(self._client, demo=self._demo, parent=self)
        dialog.saved.connect(lambda: self._apply_settings(dialog.values()))
        dialog.logout_requested.connect(self._do_logout)
        dialog.exec()

    def _apply_settings(self, values: dict[str, Any]) -> None:
        from mandarin import config

        old_url = self._client.server_url
        data = config.load_config()
        data["server_url"] = values["server_url"]
        data["ignore_ssl"] = bool(values["ignore_ssl"])
        config.save_config(data)
        self._client.configure(
            server_url=values["server_url"], ignore_ssl=bool(values["ignore_ssl"])
        )
        if values["server_url"] != old_url:
            self._client.reconnect_now()
        self.chat.flash_notice("Настройки сохранены")

    def _do_logout(self) -> None:
        from mandarin import config

        self._client.logout(forget=True)
        config.clear_auth()
        self._store.reset()
        self._loaded.clear()
        self._current_id = None
        self.logged_out.emit()

    def _open_new_chat(self) -> None:
        dialog = NewChatDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.user_id is None:
            return
        user_id = dialog.user_id

        def done(frame: Any) -> None:
            if not frame.ok:
                self.chat.flash_notice(frame.describe_error(), error=True)
                return
            raw = frame.data.get("conversation")
            if not isinstance(raw, dict):
                return
            conversation = self._store.upsert_conversation(raw)
            if conversation is not None:
                self._loaded.discard(conversation.conversation_id)
                self.open_conversation(conversation.conversation_id)

        self._client.get_conversation(user_id=user_id, callback=done)

    # ------------------------------------------------------------------
    def changeEvent(self, event: Any) -> None:  # type: ignore[override]
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.Type.ActivationChange:
            active = self.isActiveWindow()
            self._client.set_activity(active)
            if active:
                self._maybe_mark_read()
        super().changeEvent(event)

    def closeEvent(self, event: Any) -> None:  # type: ignore[override]
        self.closed.emit()
        super().closeEvent(event)

    def showEvent(self, event: Any) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._update_connection_state(self._client.state)

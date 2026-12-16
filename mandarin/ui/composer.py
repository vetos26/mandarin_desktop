"""Поле ввода сообщения с эмодзи, счётчиком и отправкой по Enter."""

from __future__ import annotations

import time
from typing import Any

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QTextCursor
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from mandarin import theme
from mandarin.ui import icons
from mandarin.ui.widgets import IconButton, repolish

MAX_LENGTH = 4096
TYPING_INTERVAL = 2.5

EMOJIS = (
    "😀",
    "😄",
    "😊",
    "🙂",
    "😉",
    "😍",
    "🤩",
    "😎",
    "🤔",
    "😅",
    "😂",
    "🥰",
    "😘",
    "😴",
    "😢",
    "😭",
    "😡",
    "🤯",
    "👍",
    "👎",
    "👏",
    "🙌",
    "🙏",
    "💪",
    "🔥",
    "❤️",
    "💛",
    "💚",
    "💙",
    "💜",
    "🎉",
    "🎁",
    "☕",
    "🍕",
    "✨",
    "🚀",
    "🌟",
    "✅",
    "❓",
    "🐱",
)


class _Input(QTextEdit):
    """QTextEdit, отправляющий сообщение по Enter (Shift+Enter — перенос)."""

    submitted = Signal()

    def keyPressEvent(self, event: Any) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class EmojiPicker(QFrame):
    picked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setStyleSheet(
            f"""
            EmojiPicker {{
                background: {theme.WHITE};
                border: 1px solid {theme.LINE_STRONG};
                border-radius: 14px;
            }}
            QPushButton {{
                border: none;
                border-radius: 9px;
                font-size: 19px;
                background: transparent;
            }}
            QPushButton:hover {{
                background: {theme.ORANGE_TINT};
            }}
            """
        )
        grid = QGridLayout(self)
        grid.setContentsMargins(10, 10, 10, 10)
        grid.setSpacing(2)
        columns = 8
        for index, emoji in enumerate(EMOJIS):
            button = QPushButton(emoji)
            button.setFixedSize(36, 36)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, value=emoji: self._choose(value)
            )
            grid.addWidget(button, index // columns, index % columns)

    def _choose(self, emoji: str) -> None:
        self.picked.emit(emoji)
        self.close()


class Composer(QWidget):
    """Нижняя панель чата."""

    send_requested = Signal(str)
    typing_changed = Signal(bool)
    notice = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._enabled = True
        self._last_typing = 0.0
        self._picker: EmojiPicker | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 6, 18, 12)
        outer.setSpacing(6)

        self._frame = QFrame()
        self._frame.setObjectName("Composer")
        frame_layout = QHBoxLayout(self._frame)
        frame_layout.setContentsMargins(10, 6, 8, 6)
        frame_layout.setSpacing(4)

        self._attach = IconButton(
            "attach", theme.MUTED, 34, 18, "Прикрепить файл — скоро"
        )
        self._attach.clicked.connect(
            lambda: self.notice.emit("Отправка файлов появится в следующей версии.")
        )
        frame_layout.addWidget(self._attach, 0, Qt.AlignmentFlag.AlignBottom)

        self._edit = _Input()
        self._edit.setObjectName("ComposerEdit")
        self._edit.setPlaceholderText("Написать сообщение…")
        self._edit.setAcceptRichText(False)
        self._edit.setTabChangesFocus(True)
        self._edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._edit.setFixedHeight(36)
        self._edit.setFrameShape(QFrame.Shape.NoFrame)
        self._edit.textChanged.connect(self._on_text_changed)
        self._edit.submitted.connect(self._submit)
        self._edit.installEventFilter(self)
        frame_layout.addWidget(self._edit, 1)

        self._emoji = IconButton("smile", theme.MUTED, 34, 18, "Эмодзи")
        self._emoji.clicked.connect(self._open_emoji)
        frame_layout.addWidget(self._emoji, 0, Qt.AlignmentFlag.AlignBottom)

        self._send = QPushButton()
        self._send.setObjectName("SendButton")
        self._send.setFixedSize(42, 42)
        self._send.setCursor(Qt.CursorShape.PointingHandCursor)
        send_icon = icons.icon("send", "#FFFFFF", 19)
        send_icon.addPixmap(
            icons.pixmap("send", "#E4C0A1", 19), QIcon.Mode.Disabled, QIcon.State.Off
        )
        self._send.setIcon(send_icon)
        self._send.setIconSize(QSize(19, 19))
        self._send.setToolTip("Отправить (Enter)")
        self._send.clicked.connect(self._submit)
        self._send.setEnabled(False)
        frame_layout.addWidget(self._send, 0, Qt.AlignmentFlag.AlignBottom)

        outer.addWidget(self._frame)

        hint_row = QHBoxLayout()
        hint_row.setContentsMargins(6, 0, 6, 0)
        hint_row.setSpacing(8)
        self._hint = QLabel("Enter — отправить · Shift+Enter — новая строка")
        self._hint.setObjectName("ComposerHint")
        hint_row.addWidget(self._hint, 1)
        self._counter = QLabel("")
        self._counter.setObjectName("CharCounter")
        self._counter.setVisible(False)
        hint_row.addWidget(self._counter, 0)
        outer.addLayout(hint_row)

    # ------------------------------------------------------------------
    def eventFilter(self, watched: Any, event: Any) -> bool:
        if watched is self._edit and event.type() in (
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            self._frame.setProperty(
                "focused", "true" if event.type() == QEvent.Type.FocusIn else "false"
            )
            repolish(self._frame)
        return super().eventFilter(watched, event)

    def _on_text_changed(self) -> None:
        text = self._edit.toPlainText()
        if len(text) > MAX_LENGTH:
            cursor_position = self._edit.textCursor().position()
            self._edit.blockSignals(True)
            self._edit.setPlainText(text[:MAX_LENGTH])
            cursor = self._edit.textCursor()
            cursor.setPosition(min(cursor_position, MAX_LENGTH))
            self._edit.setTextCursor(cursor)
            self._edit.blockSignals(False)
            text = text[:MAX_LENGTH]
        self._send.setEnabled(bool(text.strip()) and self._enabled)
        self._adjust_height()

        length = len(text)
        if length > 3400:
            self._counter.setText(f"{length} / {MAX_LENGTH}")
            self._counter.setStyleSheet(
                f"color: {theme.RED};"
                if length > MAX_LENGTH - 200
                else f"color: {theme.MUTED};"
            )
            self._counter.setVisible(True)
        else:
            self._counter.setVisible(False)

        if not self._enabled:
            return
        if text.strip():
            now = time.monotonic()
            if now - self._last_typing > TYPING_INTERVAL:
                self._last_typing = now
                self.typing_changed.emit(True)
        else:
            self.typing_changed.emit(False)

    def _adjust_height(self) -> None:
        document_height = self._edit.document().size().height()
        height = max(36, min(118, int(document_height) + 14))
        if height != self._edit.height():
            self._edit.setFixedHeight(height)

    def _submit(self) -> None:
        if not self._enabled:
            return
        text = self._edit.toPlainText().strip()
        if not text:
            return
        self._edit.clear()
        self.typing_changed.emit(False)
        self.send_requested.emit(text)

    def _open_emoji(self) -> None:
        if self._picker is not None:
            self._picker.close()
            self._picker = None
            return
        picker = EmojiPicker(self)
        picker.picked.connect(self._insert_emoji)
        picker.adjustSize()
        global_pos = self._emoji.mapToGlobal(QPoint(0, 0))
        picker.move(
            global_pos.x() - picker.width() + self._emoji.width(),
            global_pos.y() - picker.height() - 8,
        )
        picker.show()
        self._picker = picker

    def _insert_emoji(self, emoji: str) -> None:
        cursor = self._edit.textCursor()
        cursor.insertText(emoji)
        self._edit.setTextCursor(cursor)
        self._edit.setFocus()
        self._picker = None

    # ------------------------------------------------------------------
    def set_enabled_state(self, enabled: bool, reason: str = "") -> None:
        self._enabled = enabled
        self._edit.setReadOnly(not enabled)
        self._edit.setPlaceholderText(
            "Написать сообщение…" if enabled else (reason or "Писать здесь нельзя")
        )
        self._attach.setEnabled(enabled)
        self._emoji.setEnabled(enabled)
        self._send.setEnabled(enabled and bool(self._edit.toPlainText().strip()))
        self._hint.setText(
            "Enter — отправить · Shift+Enter — новая строка"
            if enabled
            else "Только чтение"
        )
        self._hint.setStyleSheet("" if enabled else f"color: {theme.MUTED};")

    def focus_input(self) -> None:
        self._edit.setFocus()

    def set_text(self, text: str) -> None:
        self._edit.setPlainText(text)
        self._edit.moveCursor(QTextCursor.MoveOperation.End)

    def text(self) -> str:
        return self._edit.toPlainText()

    def clear(self) -> None:
        self._edit.clear()

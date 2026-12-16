"""Экран входа: номер телефона и код подтверждения."""

from __future__ import annotations

import re
from typing import Any

from PySide6.QtCore import QRectF, QRegularExpression, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QPainter,
    QPixmap,
    QRegularExpressionValidator,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from mandarin import __version__, theme
from mandarin.ui import icons
from mandarin.ui.widgets import Spinner
from mandarin.utils import format_phone_input, normalize_phone

METHOD_TEXT = {
    "app": "Код отправлен в приложение Mandarin на ваши устройства.",
    "telegram": "Код отправлен в Telegram — в чат с кодами подтверждения.",
    "sms": "Код отправлен по SMS.",
    "fixed": "Демо-сервер выдаёт код локально — сообщение никуда не уходит.",
}

STATE_TEXT = {
    "sent": "отправлен",
    "delivered": "доставлен",
    "read": "прочитан",
    "failed": "не доставлен",
}


class _CodeCell(QLineEdit):
    back = Signal()
    typed = Signal(str)

    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Backspace and not self.text():
            self.back.emit()
            return
        text = event.text()
        if text and text.isdigit():
            self.typed.emit(text)
            return
        super().keyPressEvent(event)

    def insertFromMimeData(self, source: Any) -> None:  # type: ignore[override]
        digits = re.sub(r"\D", "", source.text() or "")
        if digits:
            self.typed.emit(digits)
            return
        super().insertFromMimeData(source)


class CodeInput(QWidget):
    """Поле кода из отдельных ячеек с автопереходом и вставкой."""

    completed = Signal(str)
    changed = Signal(str)

    def __init__(self, length: int = 6, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._length = max(1, min(8, length))
        self._cells: list[_CodeCell] = []
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)
        self._build()

    def _build(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._cells.clear()
        validator = QRegularExpressionValidator(QRegularExpression(r"\d?"), self)
        for position in range(self._length):
            cell = _CodeCell()
            cell.setObjectName("CodeCell")
            cell.setFixedSize(46, 56)
            cell.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.setMaxLength(1)
            cell.setValidator(validator)
            cell.back.connect(lambda index=position: self._focus_previous(index))
            cell.typed.connect(
                lambda digits, index=position: self._on_typed(index, digits)
            )
            self._layout.addWidget(cell)
            self._cells.append(cell)
        self._layout.addStretch(1)

    def set_length(self, length: int) -> None:
        length = max(1, min(8, int(length or 6)))
        if length != self._length:
            self._length = length
            self._build()

    def _on_typed(self, index: int, digits: str) -> None:
        position = index
        for char in digits:
            if position >= len(self._cells):
                break
            self._cells[position].setText(char)
            position += 1
        self.changed.emit(self.code())
        if all(cell.text() for cell in self._cells):
            self._cells[-1].setFocus()
            self.completed.emit(self.code())
            return
        focus_index = min(position, len(self._cells) - 1)
        self._cells[focus_index].setFocus()

    def _focus_previous(self, index: int) -> None:
        if index > 0:
            previous = self._cells[index - 1]
            previous.clear()
            previous.setFocus()

    def code(self) -> str:
        return "".join(cell.text() for cell in self._cells)

    def length(self) -> int:
        return len(self._cells)

    def clear(self) -> None:
        for cell in self._cells:
            cell.blockSignals(True)
            cell.clear()
            cell.blockSignals(False)
        if self._cells:
            self._cells[0].setFocus()
        self.changed.emit("")

    def focus_first(self) -> None:
        if self._cells:
            self._cells[0].setFocus()

    def setEnabled(self, enabled: bool) -> None:  # type: ignore[override]
        super().setEnabled(enabled)
        for cell in self._cells:
            cell.setEnabled(enabled)


class LoginView(QWidget):
    """Окно входа: слева оранжевая панель, справа форма."""

    request_code = Signal(str)
    submit_code = Signal(str)
    resend_requested = Signal()
    change_server_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Mandarin Desktop — вход")
        self.setMinimumSize(920, 600)
        self.resize(960, 620)
        self.setWindowIcon(icons.app_icon())

        self._verification_id = ""
        self._phone = ""
        self._resend_left = 0
        self._via: str | None = None
        self._busy = False
        self._demo = False

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_hero(), 0)
        root.addWidget(self._build_form(), 1)

        self._resend_timer = QTimer(self)
        self._resend_timer.setInterval(1000)
        self._resend_timer.timeout.connect(self._tick_resend)

    # ------------------------------------------------------------------
    def _build_hero(self) -> QWidget:
        hero = QWidget()
        hero.setObjectName("LoginHero")
        hero.setFixedWidth(392)

        layout = QVBoxLayout(hero)
        layout.setContentsMargins(38, 44, 38, 34)
        layout.setSpacing(0)
        layout.addStretch(1)

        logo = QLabel()
        logo.setPixmap(self._hero_logo(84))
        logo.setFixedSize(84, 84)
        layout.addWidget(logo)
        layout.addSpacing(22)

        title = QLabel("Mandarin")
        title.setObjectName("HeroTitle")
        layout.addWidget(title)

        subtitle = QLabel("Общение без границ")
        subtitle.setObjectName("HeroSubtitle")
        subtitle.setContentsMargins(0, 8, 0, 0)
        layout.addWidget(subtitle)

        layout.addSpacing(34)
        for text in (
            "Протокол CLEMA 2.0: личные чаты, группы и каналы",
            "Оранжево-белый интерфейс в фирменном стиле",
            "Мгновенная доставка, реакции и вложения",
        ):
            row = QHBoxLayout()
            row.setContentsMargins(0, 5, 0, 5)
            row.setSpacing(10)
            dot = QLabel()
            dot.setFixedSize(6, 6)
            dot.setStyleSheet("background: rgba(255,255,255,0.9); border-radius: 3px;")
            row.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
            label = QLabel(text)
            label.setWordWrap(True)
            label.setStyleSheet(
                "color: rgba(255,255,255,0.92); "
                "font-size: 12.5px; background: transparent;"
            )
            row.addWidget(label, 1)
            layout.addLayout(row)

        layout.addStretch(2)

        footer = QLabel(f"mandarin.im  ·  версия {__version__}")
        footer.setObjectName("HeroFooter")
        layout.addWidget(footer)
        return hero

    def _hero_logo(self, size: int) -> QPixmap:
        dpr = 2
        canvas = QPixmap(size * dpr, size * dpr)
        canvas.setDevicePixelRatio(dpr)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 60))
        painter.drawEllipse(QRectF(0, 0, size, size))
        painter.setBrush(QColor(255, 255, 255))
        inner = size * 0.78
        offset = (size - inner) / 2
        painter.drawEllipse(QRectF(offset, offset, inner, inner))
        logo = icons.logo_pixmap(int(inner * 0.72), dpr=2)
        painter.drawPixmap(
            int(size / 2 - logo.width() / dpr / 2),
            int(size / 2 - logo.height() / dpr / 2),
            logo,
        )
        painter.end()
        return canvas

    # ------------------------------------------------------------------
    def _build_form(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("Root")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(48, 36, 48, 28)
        layout.setSpacing(0)

        top = QHBoxLayout()
        top.addStretch(1)
        self._demo_badge = QLabel("ДЕМО-РЕЖИМ")
        self._demo_badge.setStyleSheet(
            f"background: {theme.ORANGE_TINT}; color: {theme.ORANGE_DEEP}; "
            "border-radius: 8px; padding: 3px 8px; font-size: 9.5px; font-weight: 700;"
        )
        self._demo_badge.setVisible(False)
        top.addWidget(self._demo_badge, 0)
        top.addSpacing(8)
        self._server_button = QPushButton("Сервер: mandarin.im")
        self._server_button.setObjectName("LinkButton")
        self._server_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._server_button.clicked.connect(self.change_server_requested.emit)
        top.addWidget(self._server_button, 0)
        layout.addLayout(top)

        layout.addStretch(1)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_phone_page())
        self._stack.addWidget(self._build_code_page())
        layout.addWidget(self._stack, 0)
        layout.addStretch(1)

        footer = QLabel("Mandarin Desktop · Qt 6 / Python · CLEMA 2.0")
        footer.setStyleSheet(f"color: {theme.MUTED}; font-size: 10.5px;")
        footer.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(footer)
        return panel

    def _build_phone_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        title = QLabel("Вход в Mandarin")
        title.setObjectName("StepTitle")
        layout.addWidget(title)

        subtitle = QLabel("Введите номер телефона — мы отправим код подтверждения.")
        subtitle.setObjectName("StepSubtitle")
        subtitle.setWordWrap(True)
        subtitle.setContentsMargins(0, 8, 0, 0)
        layout.addWidget(subtitle)

        layout.addSpacing(26)
        label = QLabel("НОМЕР ТЕЛЕФОНА")
        label.setObjectName("FieldLabel")
        layout.addWidget(label)

        self._phone_edit = QLineEdit()
        self._phone_edit.setObjectName("Field")
        self._phone_edit.setPlaceholderText("+7 916 123-45-67")
        self._phone_edit.setMaxLength(20)
        self._phone_edit.setClearButtonEnabled(True)
        self._phone_edit.textEdited.connect(self._on_phone_edited)
        self._phone_edit.returnPressed.connect(self._on_phone_submit)
        layout.addWidget(self._phone_edit)
        layout.addSpacing(8)

        self._phone_error = QLabel("")
        self._phone_error.setObjectName("ErrorText")
        self._phone_error.setWordWrap(True)
        self._phone_error.setVisible(False)
        layout.addWidget(self._phone_error)

        layout.addSpacing(16)
        self._phone_button = QPushButton("Получить код")
        self._phone_button.setObjectName("Primary")
        self._phone_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._phone_button.setMinimumHeight(46)
        self._phone_button.clicked.connect(self._on_phone_submit)
        layout.addWidget(self._phone_button)

        layout.addSpacing(14)
        hint = QLabel(
            "Номер нужен только для входа. Пароль не требуется — "
            "подтверждаем номер кодом."
        )
        hint.setObjectName("HintText")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._demo_hint_phone = QLabel("Демо: введите любой номер, код — 1234")
        self._demo_hint_phone.setStyleSheet(
            f"color: {theme.ORANGE_DARK}; font-size: 11.5px; font-weight: 600;"
        )
        self._demo_hint_phone.setVisible(False)
        self._demo_hint_phone.setWordWrap(True)
        layout.addWidget(self._demo_hint_phone)
        return page

    def _build_code_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._back_button = QPushButton("← Изменить номер")
        self._back_button.setObjectName("LinkButton")
        self._back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_button.clicked.connect(self.show_phone_step)
        layout.addWidget(self._back_button, 0, Qt.AlignmentFlag.AlignLeft)

        layout.addSpacing(10)
        title = QLabel("Введите код")
        title.setObjectName("StepTitle")
        layout.addWidget(title)

        self._code_subtitle = QLabel("")
        self._code_subtitle.setObjectName("StepSubtitle")
        self._code_subtitle.setWordWrap(True)
        self._code_subtitle.setContentsMargins(0, 8, 0, 0)
        layout.addWidget(self._code_subtitle)

        layout.addSpacing(22)
        self._code_input = CodeInput(6)
        self._code_input.completed.connect(self._on_code_complete)
        self._code_input.changed.connect(self._on_code_changed)
        layout.addWidget(self._code_input)
        layout.addSpacing(10)

        self._method_label = QLabel("")
        self._method_label.setObjectName("HintText")
        self._method_label.setWordWrap(True)
        layout.addWidget(self._method_label)

        self._code_error = QLabel("")
        self._code_error.setObjectName("ErrorText")
        self._code_error.setWordWrap(True)
        self._code_error.setVisible(False)
        layout.addWidget(self._code_error)

        layout.addSpacing(14)
        self._code_button = QPushButton("Войти")
        self._code_button.setObjectName("Primary")
        self._code_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._code_button.setMinimumHeight(46)
        self._code_button.setEnabled(False)
        self._code_button.clicked.connect(
            lambda: self._on_code_complete(self._code_input.code())
        )
        layout.addWidget(self._code_button)

        resend_row = QHBoxLayout()
        resend_row.setContentsMargins(0, 12, 0, 0)
        resend_row.setSpacing(8)
        self._resend_button = QPushButton("Отправить код ещё раз")
        self._resend_button.setObjectName("LinkButton")
        self._resend_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._resend_button.clicked.connect(self._on_resend_clicked)
        self._resend_button.setEnabled(False)
        resend_row.addWidget(self._resend_button, 0)
        self._resend_hint = QLabel("")
        self._resend_hint.setObjectName("HintText")
        resend_row.addWidget(self._resend_hint, 0)
        resend_row.addStretch(1)
        layout.addLayout(resend_row)

        self._demo_hint_code = QLabel("Демо-режим: код 1234")
        self._demo_hint_code.setStyleSheet(
            f"color: {theme.ORANGE_DARK}; font-size: 11.5px; font-weight: 600;"
        )
        self._demo_hint_code.setVisible(False)
        layout.addWidget(self._demo_hint_code)

        self._spinner = Spinner(18)
        holder = QHBoxLayout()
        holder.setContentsMargins(0, 8, 0, 0)
        holder.addWidget(self._spinner, 0)
        holder.addStretch(1)
        layout.addLayout(holder)
        return page

    # ------------------------------------------------------------------
    # Публичное API
    # ------------------------------------------------------------------
    def next_via(self) -> str | None:
        return self._via

    # Небольшие помощники для автотестов и скриптов со скриншотами
    def fill_phone(self, phone: str) -> None:
        self._phone_edit.setText(format_phone_input(phone))

    def press_send_code(self) -> None:
        self._on_phone_submit()

    def fill_code(self, code: str) -> None:
        self._code_input.clear()
        self._code_input._on_typed(0, code)

    def set_demo(self, demo: bool) -> None:
        self._demo = demo
        self._demo_badge.setVisible(demo)
        self._demo_hint_phone.setVisible(demo)
        self._demo_hint_code.setVisible(demo)

    def set_server(self, url: str) -> None:
        host = re.sub(r"^wss?://", "", url).split("/")[0]
        self._server_button.setText(f"Сервер: {host}")

    def set_busy(self, busy: bool, text: str = "") -> None:
        self._busy = busy
        self._phone_button.setEnabled(not busy)
        self._phone_edit.setEnabled(not busy)
        self._code_button.setEnabled(
            not busy and len(self._code_input.code()) == self._code_input.length()
        )
        self._code_input.setEnabled(not busy)
        self._back_button.setEnabled(not busy and self._stack.currentIndex() == 1)
        if busy:
            self._phone_button.setText(text or "Подождите…")
            if text:
                self._code_button.setText(text)
            self._spinner.start()
        else:
            self._phone_button.setText("Получить код")
            self._code_button.setText("Войти")
            self._spinner.stop()
            self._update_resend_button()

    def show_error(self, message: str) -> None:
        self.set_busy(False)
        if self._stack.currentIndex() == 0:
            self._phone_error.setText(message)
            self._phone_error.setVisible(bool(message))
        else:
            self._code_error.setText(message)
            self._code_error.setVisible(bool(message))
            self._code_input.focus_first()

    def clear_errors(self) -> None:
        self._phone_error.setVisible(False)
        self._code_error.setVisible(False)

    def _on_code_changed(self, code: str) -> None:
        self._code_button.setEnabled(
            len(code) == self._code_input.length() and not self._busy
        )

    def show_phone_step(self) -> None:
        self._stack.setCurrentIndex(0)
        self.set_busy(False)
        self.clear_errors()
        self._resend_timer.stop()
        self._phone_edit.setFocus()

    def show_code_step(self, data: dict[str, Any], phone: str) -> None:
        self._phone = phone
        self._verification_id = str(data.get("verification_id") or "")
        self._stack.setCurrentIndex(1)
        self.clear_errors()
        self.set_busy(False)
        self._code_input.set_length(int(data.get("code_length") or 6))
        self._code_input.clear()
        self._code_input.setEnabled(True)
        self._code_subtitle.setText(
            f"Код отправлен на номер {format_phone_input(phone) or phone}"
        )
        self._apply_code_state(data)
        self._start_resend(int(data.get("resend_in") or 60), data.get("next"))
        self._code_input.focus_first()

    def update_code_state(self, data: dict[str, Any]) -> None:
        self._apply_code_state(data)

    def _apply_code_state(self, data: dict[str, Any]) -> None:
        sent_to = str(data.get("sent_to") or "")
        method = METHOD_TEXT.get(sent_to)
        if method is None and sent_to:
            method = "Код отправлен."
        state = str(data.get("state") or "")
        if state == "failed":
            method = "Не удалось доставить код — попробуйте другой способ входа."
        devices = data.get("devices")
        extra = ""
        if isinstance(devices, list) and devices:
            extra = " Устройства: " + ", ".join(str(item) for item in devices[:3])
            more = int(data.get("more_devices") or 0)
            if more:
                extra += f" и ещё {more}"
        text = " ".join(part for part in (method, extra) if part)
        self._method_label.setText(text)
        self._via = str(data["next"]) if data.get("next") else None

    # ------------------------------------------------------------------
    # Внутреннее
    # ------------------------------------------------------------------
    def _on_phone_edited(self, text: str) -> None:
        formatted = format_phone_input(text)
        if formatted != text:
            self._phone_edit.blockSignals(True)
            self._phone_edit.setText(formatted)
            self._phone_edit.setCursorPosition(len(formatted))
            self._phone_edit.blockSignals(False)
        self._phone_error.setVisible(False)

    def _on_phone_submit(self) -> None:
        if self._busy:
            return
        normalized = normalize_phone(self._phone_edit.text())
        if not normalized or len(normalized) < 9:
            self.show_error("Введите номер в формате +7 916 123-45-67")
            return
        self.clear_errors()
        self.set_busy(True, "Отправляем код…")
        self.request_code.emit(normalized)

    def _on_code_complete(self, code: str) -> None:
        if self._busy:
            return
        code = re.sub(r"\D", "", code)
        if len(code) < 3:
            self.show_error("Введите код из сообщения")
            return
        self.clear_errors()
        self.set_busy(True, "Входим…")
        self.submit_code.emit(code)

    def _on_resend_clicked(self) -> None:
        if self._resend_left > 0:
            return
        self.clear_errors()
        self._resend_button.setEnabled(False)
        self._resend_hint.setText("Отправляем…")
        self.resend_requested.emit()

    def _start_resend(self, seconds: int, via: str | None) -> None:
        self._via = via
        self._resend_left = max(0, int(seconds))
        self._resend_timer.start()
        self._update_resend_button()

    def _tick_resend(self) -> None:
        if self._resend_left > 0:
            self._resend_left -= 1
        self._update_resend_button()
        if self._resend_left <= 0:
            self._resend_timer.stop()

    def _update_resend_button(self) -> None:
        if self._resend_left > 0:
            minutes, seconds = divmod(self._resend_left, 60)
            self._resend_button.setEnabled(False)
            self._resend_hint.setText(f"через {minutes}:{seconds:02d}")
        else:
            self._resend_button.setEnabled(not self._busy)
            if self._stack.currentIndex() == 1:
                self._resend_hint.setText("")
            else:
                self._resend_hint.setText("")

    def resizeEvent(self, event: Any) -> None:  # type: ignore[override]
        super().resizeEvent(event)

    def showEvent(self, event: Any) -> None:  # type: ignore[override]
        super().showEvent(event)
        screen = (
            QGuiApplication.screenAt(self.geometry().center())
            or QGuiApplication.primaryScreen()
        )
        if screen is not None and not self.isMaximized():
            geometry = screen.availableGeometry()
            if not geometry.contains(self.frameGeometry()):
                self.move(
                    geometry.center().x() - self.width() // 2,
                    geometry.center().y() - self.height() // 2,
                )
        self._phone_edit.setFocus()

    def sizeHint(self) -> QSize:
        return QSize(960, 620)

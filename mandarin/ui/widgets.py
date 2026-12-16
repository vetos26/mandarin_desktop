"""Базовые элементы интерфейса: аватар, кнопки-иконки, бейджи, спиннер."""

from __future__ import annotations

import zlib
from typing import Any

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy, QWidget

from mandarin import theme
from mandarin.ui import icons
from mandarin.utils import initials

_AVATAR_GRADIENTS = (
    ("#FFB067", "#FF7A00"),
    ("#FFC48A", "#F2600C"),
    ("#FF9A57", "#E2560F"),
    ("#FFD1A8", "#FF8A1A"),
    ("#FFA978", "#D94F00"),
    ("#FFC98F", "#E86A00"),
)


class Avatar(QWidget):
    """Круглый аватар с инициалами, иконкой канала и индикатором «в сети»."""

    def __init__(
        self,
        size: int = 48,
        title: str = "",
        kind: str = "direct",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._title = title or "?"
        self._kind = kind
        self._online: bool | None = None
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_title(self, title: str) -> None:
        if title != self._title:
            self._title = title or "?"
            self.update()

    def set_kind(self, kind: str) -> None:
        if kind != self._kind:
            self._kind = kind
            self.update()

    def set_online(self, online: bool | None) -> None:
        if online != self._online:
            self._online = online
            self.update()

    def _gradient(self) -> tuple[QColor, QColor]:
        seed = zlib.crc32(self._title.encode("utf-8")) % len(_AVATAR_GRADIENTS)
        start, end = _AVATAR_GRADIENTS[seed]
        return QColor(start), QColor(end)

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(0, 0, self._size, self._size)
        start, end = self._gradient()
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, start)
        gradient.setColorAt(1.0, end)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(rect)

        if self._kind == "channel":
            color = "#FFFFFF"
            font = QFont(theme.font_family())
            font.setPixelSize(int(self._size * 0.5))
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(QPen(QColor(color)))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "#")
        else:
            font = QFont(theme.font_family())
            font.setPixelSize(max(10, int(self._size * 0.34)))
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(QPen(QColor("#FFFFFF")))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, initials(self._title))

        if self._online is not None:
            diameter = max(9.0, self._size * 0.26)
            dot = QRectF(
                self._size - diameter - 1.5,
                self._size - diameter - 1.5,
                diameter,
                diameter,
            )
            painter.setBrush(QColor(theme.WHITE))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(dot.adjusted(-1.5, -1.5, 1.5, 1.5))
            painter.setBrush(QColor(theme.GREEN if self._online else "#C9BDB2"))
            painter.drawEllipse(dot)

    def sizeHint(self) -> QSize:
        return QSize(self._size, self._size)


class IconButton(QPushButton):
    """Квадратная кнопка с векторной иконкой."""

    def __init__(
        self,
        name: str,
        color: str = theme.MUTED,
        size: int = 36,
        icon_size: int = 20,
        tooltip: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._name = name
        self._color = color
        self._icon_size = icon_size
        self.setObjectName("IconButton")
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(icon_size, icon_size))
        self.setFlat(True)
        if tooltip:
            self.setToolTip(tooltip)
        self._apply_icon()

    def _apply_icon(self) -> None:
        self.setIcon(icons.icon(self._name, self._color, self._icon_size))

    def set_icon(self, name: str, color: str | None = None) -> None:
        self._name = name
        if color:
            self._color = color
        self._apply_icon()


class ElidedLabel(QLabel):
    """QLabel, который аккуратно обрезает длинный текст по ширине."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)
        self.setToolTip(text)

    def set_full_text(self, text: str) -> None:
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._refresh()

    def full_text(self) -> str:
        return self._full_text

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self) -> None:
        width = max(20, self.width() - 2)
        metrics: QFontMetrics = self.fontMetrics()
        elided = metrics.elidedText(self._full_text, Qt.TextElideMode.ElideRight, width)
        if elided != self.text():
            super().setText(elided)


class Badge(QLabel):
    """Оранжевый счётчик непрочитанных."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Badge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setVisible(False)

    def set_count(self, count: int) -> None:
        if count <= 0:
            self.setVisible(False)
            return
        self.setText("99+" if count > 99 else str(count))
        self.setVisible(True)


class MentionBadge(QLabel):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MentionBadge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setVisible(False)

    def set_count(self, count: int) -> None:
        if count <= 0:
            self.setVisible(False)
            return
        self.setText(f"@{count}")
        self.setVisible(True)


class Spinner(QWidget):
    """Маленький вращающийся индикатор загрузки."""

    def __init__(
        self, size: int = 18, color: str = theme.ORANGE, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._color = color
        self._angle = 0
        self.setFixedSize(size, size)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def start(self) -> None:
        self.show()
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self.hide()

    def _tick(self) -> None:
        self._angle = (self._angle + 8) % 360
        self.update()

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(
            QColor(self._color), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
        )
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        margin = 3.0
        rect = QRectF(margin, margin, self._size - margin * 2, self._size - margin * 2)
        painter.drawArc(rect, int(-self._angle * 16), 120 * 16)


class Divider(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(f"background: {theme.LINE};")


class StatusDot(QWidget):
    """Цветная точка состояния соединения."""

    def __init__(self, size: int = 8, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = QColor(theme.GREEN)
        self.setFixedSize(size, size)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(QRectF(0, 0, self.width(), self.height()))


def repolish(widget: QWidget) -> None:
    """Переприменяет QSS после изменения динамических свойств."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class ClickableWidget(QWidget):
    """Прозрачный контейнер с сигналом нажатия."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

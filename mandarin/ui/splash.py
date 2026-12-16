"""Загрузочный экран: логотип, прогресс и статусы запуска."""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from mandarin import __version__, theme
from mandarin.ui import icons


class SplashScreen(QWidget):
    """Небольшое безрамочное окно с анимацией загрузки."""

    finished = Signal()

    WIDTH = 480
    HEIGHT = 330

    def __init__(self) -> None:
        super().__init__(
            None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setWindowTitle("Mandarin Desktop")

        self._status = "Запуск…"
        self._target = 0.12
        self._shown_progress = 0.0
        self._indeterminate = True
        self._finished = False
        self._started_at = time.monotonic()
        self._logo = icons.logo_pixmap(96, dpr=2)

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(240)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._center_on_screen()

    # ------------------------------------------------------------------
    def _center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        self.move(
            geometry.center().x() - self.WIDTH // 2,
            geometry.center().y() - self.HEIGHT // 2,
        )

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._timer.start()
        self._fade.start()

    # ------------------------------------------------------------------
    def set_status(self, text: str) -> None:
        if text and text != self._status:
            self._status = text
            self.update()

    def set_progress(self, value: float) -> None:
        """0…1 — определённый прогресс; вызывает плавное догоняние."""
        self._indeterminate = False
        self._target = max(0.0, min(1.0, value))

    def finish(self, then: Callable[[], None] | None = None) -> None:
        """Завершает загрузку: прогресс до 100 %, затем плавное исчезновение."""
        if self._finished:
            return
        self._finished = True
        self.set_status("Готово")
        self.set_progress(1.0)

        def complete() -> None:
            self._fade.stop()
            self._fade.setStartValue(self.windowOpacity())
            self._fade.setEndValue(0.0)
            self._fade.setDuration(260)

            def hide_and_close() -> None:
                self._timer.stop()
                self.hide()
                self.close()
                if then is not None:
                    then()
                self.finished.emit()

            self._fade.finished.connect(hide_and_close)
            self._fade.start()

        QTimer.singleShot(420, complete)

    def _tick(self) -> None:
        # Плавно подтягиваем отображаемый прогресс к целевому
        delta = self._target - self._shown_progress
        if abs(delta) > 0.002:
            self._shown_progress += delta * 0.12
        else:
            self._shown_progress = self._target
        self.update()

    # ------------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        card = QRectF(1, 1, self.WIDTH - 2, self.HEIGHT - 2)
        path = QPainterPath()
        path.addRoundedRect(card, 26, 26)

        background = QLinearGradient(card.topLeft(), card.bottomRight())
        background.setColorAt(0.0, QColor("#FFFFFF"))
        background.setColorAt(0.55, QColor("#FFFAF5"))
        background.setColorAt(1.0, QColor("#FFF3E7"))
        painter.fillPath(path, background)
        painter.setPen(QPen(QColor("#F4E6D8"), 1))
        painter.drawPath(path)

        center = QPointF(self.WIDTH / 2, 108)
        glow = QRadialGradient(center, 86)
        glow.setColorAt(0.0, QColor(255, 122, 0, 34))
        glow.setColorAt(1.0, QColor(255, 122, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, 86, 86)

        # Тонкое кольцо и вращающаяся дуга вокруг логотипа
        phase = (time.monotonic() - self._started_at) * 90.0
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 122, 0, 32), 2))
        painter.drawEllipse(center, 68, 68)
        painter.setPen(
            QPen(
                QColor(255, 122, 0, 150),
                2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
        )
        arc_rect = QRectF(center.x() - 68, center.y() - 68, 136, 136)
        painter.drawArc(arc_rect, int(-phase * 16) % (360 * 16), 64 * 16)

        painter.drawPixmap(
            int(center.x() - 48),
            int(center.y() - 48),
            self._logo,
        )

        title_font = QFont(theme.font_family())
        title_font.setPixelSize(27)
        title_font.setWeight(QFont.Weight.DemiBold)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.4)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.INK))
        painter.drawText(
            QRectF(0, 176, self.WIDTH, 36),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            "Mandarin",
        )

        subtitle_font = QFont(theme.font_family())
        subtitle_font.setPixelSize(11)
        subtitle_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        painter.setFont(subtitle_font)
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(
            QRectF(0, 210, self.WIDTH, 18),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            "DESKTOP  ·  CLEMA 2.0",
        )

        # Полоса прогресса
        track = QRectF(120, 246, self.WIDTH - 240, 6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#F6E9DC"))
        painter.drawRoundedRect(track, 3, 3)

        fill = QPainterPath()
        clip = QPainterPath()
        clip.addRoundedRect(track.adjusted(-1, -1, 1, 1), 4, 4)
        if self._indeterminate:
            width = 86.0
            phase = (time.monotonic() * 0.55) % 1.0
            x = track.left() - width + (track.width() + width) * phase
            chunk = QRectF(x, track.top(), width, track.height())
            fill.addRoundedRect(chunk, 3, 3)
        else:
            width = max(6.0, track.width() * self._shown_progress)
            fill.addRoundedRect(
                QRectF(track.left(), track.top(), width, track.height()), 3, 3
            )

        gradient = QLinearGradient(track.topLeft(), track.topRight())
        gradient.setColorAt(0.0, QColor("#FFA64D"))
        gradient.setColorAt(1.0, QColor(theme.ORANGE_DARK))
        painter.setClipPath(clip)
        painter.fillPath(fill, gradient)
        painter.setClipping(False)

        status_font = QFont(theme.font_family())
        status_font.setPixelSize(11)
        painter.setFont(status_font)
        painter.setPen(QColor(theme.INK_SOFT))
        painter.drawText(
            QRectF(0, 268, self.WIDTH, 18),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            self._status,
        )

        foot_font = QFont(theme.font_family())
        foot_font.setPixelSize(9)
        painter.setFont(foot_font)
        painter.setPen(QColor("#BCAF9F"))
        painter.drawText(
            QRectF(28, self.HEIGHT - 34, 200, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "mandarin.im",
        )
        painter.drawText(
            QRectF(self.WIDTH - 228, self.HEIGHT - 34, 200, 16),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"версия {__version__}",
        )
        painter.end()

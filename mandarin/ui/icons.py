"""Векторные иконки и логотип, рисуемые в рантайме (без бинарных ресурсов)."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer

# Каждая иконка — набор контуров в viewBox 24×24; {c} подставляется цветом.
_PATHS: dict[str, str] = {
    "send": '<path d="M21 3 10.6 13.4M21 3l-6.7 18-3.7-7.6L3 9.7 21 3Z"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m16.4 16.4 4.1 4.1"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "compose": '<path d="M4 20h4L20.5 7.5a2.8 2.8 0 0 0-4-4L4 16v4Z"/><path d="m14.5 5.5 4 4"/>',
    "settings": '<path d="M4 7h9M19 7h1M4 17h5M15 17h5"/><circle cx="16" cy="7" r="2.4"/><circle cx="12" cy="17" r="2.4"/>',
    "logout": '<path d="M10 21H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    "phone": '<path d="M6.4 3h3l1.6 4-2 1.4a12.4 12.4 0 0 0 6.6 6.6L17 13l4 1.6v3a2.4 2.4 0 0 1-2.5 2.4A16.9 16.9 0 0 1 3.6 5.5 2.4 2.4 0 0 1 6.4 3Z"/>',
    "attach": '<path d="M20 11.6 12.2 19.4a4.3 4.3 0 0 1-6.1-6.1L14.4 5a3 3 0 1 1 4.3 4.3l-8.1 8.2a1.8 1.8 0 0 1-2.5-2.6l7.5-7.5"/>',
    "smile": '<circle cx="12" cy="12" r="9"/><path d="M8.3 14.4a4.6 4.6 0 0 0 7.4 0"/><path d="M9 9.4v.6M15 9.4v.6"/>',
    "check": '<path d="m4.5 12.6 4.8 4.8L19.8 6.9"/>',
    "checks": '<path d="m2.4 12.7 4.6 4.6L17.5 7"/><path d="m9.4 15.6 1.7 1.7L21.6 7"/>',
    "close": '<path d="m6 6 12 12M18 6 6 18"/>',
    "chevron_left": '<path d="m14.5 5.5-7 6.5 7 6.5"/>',
    "chevron_down": '<path d="m5.5 9 6.5 7 6.5-7"/>',
    "refresh": '<path d="M20.2 12a8.2 8.2 0 1 1-2.4-5.8"/><path d="M20.4 4.2v5h-5"/>',
    "message": '<path d="M4.2 5.6h15.6v10.3h-8.9l-6.7 4.6V5.6Z"/>',
    "hash": '<path d="M9.5 3 7.4 21M16.6 3l-2.1 18M3.8 9h16.4M3 15h16.4"/>',
    "users": '<circle cx="9" cy="8.4" r="3.5"/><path d="M2.8 20a6.2 6.2 0 0 1 12.4 0"/><path d="M16.2 5.2a3.4 3.4 0 0 1 0 6.4M17.5 20a6.2 6.2 0 0 0-1.7-4.3"/>',
    "arrow_down": '<path d="M12 4v15M5.5 12.5 12 19l6.5-6.5"/>',
    "edit": '<path d="M4 20h4L20.5 7.5a2.8 2.8 0 0 0-4-4L4 16v4Z"/>',
    "trash": '<path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.6v.6"/>',
    "wifi_off": '<path d="M3 3l18 18M8.5 13.5a5 5 0 0 1 7 0M5 10a10.5 10.5 0 0 1 4-2.4M15 7.8a10.5 10.5 0 0 1 4 2.2M12 18.5v.5"/>',
    "qr": '<path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h3v3h-3zM19 14h1M14 19h3M19 19v1"/>',
}

_SVG_TEMPLATE = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="{size}" height="{size}" '
    'fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" '
    'stroke-linejoin="round">{paths}</svg>'
)


@lru_cache(maxsize=256)
def pixmap(name: str, color: str = "#FF7A00", size: int = 20, dpr: int = 2) -> QPixmap:
    """Возвращает отрисованную иконку с учётом плотности пикселей экрана."""
    paths = _PATHS.get(name)
    if paths is None:
        raise KeyError(f"Неизвестная иконка: {name}")
    svg = _SVG_TEMPLATE.format(size=size, color=color, stroke=1.8, paths=paths)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    canvas = QPixmap(size * dpr, size * dpr)
    canvas.setDevicePixelRatio(dpr)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return canvas


def icon(name: str, color: str = "#FF7A00", size: int = 20) -> QIcon:
    return QIcon(pixmap(name, color, size))


def logo_pixmap(size: int = 96, background: str = "#FF7A00", dpr: int = 2) -> QPixmap:
    """Логотип: оранжевый скруглённый квадрат с белым облаком сообщения."""
    canvas = QPixmap(size * dpr, size * dpr)
    canvas.setDevicePixelRatio(dpr)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    rect = QRectF(0, 0, size, size)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor("#FF9A3D"))
    gradient.setColorAt(0.55, QColor(background))
    gradient.setColorAt(1.0, QColor("#E05F00"))
    path = QPainterPath()
    path.addRoundedRect(rect, size * 0.28, size * 0.28)
    painter.fillPath(path, gradient)

    # Белое облако сообщения
    bubble = QRectF(size * 0.22, size * 0.26, size * 0.56, size * 0.44)
    bubble_path = QPainterPath()
    bubble_path.addRoundedRect(bubble, size * 0.14, size * 0.14)
    tail = QPainterPath()
    tail.moveTo(size * 0.34, bubble.bottom() - size * 0.02)
    tail.lineTo(size * 0.32, size * 0.79)
    tail.lineTo(size * 0.48, bubble.bottom() - size * 0.02)
    tail.closeSubpath()
    painter.fillPath(bubble_path.united(tail), QColor("#FFFFFF"))

    # Три точки
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(background))
    radius = size * 0.045
    for index in (-1, 0, 1):
        center = QPointF(size * 0.5 + index * size * 0.11, size * 0.48)
        painter.drawEllipse(center, radius, radius)
    painter.end()
    return canvas


def app_icon() -> QIcon:
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        result.addPixmap(logo_pixmap(size, dpr=1))
    return result


def rounded_pixmap(pixmap_in: QPixmap, size: int, radius: float) -> QPixmap:
    """Обрезает картинку по скруглённому прямоугольнику (для превью аватарок)."""
    canvas = QPixmap(size, size)
    canvas.setDevicePixelRatio(pixmap_in.devicePixelRatio())
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, size, size, pixmap_in)
    painter.end()
    return canvas


def draw_spinner(
    painter: QPainter,
    center: QPointF,
    radius: float,
    angle: int,
    color: str = "#FF7A00",
) -> None:
    """Дуга загрузки — используется на экране сплэша."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(
        QColor(color),
        max(2.0, radius * 0.22),
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    rect = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
    painter.drawArc(rect, int(angle * 16), 260 * 16)
    painter.restore()

"""Оформление Mandarin Desktop: оранжево-белая палитра, шрифты и QSS-тема."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# --------------------------------------------------------------------------
# Палитра
# --------------------------------------------------------------------------
ORANGE = "#FF7A00"
ORANGE_DARK = "#E26500"
ORANGE_DEEP = "#C95300"
ORANGE_SOFT = "#FFAF63"
ORANGE_TINT = "#FFF1E4"
ORANGE_MIST = "#FFF8F3"

WHITE = "#FFFFFF"
INK = "#241A12"
INK_SOFT = "#4C4037"
MUTED = "#96897D"
LINE = "#F2E4D7"
LINE_STRONG = "#E8D5C4"

CHAT_BG = "#FFFBF7"
GREEN = "#23A45C"
RED = "#E04B4B"

FONT_CANDIDATES = (
    "Inter",
    "SF Pro Text",
    "Segoe UI",
    "Roboto",
    "Noto Sans",
    "PT Sans",
    "DejaVu Sans",
)


def font_family() -> str:
    """Первый доступный в системе шрифт из списка предпочтений."""
    families = set(QFontDatabase.families())
    for name in FONT_CANDIDATES:
        if name in families:
            return name
    return QApplication.font().family()


def ui_font(size: float = 10.0, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont(font_family())
    font.setPointSizeF(size)
    font.setWeight(weight)
    return font


def qcolor(value: str, alpha: int | None = None) -> QColor:
    color = QColor(value)
    if alpha is not None:
        color.setAlpha(alpha)
    return color


def stylesheet() -> str:
    """QSS собирается лениво: до создания QApplication нет таблицы шрифтов."""
    return f"""
* {{
    font-family: "{font_family()}";
    outline: none;
}}

QWidget {{
    color: {INK};
    font-size: 13px;
}}

QMainWindow, QDialog, QWidget#Root {{
    background: {WHITE};
}}

QToolTip {{
    background: {INK};
    color: {WHITE};
    border: none;
    border-radius: 6px;
    padding: 6px 9px;
    font-size: 12px;
}}

/* ------------------------------------------------------------------ */
/* Боковая панель                                                      */
/* ------------------------------------------------------------------ */
QFrame#Sidebar {{
    background: {ORANGE_MIST};
    border-right: 1px solid {LINE};
}}

QWidget#SidebarHeader {{
    background: transparent;
}}

QLabel#SelfName {{
    font-size: 14.5px;
    font-weight: 600;
    color: {INK};
}}

QLabel#SelfStatus {{
    font-size: 11.5px;
    color: {MUTED};
}}

QLineEdit#Search {{
    background: {WHITE};
    border: 1px solid {LINE};
    border-radius: 13px;
    padding: 8px 12px 8px 36px;
    font-size: 13px;
    color: {INK};
    selection-background-color: {ORANGE_SOFT};
}}

QLineEdit#Search:focus {{
    border: 1px solid {ORANGE_SOFT};
    background: {WHITE};
}}

QLineEdit#Search::placeholder {{
    color: {MUTED};
}}

QScrollArea#ConversationScroll {{
    background: transparent;
    border: none;
}}

QWidget#ConversationCanvas {{
    background: transparent;
}}

QWidget#ConversationRow {{
    background: transparent;
    border: none;
    border-radius: 14px;
}}

QWidget#ConversationRow:hover {{
    background: rgba(255, 122, 0, 0.07);
}}

QWidget#ConversationRow[selected="true"] {{
    background: {WHITE};
    border: 1px solid {LINE};
}}

QLabel#RowTitle {{
    font-size: 13.5px;
    font-weight: 600;
    color: {INK};
}}

QLabel#RowPreview {{
    font-size: 12px;
    color: {MUTED};
}}

QLabel#RowTime {{
    font-size: 10.5px;
    color: {MUTED};
}}

QLabel#RowTime[unread="true"] {{
    color: {ORANGE_DARK};
    font-weight: 600;
}}

QLabel#Badge {{
    background: {ORANGE};
    color: {WHITE};
    border-radius: 9px;
    font-size: 10.5px;
    font-weight: 700;
    padding: 1px 6px;
    min-width: 12px;
}}

QLabel#MentionBadge {{
    background: {ORANGE_TINT};
    color: {ORANGE_DARK};
    border-radius: 9px;
    font-size: 10.5px;
    font-weight: 700;
    padding: 1px 5px;
}}

QLabel#SectionTitle {{
    font-size: 11px;
    font-weight: 700;
    color: {MUTED};
    letter-spacing: 0.6px;
}}

QLabel#EmptyList {{
    color: {MUTED};
    font-size: 12.5px;
    padding: 24px 12px;
}}

/* ------------------------------------------------------------------ */
/* Кнопки                                                             */
/* ------------------------------------------------------------------ */
QPushButton {{
    border: none;
    background: transparent;
}}

QPushButton#Primary {{
    background: {ORANGE};
    color: {WHITE};
    border-radius: 13px;
    padding: 11px 22px;
    font-size: 13.5px;
    font-weight: 600;
}}

QPushButton#Primary:hover {{
    background: #FF8A1A;
}}

QPushButton#Primary:pressed {{
    background: {ORANGE_DARK};
}}

QPushButton#Primary:disabled {{
    background: {ORANGE_SOFT};
    color: rgba(255, 255, 255, 0.85);
}}

QPushButton#Ghost {{
    background: {WHITE};
    color: {ORANGE_DARK};
    border: 1px solid {LINE_STRONG};
    border-radius: 13px;
    padding: 10px 18px;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#Ghost:hover {{
    border-color: {ORANGE_SOFT};
    background: {ORANGE_TINT};
}}

QPushButton#LinkButton {{
    color: {ORANGE_DARK};
    font-size: 12.5px;
    font-weight: 600;
    padding: 2px;
}}

QPushButton#LinkButton:hover {{
    color: {ORANGE};
    text-decoration: underline;
}}

QPushButton#IconButton {{
    background: transparent;
    border-radius: 10px;
    padding: 6px;
}}

QPushButton#IconButton:hover {{
    background: rgba(255, 122, 0, 0.12);
}}

QPushButton#IconButton:pressed {{
    background: rgba(255, 122, 0, 0.2);
}}

QPushButton#SendButton {{
    background: {ORANGE};
    border-radius: 21px;
}}

QPushButton#SendButton:hover {{
    background: #FF8A1A;
}}

QPushButton#SendButton:pressed {{
    background: {ORANGE_DARK};
}}

QPushButton#SendButton:disabled {{
    background: {ORANGE_TINT};
}}

/* ------------------------------------------------------------------ */
/* Область чата                                                       */
/* ------------------------------------------------------------------ */
QWidget#ChatPanel {{
    background: {CHAT_BG};
}}

QFrame#ChatHeader {{
    background: {WHITE};
    border-bottom: 1px solid {LINE};
}}

QLabel#ChatTitle {{
    font-size: 15px;
    font-weight: 600;
    color: {INK};
}}

QLabel#ChatSubtitle {{
    font-size: 11.5px;
    color: {MUTED};
}}

QLabel#ChatSubtitle[typing="true"] {{
    color: {ORANGE_DARK};
    font-weight: 600;
}}

QFrame#Banner {{
    background: {ORANGE_TINT};
    border: 1px solid {LINE_STRONG};
    border-radius: 10px;
}}

QLabel#BannerText {{
    color: {ORANGE_DEEP};
    font-size: 12px;
    font-weight: 600;
}}

QScrollArea#MessageScroll {{
    background: transparent;
    border: none;
}}

QWidget#MessageCanvas {{
    background: transparent;
}}

QFrame#BubbleMine {{
    background: {ORANGE};
    border-radius: 16px;
}}

QFrame#BubbleOther {{
    background: {WHITE};
    border: 1px solid {LINE};
    border-radius: 16px;
}}

QLabel#BubbleText {{
    font-size: 13.5px;
    color: {INK};
    background: transparent;
}}

QLabel#BubbleTextMine {{
    font-size: 13.5px;
    color: {WHITE};
    background: transparent;
}}

QLabel#BubbleMeta {{
    font-size: 10px;
    color: {MUTED};
    background: transparent;
}}

QLabel#BubbleMetaMine {{
    font-size: 10px;
    color: rgba(255, 255, 255, 0.85);
    background: transparent;
}}

QLabel#BubbleAuthor {{
    font-size: 11.5px;
    font-weight: 600;
    color: {ORANGE_DARK};
    background: transparent;
}}

QLabel#BubbleDeleted {{
    font-size: 13px;
    font-style: italic;
    color: {MUTED};
    background: transparent;
}}

QFrame#DayPill {{
    background: {ORANGE_TINT};
    border-radius: 10px;
}}

QLabel#DayText {{
    color: {ORANGE_DEEP};
    font-size: 11px;
    font-weight: 600;
    background: transparent;
}}

QLabel#UnreadPill {{
    color: {ORANGE_DARK};
    font-size: 11px;
    font-weight: 700;
    background: {ORANGE_TINT};
    border-radius: 9px;
    padding: 4px 10px;
}}

QLabel#ReactionPill {{
    background: {ORANGE_TINT};
    border: 1px solid {LINE};
    border-radius: 10px;
    font-size: 11px;
    padding: 2px 7px;
}}

/* ------------------------------------------------------------------ */
/* Поле ввода                                                          */
/* ------------------------------------------------------------------ */
QFrame#Composer {{
    background: {WHITE};
    border: 1px solid {LINE};
    border-radius: 22px;
}}

QFrame#Composer[focused="true"] {{
    border: 1px solid {ORANGE_SOFT};
}}

QTextEdit#ComposerEdit {{
    background: transparent;
    border: none;
    font-size: 13.5px;
    color: {INK};
    selection-background-color: {ORANGE_SOFT};
    padding: 0px;
}}

QTextEdit#ComposerEdit[placeholder="true"] {{
    color: {MUTED};
}}

QLabel#ComposerHint {{
    color: {MUTED};
    font-size: 11px;
}}

QLabel#CharCounter {{
    color: {MUTED};
    font-size: 10.5px;
}}

/* ------------------------------------------------------------------ */
/* Экран входа                                                         */
/* ------------------------------------------------------------------ */
QFrame#LoginCard {{
    background: {WHITE};
    border: 1px solid {LINE};
    border-radius: 22px;
}}

QWidget#LoginHero {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #FF8A1A, stop:0.55 {ORANGE}, stop:1 #E05F00);
    border-top-left-radius: 22px;
    border-bottom-left-radius: 22px;
    border-top-right-radius: 0px;
    border-bottom-right-radius: 0px;
}}

QLabel#HeroTitle {{
    color: {WHITE};
    font-size: 30px;
    font-weight: 700;
}}

QLabel#HeroSubtitle {{
    color: rgba(255, 255, 255, 0.88);
    font-size: 13.5px;
}}

QLabel#HeroFooter {{
    color: rgba(255, 255, 255, 0.72);
    font-size: 11px;
}}

QLabel#StepTitle {{
    font-size: 21px;
    font-weight: 700;
    color: {INK};
}}

QLabel#StepSubtitle {{
    font-size: 13px;
    color: {MUTED};
}}

QLabel#FieldLabel {{
    font-size: 11.5px;
    font-weight: 600;
    color: {INK_SOFT};
}}

QLineEdit#Field {{
    background: {WHITE};
    border: 1px solid {LINE_STRONG};
    border-radius: 13px;
    padding: 12px 14px;
    font-size: 15px;
    color: {INK};
    selection-background-color: {ORANGE_SOFT};
}}

QLineEdit#Field:focus {{
    border: 1px solid {ORANGE};
    background: {WHITE};
}}

QLineEdit#Field[valid="false"] {{
    border: 1px solid {RED};
}}

QLabel#ErrorText {{
    color: {RED};
    font-size: 12px;
}}

QLabel#HintText {{
    color: {MUTED};
    font-size: 11.5px;
}}

QLabel#SuccessText {{
    color: {GREEN};
    font-size: 12px;
}}

/* Код подтверждения — шесть отдельных ячеек */
QLineEdit#CodeCell {{
    background: {ORANGE_MIST};
    border: 1px solid {LINE};
    border-radius: 12px;
    font-size: 20px;
    font-weight: 700;
    color: {INK};
}}

QLineEdit#CodeCell:focus {{
    border: 1px solid {ORANGE};
    background: {WHITE};
}}

/* ------------------------------------------------------------------ */
/* Диалог настроек                                                     */
/* ------------------------------------------------------------------ */
QDialog#Settings {{
    background: {WHITE};
}}

QLabel#SettingsTitle {{
    font-size: 18px;
    font-weight: 700;
}}

QFrame#Divider {{
    background: {LINE};
    max-height: 1px;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 4px 2px;
}}

QScrollBar::handle:vertical {{
    background: #EADFD3;
    border-radius: 4px;
    min-height: 32px;
}}

QScrollBar::handle:vertical:hover {{
    background: {ORANGE_SOFT};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
}}

QScrollBar:horizontal {{
    height: 0px;
}}

QCheckBox {{
    font-size: 13px;
    color: {INK};
    spacing: 8px;
}}

QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 6px;
    border: 1px solid {LINE_STRONG};
    background: {WHITE};
}}

QCheckBox::indicator:checked {{
    background: {ORANGE};
    border: 1px solid {ORANGE};
}}
"""


def build_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(WHITE))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(INK))
    palette.setColor(QPalette.ColorRole.Base, QColor(WHITE))
    palette.setColor(QPalette.ColorRole.Text, QColor(INK))
    palette.setColor(QPalette.ColorRole.Button, QColor(WHITE))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(INK))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(ORANGE))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(WHITE))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(MUTED))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(INK))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(WHITE))
    return palette


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setPalette(build_palette())
    app.setFont(ui_font(10))
    app.setStyleSheet(stylesheet())

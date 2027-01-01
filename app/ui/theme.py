"""Qt stylesheets: dark (default) and light themes plus shared helpers."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPixmap, QPainter, QBrush, QPen
from PySide6.QtCore import Qt

# Rarity accent colors (used for badges and detail panels).
RARITY_COLORS = {
    "common": "#9aa7b8",
    "uncommon": "#5ad17a",
    "rare": "#4da3ff",
    "event": "#ffb454",
    "legendary": "#ffd75e",
    "ultra rare": "#e07bff",
}

DARK = {
    "bg": "#0b0f16",
    "panel": "#121a26",
    "panel2": "#182233",
    "border": "#243044",
    "text": "#e8eef7",
    "muted": "#8b9bb4",
    "accent": "#ff9d3c",
    "accent2": "#4da3ff",
    "hover": "#1d2a40",
    "selected": "#2a3a58",
    "danger": "#ff5c6c",
    "success": "#3ddc84",
    "success_hover": "#6ce79b",
    "success_text": "#0b2413",
}

LIGHT = {
    "bg": "#eef1f6",
    "panel": "#ffffff",
    "panel2": "#f4f6fa",
    "border": "#d4dae4",
    "text": "#1c2430",
    "muted": "#5c6b80",
    "accent": "#e07f18",
    "accent2": "#2f7fdb",
    "hover": "#e4e9f2",
    "selected": "#d7e3f5",
    "danger": "#d64550",
    "success": "#1a9e50",
    "success_hover": "#23b45f",
    "success_text": "#ffffff",
}

# The palette currently in effect. Custom-painted widgets (e.g. the level
# spin boxes) read this so they always match the active theme.
_CURRENT_PALETTE: dict = DARK


def set_current_palette(palette: dict) -> None:
    global _CURRENT_PALETTE
    _CURRENT_PALETTE = palette


def current_palette() -> dict:
    return _CURRENT_PALETTE


def build_qss(theme: dict) -> str:
    """Generate the full application stylesheet for a palette."""
    return f"""
    QMainWindow, QWidget {{
        background: {theme['bg']};
        color: {theme['text']};
    }}
    QLabel {{
        background: transparent;
    }}

    /* ---- header ---- */
    QFrame#headerBar {{
        background: {theme['panel']};
        border-bottom: 1px solid {theme['border']};
    }}
    QLabel#appTitle {{
        font-size: 17px;
        font-weight: 700;
        color: {theme['text']};
    }}
    QLabel#appSubtitle {{
        font-size: 11px;
        color: {theme['muted']};
    }}

    QLineEdit#searchEdit {{
        background: {theme['panel2']};
        border: 1px solid {theme['border']};
        border-radius: 8px;
        padding: 7px 12px;
        font-size: 13px;
        selection-background-color: {theme['accent2']};
    }}
    QLineEdit#searchEdit:focus {{
        border: 1px solid {theme['accent2']};
    }}

    /* ---- buttons ---- */
    QPushButton {{
        background: {theme['panel2']};
        border: 1px solid {theme['border']};
        border-radius: 8px;
        padding: 7px 14px;
        color: {theme['text']};
    }}
    QPushButton:hover {{
        background: {theme['hover']};
        border-color: {theme['accent2']};
    }}
    QPushButton:pressed {{
        background: {theme['selected']};
    }}
    QPushButton:disabled {{
        color: {theme['muted']};
    }}
    QPushButton#accentButton {{
        background: {theme['accent']};
        border: none;
        color: #1a1206;
        font-weight: 600;
    }}
    QPushButton#accentButton:hover {{
        background: #ffb25e;
    }}
    QPushButton#accentButton:disabled {{
        background: {theme['panel2']};
        color: {theme['muted']};
    }}
    QPushButton#syncButton {{
        background: {theme['success']};
        border: none;
        color: {theme['success_text']};
        font-weight: 600;
    }}
    QPushButton#syncButton:hover {{
        background: {theme['success_hover']};
    }}
    QPushButton#syncButton:disabled {{
        background: {theme['panel2']};
        color: {theme['muted']};
    }}
    QToolButton {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 5px;
        color: {theme['muted']};
    }}
    QToolButton:hover {{
        background: {theme['hover']};
        color: {theme['text']};
        border-color: {theme['border']};
    }}

    /* ---- stat cards ---- */
    QFrame#statCard {{
        background: {theme['panel']};
        border: 1px solid {theme['border']};
        border-radius: 10px;
    }}
    QLabel#statValue {{
        font-size: 18px;
        font-weight: 700;
        color: {theme['accent']};
    }}
    QLabel#statCaption {{
        font-size: 10px;
        color: {theme['muted']};
        letter-spacing: 1px;
    }}

    /* ---- sidebar ---- */
    QFrame#sidebar {{
        background: {theme['panel']};
        border-right: 1px solid {theme['border']};
    }}
    QLabel#sidebarTitle {{
        font-size: 11px;
        font-weight: 700;
        color: {theme['muted']};
        letter-spacing: 2px;
    }}
    QTreeWidget {{
        background: transparent;
        border: none;
        outline: 0;
    }}
    QTreeWidget::item {{
        border-radius: 6px;
        padding: 7px 10px;
        color: {theme['text']};
    }}
    QTreeWidget::item:hover {{
        background: {theme['hover']};
    }}
    QTreeWidget::item:selected {{
        background: transparent;
        color: {theme['text']};
        border-left: 2px solid {theme['success']};
    }}

    /* ---- inventory cards ---- */
    QFrame#itemCard {{
        background: {theme['panel']};
        border: 1px solid {theme['border']};
        border-radius: 12px;
    }}
    QFrame#itemCard:hover {{
        border-color: {theme['accent2']};
        background: {theme['panel2']};
    }}
    QFrame#itemCard[selected="true"] {{
        border: 2px solid {theme['accent']};
        background: {theme['panel2']};
    }}
    QFrame#itemRow {{
        background: {theme['panel']};
        border: 1px solid {theme['border']};
        border-radius: 10px;
    }}
    QFrame#itemRow:hover {{
        border-color: {theme['accent2']};
        background: {theme['panel2']};
    }}
    QFrame#itemRow[selected="true"] {{
        border: 2px solid {theme['accent']};
    }}
    QLabel#itemName {{
        font-size: 13px;
        font-weight: 600;
        color: {theme['text']};
    }}
    QLabel#itemMeta {{
        font-size: 11px;
        color: {theme['muted']};
    }}
    QLabel#itemPrice {{
        font-size: 12px;
        font-weight: 700;
        color: {theme['accent']};
    }}
    QLabel#emptyState {{
        font-size: 15px;
        color: {theme['muted']};
    }}

    /* ---- badges ---- */
    QLabel#badge {{
        border-radius: 7px;
        padding: 2px 8px;
        font-size: 10px;
        font-weight: 700;
        background: transparent;
    }}

    /* ---- favorite star ---- */
    QPushButton#favButton {{
        background: transparent;
        border: none;
        border-radius: 13px;
        padding: 0;
    }}
    QPushButton#favButton:hover {{
        background: {theme['hover']};
    }}
    QPushButton#favButton:pressed {{
        background: {theme['selected']};
    }}

    /* ---- details panel ---- */
    QFrame#detailsPanel {{
        background: {theme['panel']};
        border-left: 1px solid {theme['border']};
    }}
    QLabel#detailName {{
        font-size: 16px;
        font-weight: 700;
    }}
    QLabel#detailLabel {{
        font-size: 10px;
        font-weight: 700;
        color: {theme['muted']};
        letter-spacing: 1px;
    }}
    QLabel#detailValue {{
        font-size: 12px;
        color: {theme['text']};
    }}

    /* ---- filter bar ---- */
    QFrame#filterBar {{
        background: {theme['panel']};
        border: 1px solid {theme['border']};
        border-radius: 10px;
    }}
    QLabel#filterLabel {{
        font-size: 11px;
        font-weight: 700;
        color: {theme['muted']};
        letter-spacing: 1px;
    }}
    QFrame#filterSep {{
        background: {theme['border']};
    }}

    /* combo boxes: readable text, themed popup, visible drop-down arrow */
    QComboBox {{
        background: {theme['panel2']};
        border: 1px solid {theme['border']};
        border-radius: 7px;
        padding: 5px 8px;
        color: {theme['text']};
    }}
    QComboBox:hover {{
        border-color: {theme['accent2']};
    }}
    QComboBox:focus, QComboBox:on {{
        border-color: {theme['accent2']};
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: right center;
        width: 22px;
        border: none;
        background: transparent;
    }}
    QComboBox::down-arrow {{
        width: 0;
        height: 0;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 5px solid {theme['muted']};
        margin-right: 7px;
    }}
    QComboBox QAbstractItemView {{
        background: {theme['panel']};
        border: 1px solid {theme['border']};
        border-radius: 7px;
        selection-background-color: {theme['selected']};
        selection-color: {theme['text']};
        color: {theme['text']};
        outline: none;
        padding: 4px;
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 24px;
        border-radius: 5px;
        padding: 4px 8px;
        color: {theme['text']};
        background: {theme['panel']};
    }}
    QComboBox QAbstractItemView::item:hover {{
        background: {theme['hover']};
    }}
    QComboBox QAbstractItemView::item:selected {{
        background: {theme['selected']};
        color: {theme['text']};
    }}

    /* spin boxes: themed box. The up/down arrows are painted by
       LevelSpinBox.paintEvent -- applying any QSS stylesheet to a QSpinBox
       suppresses its native arrows, so they are drawn explicitly instead. */
    QSpinBox, QDoubleSpinBox {{
        background: {theme['panel2']};
        border: 1px solid {theme['border']};
        border-radius: 7px;
        padding: 5px 26px 5px 8px;
        color: {theme['text']};
        selection-background-color: {theme['accent2']};
    }}
    QSpinBox:hover, QDoubleSpinBox:hover {{
        border-color: {theme['accent2']};
    }}
    QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {theme['accent2']};
    }}
    QSpinBox:disabled, QDoubleSpinBox:disabled {{
        color: {theme['muted']};
    }}

    /* ---- scrollbar ---- */
    QScrollBar:vertical {{
        background: {theme['bg']};
        width: 10px;
        margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: {theme['border']};
        border-radius: 5px;
        min-height: 30px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {theme['muted']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    QScrollBar:horizontal {{
        background: {theme['bg']};
        height: 10px;
        margin: 0;
    }}
    QScrollBar::handle:horizontal {{
        background: {theme['border']};
        border-radius: 5px;
        min-width: 30px;
    }}

    /* ---- status bar ---- */
    QFrame#statusBar {{
        background: {theme['panel']};
        border-top: 1px solid {theme['border']};
    }}
    QLabel#statusLabel {{
        font-size: 11px;
        color: {theme['muted']};
    }}

    QToolTip {{
        background: {theme['panel2']};
        color: {theme['text']};
        border: 1px solid {theme['border']};
        border-radius: 6px;
        padding: 6px;
    }}
    """


_PLACEHOLDER_CACHE: dict = {}


def make_placeholder_pixmap(name: str, size: int = 128,
                            palette: dict = DARK) -> QPixmap:
    """Deterministic, cached placeholder thumbnail derived from an item name."""
    letter = (name or "?").strip()[:1].upper() or "?"
    key = (letter, size, palette.get("panel2"))
    cached = _PLACEHOLDER_CACHE.get(key)
    if cached is not None:
        return cached

    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(palette["panel2"]))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(palette["border"]), 2)
    painter.setPen(pen)
    painter.setBrush(QBrush(QColor(palette["panel2"])))
    painter.drawRoundedRect(4, 4, size - 8, size - 8, 12, 12)

    from app.config import ui_font_family

    family = ui_font_family()
    font = QFont(family or "DejaVu Sans", max(18, size // 4), QFont.Bold)
    painter.setFont(font)
    painter.setPen(QColor(palette["muted"]))
    painter.drawText(pixmap.rect(), Qt.AlignCenter, letter)
    painter.end()
    _PLACEHOLDER_CACHE[key] = pixmap
    return pixmap
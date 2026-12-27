"""Reusable inventory display widgets: grid card and list row card."""
from __future__ import annotations

from typing import Any, Dict, Optional

import math

from PySide6.QtCore import QSignalBlocker, QPointF, QSize, Qt, Signal
from PySide6.QtGui import (
    QFont,
    QIcon,
    QBrush,
    QColor,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.ui import theme

# Decoded/scaled thumbnails are cached per (item id, pixel size) so grid and
# list rebuilds never re-decode the same PNG thousands of times.
_IMAGE_CACHE: Dict[tuple, QPixmap] = {}

# Filled / outlined star icons, drawn once and reused everywhere.
_STAR_CACHE: Dict[bool, QIcon] = {}


def _rarity_color(rarity: Optional[str]) -> str:
    return theme.RARITY_COLORS.get((rarity or "").lower(), "#9aa7b8")


class BadgeLabel(QLabel):
    """Outlined badge drawn directly — avoids a per-widget stylesheet."""

    def __init__(self, text: str, color: str,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self._color = QColor(color)
        self.setToolTip(text)
        self.setTextInteractionFlags(Qt.NoTextInteraction)
        font = QFont()
        font.setBold(True)
        font.setPointSize(8)
        self.setFont(font)
        # Keep the badge at its natural size: in list mode the row layout
        # would otherwise stretch it vertically, making it look oversized
        # compared to the grid view.
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.text()) + 18,
                     max(fm.height() + 8, 20))

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self._color, 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 7, 7)
        painter.setPen(self._color)
        painter.drawText(self.rect(), Qt.AlignCenter, self.text())


def _badge(label: str, color: str) -> QLabel:
    return BadgeLabel(label, color)


def _render_image(item: Dict[str, Any], size: int) -> QLabel:
    label = QLabel()
    label.setFixedSize(size, size)
    label.setAlignment(Qt.AlignCenter)
    key = (item.get("id"), size)
    pixmap = _IMAGE_CACHE.get(key)
    if pixmap is None:
        data = item.get("image")
        if data:
            source = QPixmap()
            if source.loadFromData(data):
                pixmap = source.scaled(
                    size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
        if pixmap is None and item.get("icon"):
            # Fall back to the locally cached wiki icon, if downloaded.
            from app import wiki as _wiki_mod
            path = _wiki_mod.icon_local_path(item["icon"])
            if path:
                source = QPixmap()
                if source.load(str(path)):
                    pixmap = source.scaled(
                        size, size, Qt.KeepAspectRatio,
                        Qt.SmoothTransformation
                    )
        if pixmap is None:
            pixmap = theme.make_placeholder_pixmap(item.get("name", "?"), size)
        _IMAGE_CACHE[key] = pixmap
    label.setPixmap(pixmap)
    return label


def _star_icon(active: bool) -> QIcon:
    cached = _STAR_CACHE.get(active)
    if cached is not None:
        return cached

    pixmap = QPixmap(20, 20)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)

    center_x, center_y = 10.0, 10.5
    outer, inner = 8.0, 3.6
    polygon = QPolygonF()
    for index in range(10):
        radius = outer if index % 2 == 0 else inner
        angle = -math.pi / 2 + index * math.pi / 5
        polygon.append(QPointF(
            center_x + radius * math.cos(angle),
            center_y + radius * math.sin(angle),
        ))

    pen = QPen(QColor("#ffd75e" if active else "#8b9bb4"), 1.4)
    painter.setPen(pen)
    painter.setBrush(QBrush(QColor("#ffd75e")) if active else Qt.NoBrush)
    painter.drawPolygon(polygon)
    painter.end()

    icon = QIcon(pixmap)
    _STAR_CACHE[active] = icon
    return icon


class FavoriteButton(QPushButton):
    """Star toggle used on cards and in the details panel."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("favButton")
        self.setCheckable(True)
        self.setFixedSize(26, 26)
        self.setIconSize(QSize(16, 16))
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Toggle favorite")
        self.setIcon(_star_icon(False))
        self._apply_state()

    def _apply_state(self) -> None:
        self.setIcon(_star_icon(self.isChecked()))

    def setFavorite(self, value: bool) -> None:
        blocker = QSignalBlocker(self)
        self.setChecked(value)
        self._apply_state()

    def toggle(self) -> bool:
        self.setChecked(not self.isChecked())
        self._apply_state()
        return self.isChecked()


class ItemCard(QFrame):
    """Grid inventory card: thumbnail, name, badges, price."""

    clicked = Signal(str)          # item id
    favoriteToggled = Signal(str, bool)  # item id, favorite

    WIDTH = 208
    HEIGHT = 246

    def __init__(self, item: Dict[str, Any], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.item_id = item.get("id", "")
        self._item = item
        self.setObjectName("itemCard")
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(
            f"{item.get('name', '')}\n{item.get('category', '')}"
            f" - click for details"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(6)

        # Top row: favorite star aligned right.
        top = QHBoxLayout()
        top.addStretch(1)
        self._fav = FavoriteButton()
        self._fav.setFavorite(bool(item.get("favorite")))
        self._fav.clicked.connect(self._on_favorite)
        top.addWidget(self._fav)
        root.addLayout(top)

        self._image = _render_image(item, 96)
        img_row = QHBoxLayout()
        img_row.addStretch(1)
        img_row.addWidget(self._image)
        img_row.addStretch(1)
        root.addLayout(img_row)

        name = QLabel(item.get("name", "Unnamed item"))
        name.setObjectName("itemName")
        name.setWordWrap(True)
        name.setAlignment(Qt.AlignCenter)
        name.setMaximumHeight(36)
        name.setTextInteractionFlags(Qt.NoTextInteraction)
        root.addWidget(name)

        badges = QHBoxLayout()
        badges.setSpacing(4)
        badges.addStretch(1)
        if item.get("rarity"):
            badges.addWidget(_badge(str(item["rarity"]), _rarity_color(item["rarity"])))
        if item.get("level") is not None:
            badges.addWidget(_badge(f"Lvl {item['level']}", theme.DARK["accent2"]))
        badges.addStretch(1)
        root.addLayout(badges)

        meta = QHBoxLayout()
        price = QLabel(str(item.get("price_raw") or "-"))
        price.setObjectName("itemPrice")
        meta.addWidget(price)
        meta.addStretch(1)
        demand = QLabel(str(item.get("demand") or ""))
        demand.setObjectName("itemMeta")
        meta.addWidget(demand)
        root.addLayout(meta)

        category = QLabel(str(item.get("category") or ""))
        category.setObjectName("itemMeta")
        category.setAlignment(Qt.AlignCenter)
        root.addWidget(category)

    # -- state ----------------------------------------------------------------
    def setSelected(self, selected: bool) -> None:
        flag = "true" if selected else "false"
        if self.property("selected") == flag:
            return  # avoid a full style re-polish when nothing changed
        self.setProperty("selected", flag)
        style = self.style()
        style.unpolish(self)
        style.polish(self)

    def setFavorite(self, value: bool) -> None:
        self._fav.setFavorite(value)

    def _on_favorite(self) -> None:
        self.favoriteToggled.emit(self.item_id, self._fav.isChecked())

    def mousePressEvent(self, event):  # noqa: N802 (Qt naming)
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.item_id)
        super().mousePressEvent(event)


class ItemRowCard(QFrame):
    """Compact list-mode row: thumbnail, name, badges, price."""

    clicked = Signal(str)
    favoriteToggled = Signal(str, bool)

    def __init__(self, item: Dict[str, Any], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.item_id = item.get("id", "")
        self.setObjectName("itemRow")
        self.setFixedHeight(64)
        self.setCursor(Qt.PointingHandCursor)

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 6, 12, 6)
        root.setSpacing(10)

        root.addWidget(_render_image(item, 48))

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        name = QLabel(item.get("name", "Unnamed item"))
        name.setObjectName("itemName")
        text_col.addWidget(name)
        meta = QLabel(
            " · ".join(
                p for p in [
                    str(item.get("category") or ""),
                    str(item.get("section") or ""),
                ] if p
            )
        )
        meta.setObjectName("itemMeta")
        text_col.addWidget(meta)
        root.addLayout(text_col, 1)

        if item.get("rarity"):
            root.addWidget(_badge(str(item["rarity"]), _rarity_color(item["rarity"])))
        if item.get("level") is not None:
            root.addWidget(_badge(f"Lvl {item['level']}", theme.DARK["accent2"]))

        price = QLabel(str(item.get("price_raw") or "-"))
        price.setObjectName("itemPrice")
        price.setFixedWidth(80)
        price.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        root.addWidget(price)

        self._fav = FavoriteButton()
        self._fav.setFavorite(bool(item.get("favorite")))
        self._fav.clicked.connect(self._on_favorite)
        root.addWidget(self._fav)

    def setSelected(self, selected: bool) -> None:
        flag = "true" if selected else "false"
        if self.property("selected") == flag:
            return
        self.setProperty("selected", flag)
        style = self.style()
        style.unpolish(self)
        style.polish(self)

    def setFavorite(self, value: bool) -> None:
        self._fav.setFavorite(value)

    def _on_favorite(self) -> None:
        self.favoriteToggled.emit(self.item_id, self._fav.isChecked())

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.item_id)
        super().mousePressEvent(event)
"""The scrollable inventory area supporting grid and list display modes.

Rendering is virtualized: only the cards/rows currently inside (or just
outside) the viewport are instantiated as widgets. Scrolling reuses that
small pool, so rebuilds stay fast even with thousands of items.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.ui.item_card import ItemCard, ItemRowCard


class InventoryView(QWidget):
    """Displays filtered inventory items as cards (grid) or rows (list)."""

    itemClicked = Signal(str)
    favoriteToggled = Signal(str, bool)

    # Grid geometry (must match ItemCard's fixed size).
    CARD_W = 208
    CARD_H = 246
    H_SPACING = 14
    V_SPACING = 14
    MARGIN = 18
    # List geometry (must match ItemRowCard's fixed row height).
    ROW_H = 64
    ROW_SPACING = 8
    ROW_MARGIN = 18
    # Extra rows materialized above/below the viewport while scrolling.
    BUFFER_ROWS = 2

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._items: List[Dict[str, Any]] = []
        self._selected_id: Optional[str] = None
        self._mode = "grid"
        self._cards: Dict[int, QFrame] = {}
        self._relayouting = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        root.addWidget(self._scroll)

        # The container has no layout; cards are positioned absolutely so
        # rebuilding never triggers a full layout pass. Its minimum height
        # drives the scrollbar range (widgetResizable keeps the width in
        # sync with the viewport).
        self._container = QWidget()
        self._scroll.setWidget(self._container)

        self._empty = QLabel()
        self._empty.setObjectName("emptyState")
        self._empty.setAlignment(Qt.AlignCenter)
        self._empty.setWordWrap(True)
        root.addWidget(self._empty)

        self._scroll.verticalScrollBar().valueChanged.connect(
            lambda _v: self._relayout_visible()
        )
        self._scroll.viewport().installEventFilter(self)

    # -- events ---------------------------------------------------------------
    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self._scroll.viewport() and event.type() == QEvent.Resize:
            self._relayout_visible()
        return super().eventFilter(obj, event)

    # -- public API -----------------------------------------------------------
    def setMode(self, mode: str) -> None:
        self._mode = mode if mode in ("grid", "list") else "grid"
        self._clear_cards()
        self.refresh_cards()

    def setItems(self, items: List[Dict[str, Any]]) -> None:
        self._items = list(items)
        if self._selected_id and not any(
                i.get("id") == self._selected_id for i in self._items):
            self._selected_id = None
        self.refresh_cards()

    def setSelected(self, item_id: Optional[str]) -> None:
        self._selected_id = item_id
        self.refresh_selection()

    def getSelectedId(self) -> Optional[str]:
        return self._selected_id

    def refresh_selection(self) -> None:
        for index, widget in list(self._cards.items()):
            try:
                want = "true" if widget.item_id == self._selected_id else "false"
                if widget.property("selected") != want:
                    widget.setProperty("selected", want)
                    widget.style().unpolish(widget)
                    widget.style().polish(widget)
            except RuntimeError:
                self._cards.pop(index, None)  # stale entry, C++ object gone

    def clearEmptyState(self) -> None:
        self._empty.setText("")

    # -- internals --------------------------------------------------------------
    def _card_widgets(self) -> List[QFrame]:
        return list(self._cards.values())

    def _clear_cards(self) -> None:
        # Detach the mapping before touching the widgets: hiding a card can
        # synchronously fire scrollbar/resize events that re-enter
        # _relayout_visible, which would mutate self._cards mid-iteration
        # ("dictionary changed size during iteration") and leave a
        # deleteLater()'d widget still tracked for reuse.
        cards, self._cards = self._cards, {}
        for widget in cards.values():
            try:
                widget.hide()
                widget.deleteLater()
            except RuntimeError:
                pass  # C++ object already deleted

    def refresh_cards(self) -> None:
        self._clear_cards()
        count = len(self._items)
        if count == 0:
            self._empty.setText(
                "No items match the current search and filters.\n"
                "Try clearing the search box or filters."
            )
            self._empty.setVisible(True)
            self._scroll.setVisible(False)
            return

        self._empty.setVisible(False)
        self._scroll.setVisible(True)
        self._relayout_visible()

    def _metrics(self, viewport_width: int):
        """Returns (cols, row_height, content_height)."""
        n = len(self._items)
        if self._mode == "grid":
            cols = max(1, (viewport_width - 2 * self.MARGIN + self.H_SPACING)
                       // (self.CARD_W + self.H_SPACING))
            row_h = self.CARD_H + self.V_SPACING
            total_rows = (n + cols - 1) // cols
            content_h = 2 * self.MARGIN + total_rows * row_h
        else:
            cols = 1
            row_h = self.ROW_H + self.ROW_SPACING
            content_h = 2 * self.ROW_MARGIN + n * row_h
        return cols, row_h, content_h

    def _visible_range(self, cols: int, row_h: int, content_h: int):
        """Visible index range. The scrollbar value is clamped against the
        current content height, because the scrollbar's range may not have
        been updated yet when this runs."""
        viewport_height = self._scroll.viewport().height()
        max_top = max(0, content_h - viewport_height)
        top = min(self._scroll.verticalScrollBar().value(), max_top)
        n = len(self._items)
        if self._mode == "grid":
            total_rows = (n + cols - 1) // cols
            first_row = max(0, (top - self.BUFFER_ROWS * row_h) // row_h)
            last_row = min(total_rows - 1,
                           (top + viewport_height + self.BUFFER_ROWS * row_h)
                           // row_h)
            return first_row * cols, min(n, (last_row + 1) * cols)
        first = max(0, (top - self.BUFFER_ROWS * row_h) // row_h)
        last = min(n - 1,
                   (top + viewport_height + self.BUFFER_ROWS * row_h) // row_h)
        return first, last + 1

    def _card_position(self, index: int, cols: int, row_h: int):
        if self._mode == "grid":
            row, col = divmod(index, cols)
            x = self.MARGIN + col * (self.CARD_W + self.H_SPACING)
            y = self.MARGIN + row * row_h
        else:
            x = self.ROW_MARGIN
            y = self.ROW_MARGIN + index * row_h
        return x, y

    def _ensure_card(self, index: int, cols: int, row_h: int,
                     viewport_width: int) -> None:
        widget = self._cards.get(index)
        x, y = self._card_position(index, cols, row_h)
        if widget is not None:
            try:
                if self._mode == "list":
                    widget.setFixedWidth(
                        max(200, viewport_width - 2 * self.ROW_MARGIN))
                widget.move(x, y)
                return
            except RuntimeError:
                # Stale entry whose C++ object was already deleted;
                # fall through and rebuild the card instead.
                self._cards.pop(index, None)

        item = self._items[index]
        selected = "true" if item.get("id") == self._selected_id else "false"
        if self._mode == "grid":
            widget = ItemCard(item)
        else:
            widget = ItemRowCard(item)
            widget.setFixedWidth(max(200, viewport_width - 2 * self.ROW_MARGIN))
        widget.setProperty("selected", selected)
        widget.clicked.connect(self.itemClicked)
        widget.favoriteToggled.connect(self.favoriteToggled)
        widget.setParent(self._container)
        widget.move(x, y)
        # Children added to an already-visible parent stay hidden until shown
        # explicitly, so show() is required here.
        widget.show()
        self._cards[index] = widget

    def _relayout_visible(self) -> None:
        if self._relayouting or not self._items:
            return
        self._relayouting = True
        try:
            viewport_width = self._scroll.viewport().width()
            cols, row_h, content_h = self._metrics(viewport_width)

            # Setting the height first can clamp the scrollbar value; the
            # visible range is computed afterwards so it sees the clamped one.
            if self._container.minimumHeight() != content_h:
                self._container.setMinimumHeight(content_h)

            start, end = self._visible_range(cols, row_h, content_h)

            for index in list(self._cards.keys()):
                if index < start or index >= end:
                    widget = self._cards.pop(index)
                    try:
                        widget.hide()
                        widget.deleteLater()
                    except RuntimeError:
                        pass  # C++ object already deleted

            for index in range(start, end):
                self._ensure_card(index, cols, row_h, viewport_width)
        finally:
            self._relayouting = False
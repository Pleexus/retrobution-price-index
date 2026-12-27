"""Dynamically generated filter bar built from the actual data columns.

The attribute combos (rarity / trend / demand) are populated from the real
values present in the inventory.  The level spin boxes derive their range
from the real ``level`` column (never a hardcoded maximum) and repaint their
own up/down arrows because a QSS stylesheet suppresses the native ones.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import QPointF, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QWidget,
)

from app.filters import FilterState
from app.ui import theme


class _AttributeCombo(QComboBox):
    """Single-choice filter: an "All …" default followed by real values."""

    changed = Signal()

    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._title = title
        self.setMinimumWidth(118)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f"Filter inventory by {title.lower()}")
        self.currentTextChanged.connect(lambda _: self.changed.emit())

    def setValues(self, values: List[str]) -> None:
        current = self.currentText()
        self.blockSignals(True)
        self.clear()
        self.addItem(f"All {self._title.lower()}")
        for value in values:
            self.addItem(value)
        index = self.findText(current)
        self.setCurrentIndex(max(index, 0))
        self.blockSignals(False)

    def selected(self) -> Optional[str]:
        text = self.currentText().strip()
        if not text or text.lower().startswith("all "):
            return None
        return text


class LevelSpinBox(QSpinBox):
    """Spin box with hand-painted up/down arrows.

    Applying any QSS stylesheet to a QSpinBox suppresses its native arrows,
    so the arrows (and a hover highlight) are drawn here.  Colours are read
    from the active theme so dark and light modes stay consistent.  The box
    stays fully editable: type any value, Ctrl+A select-all, Backspace/Delete,
    Enter/focus-out to commit.  The valid range is set from real data.
    """

    BUTTON_WIDTH = 22

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._hover = 0          # 0 none, 1 up, 2 down
        self._press = 0          # 0 none, 1 up, 2 down (for auto-repeat)
        self.setReadOnly(False)
        self.setKeyboardTracking(False)   # commit on Enter / focus-out
        self.setMouseTracking(True)
        self._repeat = QTimer(self)
        self._repeat.setInterval(110)
        self._repeat.timeout.connect(self._repeat_step)

    # -- geometry -------------------------------------------------------------
    def _button_rects(self):
        rect = self.rect()
        half = rect.height() // 2
        up = QRect(rect.right() - self.BUTTON_WIDTH + 1, rect.top() + 1,
                   self.BUTTON_WIDTH - 1, half - 1)
        down = QRect(rect.right() - self.BUTTON_WIDTH + 1, rect.top() + half,
                     self.BUTTON_WIDTH - 1, half - 1)
        return up, down

    # -- painting -------------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        palette = theme.current_palette()
        up, down = self._button_rects()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        for rect, is_up, hovered in (
            (up, True, self._hover == 1),
            (down, False, self._hover == 2),
        ):
            painter.setPen(QPen(QColor(palette["border"]), 1))
            painter.setBrush(QColor(palette["hover"] if hovered
                                    else palette["panel2"]))
            painter.drawRoundedRect(rect, 4, 4)
            pen = QPen(QColor(palette["text"]), 1.6,
                       Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            cx, cy = rect.center().x(), rect.center().y()
            polygon = QPolygonF()
            for dx, dy in ((0, -3.4), (3.2, 2.0), (-3.2, 2.0)):
                polygon.append(QPointF(cx + dx,
                                       cy + (dy if is_up else -dy)))
            painter.drawPolygon(polygon)
        painter.end()

    # -- interaction ----------------------------------------------------------
    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton:
            up, down = self._button_rects()
            if up.contains(event.pos()):
                self._press = 1
                self.stepUp()
                self._repeat.start()
                event.accept()
                return
            if down.contains(event.pos()):
                self._press = 2
                self.stepDown()
                self._repeat.start()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        self._press = 0
        self._repeat.stop()
        super().mouseReleaseEvent(event)

    def _repeat_step(self) -> None:
        if self._press == 1:
            self.stepUp()
        elif self._press == 2:
            self.stepDown()

    def mouseMoveEvent(self, event):  # noqa: N802
        up, down = self._button_rects()
        hover = (1 if up.contains(event.pos())
                 else 2 if down.contains(event.pos()) else 0)
        if hover != self._hover:
            self._hover = hover
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self._hover = 0
        self.update()
        super().leaveEvent(event)


def _separator() -> QFrame:
    sep = QFrame()
    sep.setObjectName("filterSep")
    sep.setFixedWidth(2)
    sep.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
    return sep


def _caption(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("filterLabel")
    return label


class FilterBar(QFrame):
    """Filter + sort controls; only shows facets that exist in the data."""

    filtersChanged = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("filterBar")
        self._level_sync = False
        self._facets_set = False
        self._market_filters = True

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 8, 12, 8)
        root.setSpacing(8)

        root.addWidget(_caption("Filters:"))

        self.rarity = _AttributeCombo("Rarity")
        self.rarity.changed.connect(self._emit)
        root.addWidget(self.rarity)

        self.trend = _AttributeCombo("Trend")
        self.trend.changed.connect(self._emit)
        root.addWidget(self.trend)

        self.demand = _AttributeCombo("Demand")
        self.demand.changed.connect(self._emit)
        root.addWidget(self.demand)

        root.addWidget(_separator())

        # -- level range (grouped); range comes from real data via setFacets --
        root.addWidget(_caption("Level:"))
        self.level_min = LevelSpinBox()
        self.level_min.setToolTip("Minimum item level")
        self.level_min.setAlignment(Qt.AlignLeft)
        self.level_min.setRange(0, 0)
        self.level_min.setValue(0)
        self.level_min.valueChanged.connect(self._on_level_min)
        root.addWidget(self.level_min)

        self.level_max = LevelSpinBox()
        self.level_max.setToolTip("Maximum item level")
        self.level_max.setAlignment(Qt.AlignLeft)
        self.level_max.setRange(0, 0)
        self.level_max.setValue(0)
        self.level_max.valueChanged.connect(self._on_level_max)
        root.addWidget(self.level_max)

        root.addWidget(_separator())

        self.clear_btn = QPushButton("Clear filters")
        self.clear_btn.setToolTip("Reset every filter to its default")
        self.clear_btn.clicked.connect(self.clearAll)
        root.addWidget(self.clear_btn)

        root.addStretch(1)

        # -- sort controls (right-aligned) ------------------------------------
        root.addWidget(_caption("Sort:"))
        self.sort_key = QComboBox()
        self.sort_key.setCursor(Qt.PointingHandCursor)
        self.sort_key.setMinimumWidth(104)
        for label, key in [("Name", "name"), ("Category", "category"),
                           ("Rarity", "rarity"), ("Level", "level"),
                           ("Price", "price")]:
            self.sort_key.addItem(label, key)
        self.sort_key.currentIndexChanged.connect(self._emit)
        root.addWidget(self.sort_key)

        self.sort_dir = QPushButton("▼ Desc")
        self.sort_dir.setCheckable(True)
        self.sort_dir.setChecked(True)
        self.sort_dir.setToolTip("Toggle sort direction")
        self.sort_dir.clicked.connect(self._toggle_dir)
        root.addWidget(self.sort_dir)

    # -- public API -----------------------------------------------------------
    def setFacets(self, items: List[Dict[str, Any]]) -> None:
        """Populate attribute facets and derive the level range from data.

        The level range is computed from the real ``level`` column across
        *all* items, so switching category never shrinks valid levels.
        """
        from app.filters import facet_values

        self.rarity.setValues(facet_values(items, "rarity"))
        self.trend.setValues(facet_values(items, "trend"))
        self.demand.setValues(facet_values(items, "demand"))

        levels: List[int] = []
        for item in items:
            raw = item.get("level")
            if raw is None:
                continue
            try:
                levels.append(int(raw))
            except (TypeError, ValueError):
                continue
        if not levels:
            return

        min_level = min(levels)
        max_level = max(levels)

        self.level_min.setRange(min_level, max_level)
        self.level_max.setRange(min_level, max_level)

        if not self._facets_set:
            # First population: defaults mean "no restriction".
            self.level_min.setValue(min_level)
            self.level_max.setValue(max_level)
            self._facets_set = True
            return

        # Later refreshes: preserve the user's intent where still valid.
        keep_min = self.level_min.value()
        keep_max = self.level_max.value()
        self.level_min.setValue(min(max(keep_min, min_level), max_level))
        self.level_max.setValue(min(max(keep_max, min_level), max_level))
        if self.level_min.value() > self.level_max.value():
            self.level_max.setValue(self.level_min.value())

    def set_market_filters(self, show: bool) -> None:
        """Show or hide the Trend and Demand combos.

        Wiki items carry no trend/demand data, so those combos only apply
        to the PRICE GUIDE categories. Selected values are preserved so
        switching back restores the user's filters.
        """
        if show == self._market_filters:
            return
        self._market_filters = show
        self.trend.setVisible(show)
        self.demand.setVisible(show)

    def getState(self) -> FilterState:
        state = FilterState(
            rarities=[self.rarity.selected()] if self.rarity.selected() else (),
            trends=([self.trend.selected()]
                    if self._market_filters and self.trend.selected()
                    else ()),
            demands=([self.demand.selected()]
                     if self._market_filters and self.demand.selected()
                     else ()),
        )
        # A value sitting at the widget's minimum/maximum means "no filter".
        if self.level_min.value() > self.level_min.minimum():
            state.level_min = self.level_min.value()
        if self.level_max.value() < self.level_max.maximum():
            state.level_max = self.level_max.value()
        return state

    def getSort(self) -> tuple:
        return (self.sort_key.currentData() or "name",
                self.sort_dir.isChecked())

    def restoreState(self, state: Dict[str, Any]) -> None:
        self.rarity.setCurrentText(str(state.get("rarity") or "")) or None
        self.trend.setCurrentText(str(state.get("trend") or "")) or None
        self.demand.setCurrentText(str(state.get("demand") or "")) or None
        if state.get("level_min") is not None:
            self.level_min.setValue(int(state["level_min"]))
        if state.get("level_max") is not None:
            self.level_max.setValue(int(state["level_max"]))
        sort_key = state.get("sort_key", "name")
        index = self.sort_key.findData(sort_key)
        if index >= 0:
            self.sort_key.setCurrentIndex(index)
        descending = bool(state.get("descending", True))
        if self.sort_dir.isChecked() != descending:
            self.sort_dir.click()

    def clearAll(self) -> None:
        for combo in (self.rarity, self.trend, self.demand):
            combo.setCurrentIndex(0)
        self.level_min.setValue(self.level_min.minimum())
        self.level_max.setValue(self.level_max.maximum())
        self._emit()

    # -- internals --------------------------------------------------------------
    def _on_level_min(self, value: int) -> None:
        if self._level_sync:
            return
        if value > self.level_max.value():
            self._level_sync = True
            self.level_max.setValue(value)
            self._level_sync = False
        self._emit()

    def _on_level_max(self, value: int) -> None:
        if self._level_sync:
            return
        if value < self.level_min.value():
            self._level_sync = True
            self.level_min.setValue(value)
            self._level_sync = False
        self._emit()

    def _toggle_dir(self) -> None:
        # checked == descending
        self.sort_dir.setText("▼ Desc" if self.sort_dir.isChecked() else "▲ Asc")
        self._emit()

    def _emit(self) -> None:
        self.filtersChanged.emit()
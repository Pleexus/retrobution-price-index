"""Side panel showing full details for the selected inventory item."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.ui import theme
from app.ui.item_card import (BadgeLabel, FavoriteButton, _rarity_color,
                              _render_image)


class ItemDetailsPanel(QFrame):
    """Displays every available attribute of the selected item."""

    favoriteToggled = Signal(str, bool)

    WIDTH = 330

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("detailsPanel")
        self.setFixedWidth(self.WIDTH)
        self._item: Optional[Dict[str, Any]] = None

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(18, 16, 18, 16)
        self._root.setSpacing(10)

        self._placeholder = QLabel("Select an item to inspect it.")
        self._placeholder.setObjectName("emptyState")
        self._placeholder.setWordWrap(True)
        self._root.addWidget(self._placeholder)

        # --- detail widgets (hidden until an item is selected) ---
        self._stack = QWidget()
        stack_layout = QVBoxLayout(self._stack)
        stack_layout.setContentsMargins(0, 0, 0, 0)
        stack_layout.setSpacing(8)

        self._image_label = QLabel()
        self._image_label.setAlignment(Qt.AlignCenter)
        self._image_label.setFixedHeight(150)
        stack_layout.addWidget(self._image_label)

        self._name_label = QLabel()
        self._name_label.setObjectName("detailName")
        self._name_label.setWordWrap(True)
        stack_layout.addWidget(self._name_label)

        # Compact rarity badge (same visual language as the inventory cards)
        # placed right under the name, with the favourite toggle balanced on
        # the right of the same row.
        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        self._rarity_badge = BadgeLabel("", _rarity_color(None))
        self._rarity_badge.hide()
        meta_row.addWidget(self._rarity_badge)
        meta_row.addStretch(1)
        self._fav = FavoriteButton()
        self._fav.setFixedSize(30, 30)
        self._fav.clicked.connect(self._on_favorite)
        meta_row.addWidget(self._fav)
        stack_layout.addLayout(meta_row)

        self._grid = QGridLayout()
        self._grid.setVerticalSpacing(8)
        self._grid.setColumnStretch(1, 1)
        stack_layout.addLayout(self._grid)

        buttons = QHBoxLayout()
        self._copy_name = QPushButton("Copy name")
        self._copy_name.clicked.connect(lambda: self._copy("name"))
        self._copy_id = QPushButton("Copy ID")
        self._copy_id.clicked.connect(lambda: self._copy("id"))
        buttons.addWidget(self._copy_name)
        buttons.addWidget(self._copy_id)
        stack_layout.addLayout(buttons)

        # Absorb spare vertical space here so the name/attribute block keeps
        # its natural height instead of being stretched by the scroll area.
        stack_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self._stack)
        self._root.addWidget(scroll, 1)

        self._stack.setVisible(False)
        self.clear()

    # -- public API -----------------------------------------------------------
    def setItem(self, item: Optional[Dict[str, Any]]) -> None:
        self._item = dict(item) if item else None
        if not self._item:
            self.clear()
            return
        self._placeholder.setVisible(False)
        self._stack.setVisible(True)

        item = self._item
        self._image_label.setPixmap(_render_image(item, 150).pixmap())
        self._name_label.setText(str(item.get("name") or "Unnamed item"))

        rarity = item.get("rarity")
        if rarity:
            self._rarity_badge._color = QColor(_rarity_color(rarity))
            self._rarity_badge.setText(str(rarity))
            self._rarity_badge.setToolTip(f"Rarity: {rarity}")
            self._rarity_badge.show()
            self._rarity_badge.update()
        else:
            self._rarity_badge.hide()

        self._fav.setFavorite(bool(item.get("favorite")))

        rows = [
            ("CATEGORY", item.get("category")),
            ("SECTION / SET", item.get("section")),
            ("ITEM LEVEL", item.get("level")),
            ("PRICE (GUIDE)", item.get("price_raw")),
            ("TREND", item.get("trend")),
            ("DEMAND", item.get("demand")),
            (str(item.get("source_label") or "SOURCE").upper(),
             item.get("source_value")),
            ("ITEM ID", item.get("id")),
            ("SOURCE REFERENCE",
             f"{item.get('source_sheet')}!{item.get('source_cell')}"
             if item.get("source_sheet") else None),
        ]
        # FusionFall wiki enrichment (drops + crate chances), if available.
        wiki = item.get("wiki")
        if isinstance(wiki, dict):
            from app import wiki as wiki_mod

            if wiki.get("description"):
                rows.append(("DESCRIPTION", wiki["description"]))

            def _icon_html(icon_name):
                path = wiki_mod.icon_local_path(icon_name)
                if not path:
                    return ""
                from PySide6.QtCore import QUrl
                url = QUrl.fromLocalFile(str(path)).toString()
                return (f'<img width="28" height="28" src="{url}" '
                        f'align="middle"> ')

            vendors = wiki.get("vendors") or []
            if vendors:
                lines = []
                for v in vendors:
                    line = _icon_html(v.get("icon")) + f"{v.get('name')}"
                    price = v.get("price")
                    if isinstance(price, (int, float)):
                        line += f" - {wiki_mod.format_taros(price)}"
                    if v.get("area"):
                        line += f" [{v['area']}]"
                    lines.append(line)
                rows.append(("SOLD BY", "<br>".join(lines), "html"))

            drops = wiki.get("drops") or []
            if drops:
                lines = []
                for d in drops:
                    line = _icon_html(d.get("icon")) + f"{d.get('name')} ({d.get('kind')})"
                    prob = d.get("boy_probability")
                    if prob is not None:
                        line += f" - {prob * 100:.1f}% (boys)"
                    prob = d.get("girl_probability")
                    if prob is not None:
                        line += f" / {prob * 100:.1f}% (girls)"
                    if d.get("area"):
                        line += f" [{d['area']}]"
                    lines.append(line)
                rows.append(("MONSTER DROP", "<br>".join(lines), "html"))
            def _src_lines(entries, show_area=True):
                out = []
                for d in entries:
                    line = _icon_html(d.get("icon")) + f"{d.get('name')}"
                    prob = d.get("boy_probability")
                    if prob is not None:
                        line += f" - {prob * 100:.2f}% (boys)"
                    prob = d.get("girl_probability")
                    if prob is not None:
                        line += f" / {prob * 100:.2f}% (girls)"
                    if show_area and d.get("area"):
                        line += f" [{d['area']}]"
                    out.append(line)
                return "<br>".join(out)

            mission = wiki.get("mission") or []
            if mission:
                rows.append(("MISSION CRATE DROP", _src_lines(mission), "html"))
            races = wiki.get("races") or []
            if races:
                rows.append(("RACE DROP", _src_lines(races), "html"))
            starters = wiki.get("starters") or []
            if starters:
                rows.append(("STARTER DROP",
                             _src_lines(starters, show_area=False), "html"))
            contents = wiki.get("crate_contents") or []
            if contents:
                lines = []
                for c in contents:
                    prob = c.get("boy_probability")
                    line = _icon_html(c.get("icon")) + f"{c.get('name')}"
                    if prob:
                        line += f" - {prob * 100:.3f}%"
                        odds = f" (~1/{round(1 / prob)})"
                        line += odds
                    lines.append(line)
                rows.append(("CRATE DROPS", "<br>".join(lines), "html"))
            crates = wiki.get("crates") or []
            if crates:
                lines = []
                for c in crates:
                    line = _icon_html(c.get("icon")) + (c.get("name") or "crate")
                    prob = c.get("boy_probability")
                    if prob is not None:
                        line += f" - {prob * 100:.2f}% (boys)"
                    prob = c.get("girl_probability")
                    if prob is not None:
                        line += f" / {prob * 100:.2f}% (girls)"
                    lines.append(line)
                rows.append(("CONTAINING CRATES", "<br>".join(lines), "html"))
            if wiki.get("url"):
                rows.append(("WIKI", f"<a href=\"{wiki['url']}\">{wiki['url']}</a>", True))

        # _rebuild_grid removes the previous widgets and re-adds them.
        self._rebuild_grid(rows)

    def clear(self) -> None:
        self._item = None
        self._stack.setVisible(False)
        self._placeholder.setVisible(True)

    # -- internals --------------------------------------------------------------
    def _rebuild_grid(self, rows) -> None:
        # Remove previous widgets.
        while self._grid.count():
            layout_item = self._grid.takeAt(0)
            if layout_item is None:
                break
            widget = layout_item.widget()
            if widget is not None:
                # Delete without reparenting: setParent(None) turns the
                # widget into a temporary top-level window on Windows, which
                # flashes on screen as a stray "popup" when toggling
                # favorites. deleteLater() on a child widget is sufficient.
                widget.deleteLater()

        row = 0
        for entry in rows:
            label_text, value = entry[0], entry[1]
            kind = entry[2] if len(entry) > 2 else None
            if value in (None, "", []):
                continue
            label = QLabel(str(label_text))
            label.setObjectName("detailLabel")
            value_label = QLabel(str(value))
            value_label.setObjectName("detailValue")
            value_label.setWordWrap(True)
            value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            if kind == "html":
                value_label.setTextFormat(Qt.RichText)
                value_label.setTextInteractionFlags(
                    Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
            elif kind is True:
                value_label.setTextFormat(Qt.RichText)
                value_label.setOpenExternalLinks(True)
                value_label.setTextInteractionFlags(
                    Qt.LinksAccessibleByMouse | Qt.TextSelectableByMouse)
            self._grid.addWidget(label, row, 0, Qt.AlignTop)
            self._grid.addWidget(value_label, row, 1)
            row += 1

        # Original source fields (preserved verbatim).
        raw = (self._item or {}).get("raw")
        if raw:
            try:
                pretty = json.dumps(raw, ensure_ascii=False, indent=2)
            except TypeError:
                pretty = str(raw)
            label = QLabel("ORIGINAL SOURCE FIELDS")
            label.setObjectName("detailLabel")
            value = QLabel(pretty)
            value.setObjectName("detailValue")
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self._grid.addWidget(label, row, 0, Qt.AlignTop)
            self._grid.addWidget(value, row, 1)

    def _copy(self, what: str) -> None:
        from PySide6.QtWidgets import QApplication

        if not self._item:
            return
        text = str(self._item.get("name") or "") if what == "name" \
            else str(self._item.get("id") or "")
        QApplication.clipboard().setText(text)

    def _on_favorite(self) -> None:
        if self._item:
            self.favoriteToggled.emit(self._item["id"], self._fav.isChecked())
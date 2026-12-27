"""Main application window: dashboard, navigation, inventory and sync."""
from __future__ import annotations

import csv
import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, QSettings, Qt, QTimer, Signal, QThread
from PySide6.QtGui import QAction, QColor, QIcon, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import __app_name__, __version__, config
from app.data_processor import normalize_name
from app.database import InventoryDatabase
from app.filters import categories_with_counts, query_items
from app.scraper import SourceUnavailableError
from app.ui.filter_bar import FilterBar
from app.ui.inventory_view import InventoryView
from app.ui.item_details import ItemDetailsPanel
from app.ui import theme

log = logging.getLogger(__name__)

ALL_ITEMS_KEY = "__all__"
FAVORITES_KEY = "__favorites__"
WIKI_ALL_KEY = "__wiki__"
WIKI_DROPS_KEY = "__wiki_drops__"
WIKI_CRATES_KEY = "__wiki_crates__"
WIKI_KEYS = (WIKI_ALL_KEY, WIKI_DROPS_KEY, WIKI_CRATES_KEY)


class IconWorker(QObject):
    """Background downloader for all wiki item icons (card photos)."""

    done = Signal()

    def __init__(self, icon_names) -> None:
        super().__init__()
        self._names = list(icon_names)

    def run(self) -> None:
        try:
            from app import wiki
            wiki.ensure_icons(self._names)
        except Exception:  # noqa: BLE001
            log.warning("Wiki icon download failed", exc_info=True)
        self.done.emit()


class SyncWorker(QObject):
    """Background worker: download -> parse -> store in SQLite."""

    finished = Signal(dict)   # {"stats": {...}, "status": str}
    failed = Signal(str)

    def run(self) -> None:
        try:
            from app import data_processor, scraper

            log.info("Sync worker: fetching source workbook…")
            payload, from_cache, status = scraper.fetch_workbook(force_remote=True)
            log.info("Sync worker: workbook received, parsing…")
            items = data_processor.parse_all(payload)
            if not items:
                self.failed.emit("Source returned no recognizable items.")
                return
            stats = self._db.sync_items(items)
            self._db.set_meta("source_status", "Online" if not from_cache
                              else "cached (offline)")

            # Best-effort wiki enrichment (drops + crate chances). Never
            # fatal: the inventory itself is already stored at this point.
            wiki_matches = 0
            try:
                from app import wiki

                payload = wiki.fetch_wiki_payload()
                lookup = wiki.build_lookup(payload)
                matches = wiki.enrich_items(self._db.get_all_items(), lookup)
                for item_id, summary in matches.items():
                    self._db.set_wiki(item_id, json.dumps(summary,
                                                           ensure_ascii=False))
                known = {i["id"] for i in self._db.get_all_items()}
                self._db.clear_wiki_missing(known)
                wiki_matches = len(matches)
            except Exception:  # noqa: BLE001
                log.warning("Wiki enrichment skipped", exc_info=True)

            self.finished.emit({"stats": stats, "status": status,
                                "count": len(items),
                                "wiki_matches": wiki_matches})
        except SourceUnavailableError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001
            log.exception("Sync failed")
            self.failed.emit(f"{type(exc).__name__}: {exc}")

    def __init__(self, db: InventoryDatabase) -> None:
        super().__init__()
        self._db = db


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.db = InventoryDatabase()
        self.settings = QSettings(config.ORG_NAME, config.APP_SETTINGS_NAME)
        self._all_items: List[Dict[str, Any]] = []
        self._wiki_items: List[Dict[str, Any]] = []
        self._wiki_icons_thread: Optional[QThread] = None
        self._wiki_icons_worker = None  # strong ref keeps the worker alive
        self._wiki_icons_done = False
        self._selected_item: Optional[Dict[str, Any]] = None
        self._sync_thread: Optional[QThread] = None
        self._sync_worker: Optional[SyncWorker] = None
        self._theme = "dark"
        self._search_debounce = QTimer(self)
        self._search_debounce.setSingleShot(True)
        self._search_debounce.setInterval(180)
        self._search_debounce.timeout.connect(self._on_search)

        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.resize(1440, 860)
        self._build_ui()
        self._apply_theme(self.settings.value("theme", "dark"))
        self._load_from_db()
        self._restore_preferences()

        if not self._all_items:
            QTimer.singleShot(150, self.refresh_inventory)

    # ------------------------------------------------------------------ UI --
    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(central)

        # ---- header --------------------------------------------------------
        header = QFrame()
        header.setObjectName("headerBar")
        header.setFixedHeight(64)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 8, 18, 8)
        header_layout.setSpacing(12)

        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title = QLabel(__app_name__)
        title.setObjectName("appTitle")
        subtitle = QLabel("FUSIONFALL RETROBUTION \u00b7 Community Price Guide for Notable Items")
        subtitle.setObjectName("appSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header_layout.addLayout(title_box)
        header_layout.addStretch(1)

        self.search_edit = QLineEdit()
        self.search_edit.setObjectName("searchEdit")
        self.search_edit.setPlaceholderText(
            "Search items, IDs, locations, trends…  (Ctrl+F)")
        self.search_edit.setFixedWidth(380)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(
            lambda: self._search_debounce.start())
        header_layout.addWidget(self.search_edit)

        self.refresh_btn = QPushButton("⟳ Refresh Inventory")
        self.refresh_btn.setObjectName("syncButton")
        self.refresh_btn.setToolTip(
            "Download the latest spreadsheet, update the local database "
            "and refresh the view")
        self.refresh_btn.clicked.connect(self.refresh_inventory)
        header_layout.addWidget(self.refresh_btn)

        self.view_toggle = QPushButton("☰ List")
        self.view_toggle.setToolTip("Toggle between grid and list display")
        self.view_toggle.clicked.connect(self._toggle_view_mode)
        header_layout.addWidget(self.view_toggle)

        self.export_btn = QPushButton("⤓ Export CSV")
        self.export_btn.setToolTip("Export the currently displayed items")
        self.export_btn.clicked.connect(self.export_csv)
        header_layout.addWidget(self.export_btn)

        self.theme_btn = QPushButton("☀ Light")
        self.theme_btn.setToolTip("Toggle light / dark theme")
        self.theme_btn.clicked.connect(self._toggle_theme)
        header_layout.addWidget(self.theme_btn)

        self.help_btn = QPushButton("?")
        self.help_btn.setToolTip("Credits & about")
        self.help_btn.setFixedWidth(36)
        # Regular weight but larger: a plain bold 15px "?" rendered as a
        # smudge at small sizes, so use a bigger, clearly-formed glyph.
        help_font = self.help_btn.font()
        help_font.setPointSize(13)
        self.help_btn.setFont(help_font)
        self.help_btn.clicked.connect(self._show_credits)
        header_layout.addWidget(self.help_btn)

        root.addWidget(header)

        # ---- stats strip ----------------------------------------------------
        stats_bar = QHBoxLayout()
        stats_bar.setContentsMargins(18, 14, 18, 6)
        stats_bar.setSpacing(12)
        self._stat_widgets: Dict[str, tuple] = {}
        for key, caption in [
            ("total", "TOTAL ITEMS"),
            ("unique", "UNIQUE ITEMS"),
            ("categories", "CATEGORIES"),
            ("sync", "LAST SYNC"),
            ("status", "SOURCE STATUS"),
        ]:
            card = QFrame()
            card.setObjectName("statCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(14, 8, 14, 8)
            card_layout.setSpacing(2)
            value = QLabel("-")
            value.setObjectName("statValue")
            cap = QLabel(caption)
            cap.setObjectName("statCaption")
            card_layout.addWidget(value)
            card_layout.addWidget(cap)
            stats_bar.addWidget(card)
            self._stat_widgets[key] = (value, cap)
        stats_bar.addStretch(2)
        root.addLayout(stats_bar)

        # ---- body -------------------------------------------------------------
        body = QHBoxLayout()
        body.setContentsMargins(0, 6, 0, 0)
        body.setSpacing(0)
        root.addLayout(body, 1)

        # sidebar
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(240)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(10, 12, 10, 12)
        sidebar_layout.setSpacing(6)
        sb_title = QLabel("INVENTORY")
        sb_title.setObjectName("sidebarTitle")
        sidebar_layout.addWidget(sb_title)

        self.category_list = QListWidget()
        self.category_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.category_list.currentRowChanged.connect(self._on_category_selected)
        sidebar_layout.addWidget(self.category_list, 1)
        body.addWidget(sidebar)

        # center: filter bar + inventory grid
        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(10)

        self.filter_bar = FilterBar()
        self.filter_bar.filtersChanged.connect(self.apply_query)
        center_layout.addWidget(self.filter_bar)

        self.inventory_view = InventoryView()
        self.inventory_view.itemClicked.connect(self.show_item_details)
        self.inventory_view.favoriteToggled.connect(self.toggle_favorite)
        center_layout.addWidget(self.inventory_view, 1)
        body.addWidget(center, 1)

        # details panel
        self.details_panel = ItemDetailsPanel()
        self.details_panel.favoriteToggled.connect(self.toggle_favorite)
        body.addWidget(self.details_panel)

        # ---- status bar ------------------------------------------------------
        status_bar = QFrame()
        status_bar.setObjectName("statusBar")
        status_bar.setFixedHeight(28)
        status_layout = QHBoxLayout(status_bar)
        status_layout.setContentsMargins(18, 0, 18, 0)
        self.status_label = QLabel("Ready.")
        self.status_label.setObjectName("statusLabel")
        status_layout.addWidget(self.status_label)
        status_layout.addStretch(1)
        count = QLabel(f"{__app_name__} v{__version__}")
        count.setObjectName("statusLabel")
        status_layout.addWidget(count)
        root.addWidget(status_bar)

        # keyboard shortcut for search focus
        search_action = QAction(self)
        search_action.setShortcut("Ctrl+F")
        search_action.triggered.connect(
            lambda: (self.search_edit.setFocus(),
                     self.search_edit.selectAll()))
        self.addAction(search_action)

    # ------------------------------------------------------- data loading --
    def _load_from_db(self) -> None:
        try:
            self._all_items = self.db.get_all_items()
        except Exception:  # noqa: BLE001
            log.exception("Failed to read items from database")
            self._all_items = []
        try:
            from app import wiki as wiki_mod
            payload = wiki_mod.fetch_wiki_payload()
            self._wiki_items = wiki_mod.build_wiki_items(payload)
        except Exception:  # noqa: BLE001
            log.warning("Wiki inventory unavailable", exc_info=True)
            self._wiki_items = []
        last_sync = self.db.get_meta("last_sync") or "never"
        status = self.db.get_meta("source_status") or "Not Synced"
        if status.lower() == "online":
            status = "Online"
        elif status.lower() == "not synced":
            status = "Not Synced"
        self._stat_widgets["sync"][0].setText(last_sync)
        self._stat_widgets["status"][0].setText(status)
        self._update_stats()
        # Populate the filter facets and derive the level range from real data.
        self.filter_bar.setFacets(self._all_items)
        self._rebuild_categories()
        self.apply_query()
        self._apply_stat_colors()

    def _update_stats(self) -> None:
        items = self._all_items
        unique = len({normalize_name(i.get("name", "")) for i in items})
        cats = len({i.get("category") for i in items})
        self._stat_widgets["total"][0].setText(f"{len(items):,}")
        self._stat_widgets["unique"][0].setText(f"{unique:,}")
        self._stat_widgets["categories"][0].setText(f"{cats:,}")

    def _rebuild_categories(self, selected_key: Optional[str] = None) -> None:
        self.category_list.blockSignals(True)
        self.category_list.clear()

        def add_header(text: str) -> None:
            header = QListWidgetItem(text)
            header.setFlags(Qt.ItemIsEnabled)
            font = header.font()
            font.setBold(True)
            header.setFont(font)
            header.setForeground(QColor(theme.current_palette()["muted"]))
            self.category_list.addItem(header)

        add_header("PRICE GUIDE")

        all_item = QListWidgetItem(f"All Items  ({len(self._all_items):,})")
        all_item.setData(Qt.UserRole, ALL_ITEMS_KEY)
        self.category_list.addItem(all_item)

        for category, count in categories_with_counts(self._all_items):
            item = QListWidgetItem(f"{category}  ({count:,})")
            item.setData(Qt.UserRole, category)
            self.category_list.addItem(item)

        add_header("ITEM DROP DETAILS")

        wiki_all = QListWidgetItem(f"All Wiki Items  ({len(self._wiki_items):,})")
        wiki_all.setData(Qt.UserRole, WIKI_ALL_KEY)
        self.category_list.addItem(wiki_all)

        with_drops = sum(1 for i in self._wiki_items
                         if (i.get("wiki") or {}).get("drops"))
        wiki_drops = QListWidgetItem(f"With Monster Drops  ({with_drops:,})")
        wiki_drops.setData(Qt.UserRole, WIKI_DROPS_KEY)
        self.category_list.addItem(wiki_drops)

        with_crates = sum(1 for i in self._wiki_items
                          if (i.get("wiki") or {}).get("crates"))
        wiki_crates = QListWidgetItem(f"With Crate Chances  ({with_crates:,})")
        wiki_crates.setData(Qt.UserRole, WIKI_CRATES_KEY)
        self.category_list.addItem(wiki_crates)

        add_header("FAVORITES")

        pool = self._all_items + self._wiki_items
        fav_count = sum(1 for i in pool if i.get("favorite"))
        fav_item = QListWidgetItem(f"★ All Favorites  ({fav_count})")
        fav_item.setData(Qt.UserRole, FAVORITES_KEY)
        self.category_list.addItem(fav_item)

        # Restore or set default selection.
        target = selected_key or self.settings.value("category", ALL_ITEMS_KEY)
        for row in range(self.category_list.count()):
            if self.category_list.item(row).data(Qt.UserRole) == target:
                self.category_list.setCurrentRow(row)
                break
        else:
            self.category_list.setCurrentRow(0)
        self.category_list.blockSignals(False)
        self._on_category_selected(self.category_list.currentRow())

    def _selected_category(self) -> str:
        item = self.category_list.currentItem()
        return item.data(Qt.UserRole) if item else ALL_ITEMS_KEY

    def _on_category_selected(self, row: int) -> None:
        item = self.category_list.item(row)
        key = item.data(Qt.UserRole) if item else ALL_ITEMS_KEY
        self.settings.setValue("category", key)
        self._maybe_download_wiki_icons()
        self.apply_query()

    def _maybe_download_wiki_icons(self) -> None:
        """Once per session, fetch all wiki item photos in the background."""
        if self._wiki_icons_done or self._wiki_icons_thread is not None:
            return
        if not self._wiki_items:
            return
        self._wiki_icons_done = True
        names = [(i.get("wiki") or {}).get("icon") for i in self._wiki_items]
        worker = IconWorker([n for n in names if n])
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.done.connect(thread.quit)
        worker.done.connect(self._on_wiki_icons_done)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        # Keep a strong Python reference: without it the worker object is
        # garbage-collected and thread.started never invokes worker.run.
        self._wiki_icons_worker = worker
        self._wiki_icons_thread = thread
        thread.start()

    def _on_wiki_icons_done(self) -> None:
        """Drop cached placeholders so cards re-render with real photos."""
        from app.ui import item_card
        item_card._IMAGE_CACHE.clear()
        self.apply_query()

    # ------------------------------------------------------------ querying --
    def _visible_items(self) -> List[Dict[str, Any]]:
        category = self._selected_category()
        if category in WIKI_KEYS:
            items = self._wiki_items
            if category == WIKI_DROPS_KEY:
                items = [i for i in items if (i.get("wiki") or {}).get("drops")]
            elif category == WIKI_CRATES_KEY:
                items = [i for i in items
                         if (i.get("wiki") or {}).get("crates")]
        elif category == FAVORITES_KEY:
            items = [i for i in self._all_items + self._wiki_items
                     if i.get("favorite")]
        elif category not in (ALL_ITEMS_KEY, None):
            items = [i for i in self._all_items if i.get("category") == category]
        else:
            items = self._all_items

        state = self.filter_bar.getState()
        sort_key, descending = self.filter_bar.getSort()
        return query_items(items, self.search_edit.text(), state,
                           sort_key, descending)

    def apply_query(self) -> None:
        visible = self._visible_items()
        self.inventory_view.setItems(visible)
        category = self._selected_category()
        if category in WIKI_KEYS:
            total = len(self._wiki_items)
        else:
            total = len(self._all_items)
        self.status_label.setText(
            f"Showing {len(visible):,} of {total:,} items"
            + (f" in “{category}”"
               if category not in (ALL_ITEMS_KEY, None) else "")
        )
        if self._selected_item:
            refreshed = next(
                (i for i in visible if i["id"] == self._selected_item["id"]),
                None)
            if refreshed:
                self.details_panel.setItem(refreshed)
                self._selected_item = refreshed
            else:
                self._selected_item = None
                self.details_panel.clear()

    def _on_search(self) -> None:
        self.apply_query()

    # --------------------------------------------------------- item actions --
    def show_item_details(self, item_id: str) -> None:
        item = next((i for i in self._all_items if i.get("id") == item_id), None)
        is_wiki = item is None
        if is_wiki:
            item = next((i for i in self._wiki_items
                         if i.get("id") == item_id), None)
        self._selected_item = item
        self.inventory_view.setSelected(item_id)
        if item is not None and not is_wiki:
            try:
                item["wiki"] = self.db.get_wiki(item_id)
                if isinstance(item["wiki"], dict):
                    # Lazily fetch monster/crate photos for this item.
                    from app import wiki as wiki_mod
                    wiki_mod.ensure_icons(wiki_mod.collect_icon_names(
                        item["wiki"]))
            except Exception:  # noqa: BLE001
                log.warning("Wiki lookup failed for %s", item_id,
                            exc_info=True)
                item["wiki"] = None
        elif item is not None:
            # Wiki-tab item: ensure its photos are cached, then refresh
            # both the details panel and the grid/list card.
            try:
                from app import wiki as wiki_mod
                from app.ui import item_card
                summary = item.get("wiki") or {}
                if summary:
                    wiki_mod.ensure_icons(wiki_mod.collect_icon_names(summary))
                    for key in [k for k in item_card._IMAGE_CACHE
                                if k[0] == item_id]:
                        item_card._IMAGE_CACHE.pop(key, None)
                    self.inventory_view.refresh_cards()
            except Exception:  # noqa: BLE001
                log.warning("Wiki icon fetch failed for %s", item_id,
                            exc_info=True)
        self.details_panel.setItem(item)

    def toggle_favorite(self, item_id: str, favorite: bool) -> None:
        try:
            self.db.set_favorite(item_id, favorite)
        except Exception:  # noqa: BLE001
            log.exception("Failed to persist favorite %s", item_id)
            self.status_label.setText("Could not save favorite (database error).")
            return
        for item in self._all_items:
            if item.get("id") == item_id:
                item["favorite"] = 1 if favorite else 0
        for item in self._wiki_items:
            if item.get("id") == item_id:
                item["favorite"] = 1 if favorite else 0
        if self._selected_item and self._selected_item.get("id") == item_id:
            self._selected_item["favorite"] = 1 if favorite else 0
            self.details_panel.setItem(self._selected_item)
        self._rebuild_categories(self._selected_category())
        self.apply_query()

    # ------------------------------------------------------------- syncing --
    def refresh_inventory(self) -> None:
        if self._sync_thread is not None and self._sync_thread.isRunning():
            return
        self.refresh_btn.setEnabled(False)
        self.refresh_btn.setText("⟳ Syncing…")
        self.status_label.setText("Contacting Google Sheets…")

        worker = SyncWorker(self.db)
        thread = QThread(self)
        worker.moveToThread(thread)
        self._sync_thread = thread
        self._sync_worker = worker  # keep a strong reference alive
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_sync_finished)
        worker.failed.connect(self._on_sync_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.start()

    def _on_sync_finished(self, result: dict) -> None:
        stats = result["stats"]
        self._load_from_db()
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText("⟳ Refresh Inventory")
        wiki_matches = result.get("wiki_matches", 0)
        wiki_note = (f"\nWiki data matched: {wiki_matches:,} items" 
                     if wiki_matches else "")
        self.status_label.setText(
            f"Sync complete: +{stats['added']} new, "
            f"~{stats['updated']} updated, -{stats['removed']} removed."
        )
        QMessageBox.information(
            self, "Sync complete",
            f"Inventory synchronized from the spreadsheet.\n\n"
            f"New items: {stats['added']}\n"
            f"Updated items: {stats['updated']}\n"
            f"Removed items: {stats['removed']}\n"
            f"Total items now: {len(self._all_items):,}"
            f"{wiki_note}"
        )

    def _on_sync_failed(self, message: str) -> None:
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText("⟳ Refresh Inventory")
        self.status_label.setText("Sync failed - showing cached data.")
        self._stat_widgets["status"][0].setText("offline (cached)")
        self._apply_stat_colors()
        self._load_from_db()
        if self._all_items:
            self.status_label.setText(
                "Sync failed - showing previously cached inventory.")
        else:
            QMessageBox.warning(
                self, "Sync failed",
                f"Could not retrieve the spreadsheet:\n\n{message}\n\n"
                "No cached data is available yet."
            )

    # -------------------------------------------------------------- extras --
    def export_csv(self) -> None:
        items = self._visible_items()
        if not items:
            QMessageBox.information(self, "Export", "Nothing to export.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export inventory", "fusionfall_inventory.csv",
            "CSV files (*.csv)")
        if not path:
            return
        try:
            fields = ["id", "name", "category", "section", "level", "rarity",
                      "price_raw", "trend", "demand", "source_label",
                      "source_value", "source_sheet", "source_cell"]
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fields,
                                        extrasaction="ignore")
                writer.writeheader()
                for item in items:
                    writer.writerow(item)
            self.status_label.setText(f"Exported {len(items):,} items to {path}")
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))

    def _toggle_view_mode(self) -> None:
        current = "list" if self.inventory_view._mode == "grid" else "grid"
        self.inventory_view.setMode(current)
        self.view_toggle.setText("▦ Grid" if current == "list" else "☰ List")
        self.settings.setValue("view_mode", current)

    def _apply_stat_colors(self) -> None:
        """Color the stat-card values: green counters, and status green when
        the source is online / red when offline or never synced."""
        palette = theme.current_palette()
        green = palette.get("success", "#3ddc84")
        for key in ("total", "unique", "categories", "sync"):
            self._stat_widgets[key][0].setStyleSheet(f"color: {green};")
        status = (self._stat_widgets["status"][0].text() or "").lower()
        online = "offline" not in status and "not synced" not in status
        color = green if online else palette.get("danger", "#ff5c6c")
        self._stat_widgets["status"][0].setStyleSheet(f"color: {color};")

    def _toggle_theme(self) -> None:
        self._apply_theme("light" if self._theme == "dark" else "dark")
        self.settings.setValue("theme", self._theme)

    def _show_credits(self) -> None:
        """Show the source-maintainer and developer credits dialog."""
        box = QMessageBox(self)
        box.setObjectName("creditsDialog")
        box.setWindowTitle("Credits - RETROBUTION PRICE INDEX")
        box.setTextFormat(Qt.RichText)
        box.setText(
            "<h3 style='margin-bottom:4px;'>RETROBUTION PRICE INDEX</h3>"
            "<p style='margin-top:0;'>FusionFall Retrobution community "
            "price guide, synced from the public spreadsheet.</p>"
            "<p><b>Maintainers:</b><br>"
            "Captain&nbsp;Wise<br>Jman<br>AgentAbyys</p>"
            "<p><b>Developer:</b> Dead&nbsp;Pixel - "
            "<a href='https://github.com/Pleexus'>github.com/Pleexus</a></p>"
        )
        box.setStandardButtons(QMessageBox.Ok)
        box.exec()

    def _apply_theme(self, name: str) -> None:
        self._theme = name if name in ("dark", "light") else "dark"
        palette = theme.LIGHT if self._theme == "light" else theme.DARK
        theme.set_current_palette(palette)
        self.setStyleSheet(theme.build_qss(palette))
        self.theme_btn.setText("☾ Dark" if self._theme == "light" else "☀ Light")
        self._apply_stat_colors()

    # ------------------------------------------------------- preferences --
    def _restore_preferences(self) -> None:
        mode = self.settings.value("view_mode", "grid")
        if mode == "list":
            self.inventory_view.setMode("list")
            self.view_toggle.setText("▦ Grid")
        try:
            saved = self.settings.value("filters", {})
            if isinstance(saved, dict) and saved:
                self.filter_bar.restoreState(saved)
        except Exception:  # noqa: BLE001
            log.debug("Could not restore filter preferences", exc_info=True)

    def closeEvent(self, event) -> None:  # noqa: N802
        try:
            state = self.filter_bar.getState()
            sort_key, descending = self.filter_bar.getSort()
            self.settings.setValue("filters", {
                "rarity": (state.rarities or [None])[0],
                "trend": (state.trends or [None])[0],
                "demand": (state.demands or [None])[0],
                "level_min": state.level_min,
                "level_max": state.level_max,
                "sort_key": sort_key,
                "descending": descending,
            })
            self.settings.sync()
        except Exception:  # noqa: BLE001
            log.debug("Could not save preferences", exc_info=True)
        if self._sync_thread is not None:
            self._sync_thread.quit()
            self._sync_thread.wait(3000)
        self.db.close()
        super().closeEvent(event)
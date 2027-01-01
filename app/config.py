"""Application configuration, paths and logging setup.

All source-of-truth constants live here so the rest of the application never
hard-codes URLs or paths.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
# When frozen (PyInstaller), runtime data lives next to the executable, while
# bundled assets are read from the PyInstaller extraction folder (_MEIPASS).
if getattr(sys, "frozen", False):
    PROJECT_ROOT = Path(sys.executable).resolve().parent
    _BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", str(PROJECT_ROOT)))
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
    _BUNDLE_DIR = PROJECT_ROOT
ASSETS_DIR = _BUNDLE_DIR / "assets"
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "inventory.db"
CACHE_XLSX_PATH = DATA_DIR / "source_workbook.xlsx"
WIKI_CACHE_PATH = DATA_DIR / "wiki_cache.json"
WIKI_ICON_DIR = DATA_DIR / "wiki_icons"
LOG_PATH = DATA_DIR / "inventory_explorer.log"
APP_ICON_PATH = ASSETS_DIR / "retrobution_price_index_taros.ico"

for _d in (ASSETS_DIR, DATA_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Data source
# ---------------------------------------------------------------------------
# Public Google Spreadsheet: "FusionFall Retrobution Community Price Guide".
# No authentication required (anyone with the link can view/export).
SPREADSHEET_ID = "15ObDHwLa7rrd0b54RLJCJEsEIEtUHnEjtqV3kQBUCu4"
SPREADSHEET_URL = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit"

# The XLSX export delivers every worksheet AND the embedded cell images in a
# single request, which the CSV export cannot do (images are dropped, and the
# htmlview rendering truncates large sheets).
XLSX_EXPORT_URL = (
    f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/export?format=xlsx"
)

# Worksheet gid map (discovered from the spreadsheet; kept for documentation
# and for optional per-sheet CSV exports).
SHEET_GIDS = {
    "Information": 1242352865,
    "Most Valued Items": 1298819833,
    "Code Items": 638443911,
    "Base-Game Items": 0,
    "Racing Items": 1919866827,
    "Event Items": 999778758,
    "World Boss Items": 139264045,
    "ALL Sets Together": 1512434967,
    "Change Log": 102124706,
}

# Sheets that do not contain unique inventory data:
#   * "Information" / "Change Log" - guide text and changelog.
#   * "ALL Sets Together" - an aggregate that repeats every item already
#     present in the other inventory sheets (559 duplicated images), so
#     ingesting it would double-count items. Set INCLUDE_AGGREGATE_SHEETS to
#     True to ingest it anyway.
NON_INVENTORY_SHEETS = {"Information", "Change Log"}
AGGREGATE_SHEETS = {"ALL Sets Together"}
INCLUDE_AGGREGATE_SHEETS = False

USER_AGENT = (
    "RetrobutionPriceIndex/1.0 "
    "(+https://github.com/Pleexus/retrobution-price-index)"
)

# Network settings
HTTP_TIMEOUT_SECONDS = 60
HTTP_RETRIES = 3
HTTP_RETRY_BACKOFF_SECONDS = 2.0
# A wiki cache older than this is refreshed on manual sync. The wiki adds
# new items occasionally; 24h keeps refreshes cheap without going stale.
WIKI_CACHE_MAX_AGE_HOURS = 24
# Hard ceiling on a wiki refresh so a slow wiki cannot stall the whole sync.
WIKI_REFRESH_TIMEOUT_SECONDS = 45.0

# UI settings
WINDOW_TITLE = "RETROBUTION PRICE INDEX"
ORG_NAME = "FusionFallRetrobution"
APP_SETTINGS_NAME = "InventoryExplorer"

# Interface font. Segoe UI ships with Windows; the others cover macOS and the
# common Linux desktop fonts. Qt falls back to a default if none are present.
UI_FONT_FAMILIES = (
    "Segoe UI",           # Windows
    "SF Pro Text",        # macOS
    "Inter", "Inter Phase 2", "Cantarell",
    "Noto Sans", "DejaVu Sans", "Ubuntu",
)


def ui_font_family() -> str:
    """Return an interface font available on the current platform.

    Picks the first installed font from :data:`UI_FONT_FAMILIES`. When the
    platform reports no font list at all (headless or offscreen Qt), the
    platform default is returned so callers still get a usable family.
    """
    from PySide6.QtGui import QFontDatabase

    installed = set(QFontDatabase.families())
    if not installed:
        # No font database: trust the platform default instead of guessing.
        return "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
    for family in UI_FONT_FAMILIES:
        if family in installed:
            return family
    return next(iter(sorted(installed)))


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
def setup_logging(verbose: bool = False) -> logging.Logger:
    """Configure root logging to file (and console when verbose)."""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)

    fmt = logging.Formatter(
        "%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
    file_handler.setFormatter(fmt)
    file_handler.setLevel(logging.DEBUG)
    root.addHandler(file_handler)

    if verbose:
        console = logging.StreamHandler(sys.stdout)
        console.setFormatter(fmt)
        console.setLevel(logging.INFO)
        root.addHandler(console)

    # Silence chatty third-party loggers.
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    return logging.getLogger("ffie")
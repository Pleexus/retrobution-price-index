"""Parsing and normalization of the FusionFall Retrobution price-guide data.

The source spreadsheet is a community price guide with an unusual layout:

* Most inventory sheets repeat a 6-column group
  ``Image | Name (Lvl) | Price | Trend | Demand | Location(s)`` at columns
  0, 7, 14 and 21 (with a blank separator column between groups).
* "Code Items" uses the same geometry but the last column is ``Code``.
* "Racing Items" has *no* header row; it uses 5-column blocks
  ``Name | Price | Trend | Demand | Crate/Source`` at the same column
  offsets, with a block-title row (e.g. "Mandark's House") placed in the
  first column of each block.
* Section header rows (e.g. "The 7 Legendary Sets", "St. Patrick's Day 2025")
  carry a single title cell in the first column of one or more groups.
* Level and rarity are embedded inside the item-name cell, e.g.::

      PPG Racing Helmet
      (Lvl 4)
      Ultra Rare

* Item thumbnails are images embedded *in cells*; openpyxl exposes them via
  ``worksheet._images`` with a cell anchor.

This module turns those sheets into clean, normalized dictionaries while
preserving every original source field in ``raw``.
"""
from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

from openpyxl.worksheet.worksheet import Worksheet

from app import config

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Name / rarity / level parsing
# ---------------------------------------------------------------------------
_HEADER_TOKENS = {"image", "name (lvl)", "price", "trend", "demand",
                  "location(s)", "code", "locations", "location"}

_LVL_RE = re.compile(r"\(\s*Lvl\s*\.?\s*(\d+)\s*\)?", re.IGNORECASE)

# Ordered longest-first so "Ultra Rare" is matched before "Rare".
_RARITY_PATTERNS: List[Tuple[str, str]] = [
    (r"utra\s*rare", "Ultra Rare"),      # community typo of "Ultra Rare"
    (r"ultra[\s-]*rare", "Ultra Rare"),
    (r"rare", "Rare"),
    (r"uncommon", "Uncommon"),
    (r"common", "Common"),
    (r"legendary", "Legendary"),
    (r"event", "Event"),
]

_PRICE_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(k|m)?$", re.IGNORECASE)
_PRICE_MULTIPLIERS = {"k": 1_000.0, "m": 1_000_000.0}
_PRICE_NULLS = {"", "n/a", "na", "tbd", "?", "none", "-"}


@dataclass
class ParsedName:
    name: str
    level: Optional[int]
    rarity: Optional[str]


def parse_name(raw: Any) -> ParsedName:
    """Split an item-name cell into (name, level, rarity).

    Handles multi-line cells such as ``"Blossom Propeller Beanie\\n(Lvl 4)\\n
    Ultra Rare"``, stray parentheses (``"(Lvl 4) \\nUltra Rare)"``) and the
    community typo ``"Utra Rare"``.
    """
    if raw is None:
        return ParsedName("", None, None)

    text = str(raw).replace("\r", "\n")
    level: Optional[int] = None
    m = _LVL_RE.search(text)
    if m:
        level = int(m.group(1))
        text = _LVL_RE.sub("", text, count=1)

    rarity: Optional[str] = None
    for pattern, canonical in _RARITY_PATTERNS:
        rm = re.search(pattern, text, re.IGNORECASE)
        if rm:
            rarity = canonical
            text = text[: rm.start()] + text[rm.end():]
            break

    # Clean up leftover punctuation / whitespace.
    name = re.sub(r"\s+", " ", text)
    name = re.sub(r"[\(\)\[\]]", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" -:,()")
    return ParsedName(name=name, level=level, rarity=rarity)


def parse_price(raw: Any) -> Optional[float]:
    """Convert guide price strings ("5k", "1.5m+", "450k+") to numbers.

    Returns ``None`` for placeholder values (N/A, TBD, "?", empty).
    """
    if raw is None:
        return None
    s = str(raw).strip().lower().rstrip("+").replace(",", "").strip()
    if s in _PRICE_NULLS:
        return None
    m = _PRICE_RE.match(s)
    if not m:
        return None
    value = float(m.group(1)) * _PRICE_MULTIPLIERS.get(m.group(2) or "", 1.0)
    return value


def _clean_cell(value: Any) -> str:
    """Normalize a spreadsheet cell to a stripped string ('' when empty)."""
    if value is None:
        return ""
    return re.sub(r"[\u00a0\u2007]", " ", str(value)).strip()


def _is_header_cell(text: str) -> bool:
    return text.lower() in _HEADER_TOKENS


def cell_reference(row: int, col: int) -> str:
    """Excel-style reference, e.g. (row=3, col=1) -> 'B3'."""
    letters = ""
    c = col + 1
    while c > 0:
        c, rem = divmod(c - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row + 1}"


# ---------------------------------------------------------------------------
# Layout detection
# ---------------------------------------------------------------------------
@dataclass
class BlockLayout:
    """Column mapping for one repeated item group inside a worksheet."""

    name_col: int
    image_col: int
    price_col: int
    trend_col: int
    demand_col: int
    source_col: int
    source_label: str = "Source"
    has_image: bool = True


@dataclass
class SheetLayout:
    sheet_name: str
    blocks: List[BlockLayout] = field(default_factory=list)
    has_header_row: bool = False


def detect_layout(ws: Worksheet) -> SheetLayout:
    """Discover the repeated column groups of a worksheet.

    Strategy:
    1. Look for header cells ("Name (Lvl)") in the first rows -> explicit
       column mapping (standard sheets, Code Items).
    2. Otherwise fall back to scanning data rows for ``(Lvl N)`` cells and
       inferring the block geometry (Racing Items).
    """
    layout = SheetLayout(sheet_name=ws.title)
    max_col = min(ws.max_column or 0, 40)
    max_row = min(ws.max_row or 0, 60)

    # --- Pass 1: explicit headers -----------------------------------------
    for row in ws.iter_rows(min_row=1, max_row=max_row):
        column_texts: Dict[int, str] = {}
        name_cols: List[int] = []
        for c in row:
            text = _clean_cell(c.value)
            if not text:
                continue
            column_texts[c.column - 1] = text
            low = text.lower()
            if "name" in low and "lvl" in low:
                name_cols.append(c.column - 1)
        if not name_cols:
            continue
        layout.has_header_row = True
        for name_col in sorted(set(name_cols)):
            source_text = column_texts.get(name_col + 4, "")
            source_label = ("Code" if source_text.lower() == "code"
                            else source_text or "Location(s)")
            layout.blocks.append(
                BlockLayout(
                    name_col=name_col,
                    image_col=max(name_col - 1, 0),
                    price_col=name_col + 1,
                    trend_col=name_col + 2,
                    demand_col=name_col + 3,
                    source_col=name_col + 4,
                    source_label=source_label,
                    has_image=True,
                )
            )
        if layout.blocks:
            return layout

    # --- Pass 2: infer from "(Lvl N)" occurrences (headerless sheets) ------
    name_col_hits: Dict[int, int] = {}
    for row in ws.iter_rows(min_row=1, max_row=max_row):
        for c in row:
            if c.column - 1 > max_col:
                continue
            text = _clean_cell(c.value)
            if text and _LVL_RE.search(text):
                name_col_hits[c.column - 1] = name_col_hits.get(c.column - 1, 0) + 1

    for name_col in sorted(name_col_hits):
        layout.blocks.append(
            BlockLayout(
                name_col=name_col,
                image_col=max(name_col - 1, 0),
                price_col=name_col + 1,
                trend_col=name_col + 2,
                demand_col=name_col + 3,
                source_col=name_col + 4,
                source_label="Source",
                has_image=True,
            )
        )
    return layout


def _build_image_map(ws: Worksheet) -> Dict[Tuple[int, int], bytes]:
    """Map (column, row) 0-based cell anchors -> raw image bytes."""
    images: Dict[Tuple[int, int], bytes] = {}
    try:
        imgs = getattr(ws, "_images", []) or []
    except AttributeError:
        imgs = []
    for img in imgs:
        try:
            anchor = img.anchor
            frm = getattr(anchor, "_from", None)
            if frm is None:
                continue
            key = (int(frm.col), int(frm.row))
            if key not in images:  # first image wins for crowded cells
                images[key] = img._data()
        except Exception:  # noqa: BLE001 - a broken image must not kill sync
            log.debug("Skipping unreadable image on %s", ws.title, exc_info=True)
    return images


# ---------------------------------------------------------------------------
# Sheet -> items
# ---------------------------------------------------------------------------
def _row_values(row: Iterable[Any]) -> List[str]:
    return [_clean_cell(v) for v in row]


def parse_sheet(ws: Worksheet, sheet_name: Optional[str] = None) -> List[Dict[str, Any]]:
    """Parse one worksheet into normalized item dictionaries.

    Each returned dict preserves the original source values verbatim in
    ``raw`` and exposes normalized fields for search/filtering.
    """
    sheet_name = sheet_name or ws.title
    layout = detect_layout(ws)
    if not layout.blocks:
        log.warning("No item blocks detected in sheet %r", sheet_name)
        return []

    image_map = _build_image_map(ws)
    items: List[Dict[str, Any]] = []
    section_by_block: Dict[int, str] = {b.name_col: "" for b in layout.blocks}
    header_row_count = 1 if layout.has_header_row else 0
    image_cols = {b.image_col for b in layout.blocks}

    for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
        if row_idx < header_row_count:
            continue
        values = _row_values(row)

        def at(col: int) -> str:
            return values[col] if 0 <= col < len(values) else ""

        nonempty = [(col, v) for col, v in enumerate(values) if v]
        row_has_lvl = any(_LVL_RE.search(v) for _, v in nonempty)

        # --- Section / block title rows ------------------------------------
        # Title rows are sparse: every non-empty cell sits in a block's
        # image column and no cell contains an item level. This catches both
        # "The 7 Legendary Sets" banners and Racing Items crate headers,
        # while data rows that lack a level (e.g. "Party Hat") are kept.
        if nonempty and not row_has_lvl and all(
                col in image_cols for col, _ in nonempty):
            for block in layout.blocks:
                title = at(block.image_col)
                if title and not _is_header_cell(title):
                    section_by_block[block.name_col] = title
            continue

        for block in layout.blocks:
            raw_name = at(block.name_col)
            if not raw_name or _is_header_cell(raw_name):
                continue
            if _LVL_RE.search(raw_name) is None and not raw_name.strip():
                continue

            parsed = parse_name(raw_name)
            price_raw = at(block.price_col)
            trend = at(block.trend_col)
            demand = at(block.demand_col)
            source_value = at(block.source_col)

            image_bytes = image_map.get((block.image_col, row_idx))

            raw = {
                "Name (Lvl)": raw_name,
                "Price": price_raw,
                "Trend": trend,
                "Demand": demand,
                block.source_label: source_value,
                "Section": section_by_block[block.name_col],
            }

            items.append(
                {
                    "category": sheet_name,
                    "section": section_by_block[block.name_col] or None,
                    "name": parsed.name or raw_name,
                    "level": parsed.level,
                    "rarity": parsed.rarity,
                    "price_raw": price_raw or None,
                    "price_value": parse_price(price_raw),
                    "trend": trend or None,
                    "demand": demand or None,
                    "source_label": block.source_label,
                    "source_value": source_value or None,
                    "source_sheet": sheet_name,
                    "source_cell": cell_reference(row_idx, block.name_col),
                    "image": image_bytes,
                    "raw": raw,
                }
            )

    log.debug("Parsed %d items from sheet %r", len(items), sheet_name)
    return items


def parse_workbook(wb) -> List[Dict[str, Any]]:
    """Parse every inventory worksheet of an openpyxl workbook."""
    items: List[Dict[str, Any]] = []
    for ws in wb.worksheets:
        if ws.title in config.NON_INVENTORY_SHEETS:
            continue
        if ws.title in config.AGGREGATE_SHEETS and not config.INCLUDE_AGGREGATE_SHEETS:
            log.debug("Skipping aggregate sheet %r", ws.title)
            continue
        try:
            items.extend(parse_sheet(ws))
        except Exception:  # noqa: BLE001 - keep syncing other sheets
            log.exception("Failed to parse sheet %r", ws.title)
    return dedupe_items(items)


# ---------------------------------------------------------------------------
# Normalization helpers used across the app
# ---------------------------------------------------------------------------
def normalize_name(name: str) -> str:
    """Case/punctuation-insensitive form used for dedupe and display."""
    return re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()


def _content_signature(item: Dict[str, Any]) -> str:
    """Stable hash over all meaningful fields (used for change detection)."""
    parts = [
        item.get("category") or "",
        item.get("section") or "",
        normalize_name(item.get("name") or ""),
        str(item.get("level") or ""),
        item.get("rarity") or "",
        item.get("price_raw") or "",
        item.get("trend") or "",
        item.get("demand") or "",
        item.get("source_label") or "",
        item.get("source_value") or "",
    ]
    img = item.get("image")
    parts.append(hashlib.sha1(img).hexdigest() if img else "")
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()


def assign_ids(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Assign a stable item id and a content hash to every item.

    The id is derived from the item's position in the source (category,
    normalized name and cell reference) so it survives content edits; the
    content hash tracks changes for sync diffing and favorite preservation.
    """
    for item in items:
        item["content_hash"] = _content_signature(item)
        id_source = "|".join([
            item.get("category") or "",
            normalize_name(item.get("name") or ""),
            item.get("source_sheet") or "",
            item.get("source_cell") or "",
        ])
        item["id"] = hashlib.sha1(id_source.encode("utf-8")).hexdigest()[:16]
    return items


def dedupe_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Drop exact duplicates, keeping the first occurrence.

    Two records are duplicates when category, normalized name, price, trend,
    demand and source text are identical. Rows that differ in any field (e.g.
    the same item listed at two different prices) are kept.
    """
    seen = set()
    result: List[Dict[str, Any]] = []
    duplicates = 0
    for item in items:
        key = (
            item.get("category"),
            normalize_name(item.get("name") or ""),
            item.get("price_raw"),
            item.get("trend"),
            item.get("demand"),
            item.get("source_value"),
        )
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        result.append(item)
    if duplicates:
        log.info("Removed %d duplicate item entries", duplicates)
    return result


def parse_all(bytes_payload: bytes) -> List[Dict[str, Any]]:
    """Parse raw XLSX bytes into normalized, id-assigned item records."""
    import io

    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(bytes_payload), data_only=True)
    items = parse_workbook(wb)
    return assign_ids(items)
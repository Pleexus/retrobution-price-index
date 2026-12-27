"""Search, filtering and sorting of inventory items (pure functions).

All operations work on the plain dictionaries produced by
``app.data_processor`` so they are trivially unit-testable without a GUI.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence

# Fields searched by the global search box (case-insensitive substring).
SEARCH_FIELDS = (
    "name", "id", "category", "section", "rarity", "price_raw",
    "trend", "demand", "source_label", "source_value",
)

SORT_KEYS = {
    "name": "name",
    "category": "category",
    "rarity": "rarity",
    "level": "level",
    "price": "price_value",
}

# Rarity ordering used for sorting (best -> worst in ascending mode).
RARITY_ORDER = {"common": 0, "uncommon": 1, "rare": 2, "event": 3,
                "legendary": 4, "ultra rare": 5}


@dataclass
class FilterState:
    """User-selected filters. Empty/None means 'no restriction'."""

    categories: Sequence[str] = field(default_factory=tuple)
    rarities: Sequence[str] = field(default_factory=tuple)
    trends: Sequence[str] = field(default_factory=tuple)
    demands: Sequence[str] = field(default_factory=tuple)
    level_min: Optional[int] = None
    level_max: Optional[int] = None
    favorites_only: bool = False

    def is_empty(self) -> bool:
        return not (
            self.categories or self.rarities or self.trends or self.demands
            or self.level_min is not None or self.level_max is not None
            or self.favorites_only
        )


def search_items(items: Iterable[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    """Case-insensitive partial matching across all searchable attributes."""
    q = (query or "").strip().lower()
    if not q:
        return list(items)
    result = []
    for item in items:
        haystack = " ".join(
            str(item.get(f) or "") for f in SEARCH_FIELDS
        ).lower()
        if q in haystack:
            result.append(item)
    return result


def apply_filters(items: Iterable[Dict[str, Any]],
                  state: FilterState) -> List[Dict[str, Any]]:
    """Apply all active filters simultaneously."""
    cats = {c.lower() for c in state.categories}
    rarities = {r.lower() for r in state.rarities}
    trends = {t.lower() for t in state.trends}
    demands = {d.lower() for d in state.demands}

    result = []
    for item in items:
        if cats and str(item.get("category") or "").lower() not in cats:
            continue
        if rarities and str(item.get("rarity") or "").lower() not in rarities:
            continue
        if trends and str(item.get("trend") or "").lower() not in trends:
            continue
        if demands and str(item.get("demand") or "").lower() not in demands:
            continue
        level = item.get("level")
        if state.level_min is not None:
            if level is None or level < state.level_min:
                continue
        if state.level_max is not None:
            if level is None or level > state.level_max:
                continue
        if state.favorites_only and not item.get("favorite"):
            continue
        result.append(item)
    return result


def sort_items(items: Iterable[Dict[str, Any]], key: str = "name",
               descending: bool = False) -> List[Dict[str, Any]]:
    """Sort by one of SORT_KEYS; None values always sink to the bottom."""
    field_name = SORT_KEYS.get(key, "name")

    def sort_key(item: Dict[str, Any]):
        value = item.get(field_name)
        if field_name == "rarity":
            rank = RARITY_ORDER.get(str(value or "").lower(), 99)
            return (rank if not descending else -rank,)
        if value is None:
            return (1, "")  # None last regardless of direction
        if field_name in ("level", "price_value"):
            return (0, float(value))
        return (0, str(value).lower())

    return sorted(items, key=sort_key, reverse=descending)


def query_items(items: Iterable[Dict[str, Any]], query: str = "",
                state: Optional[FilterState] = None,
                sort_key: str = "name", descending: bool = False,
                ) -> List[Dict[str, Any]]:
    """Full pipeline: search -> filter -> sort."""
    result = search_items(items, query)
    if state is not None:
        result = apply_filters(result, state)
    return sort_items(result, sort_key, descending)


def categories_with_counts(items: Iterable[Dict[str, Any]]) -> List[tuple]:
    """[(category, count), ...] sorted by count desc then name."""
    counts: Dict[str, int] = {}
    for item in items:
        cat = item.get("category") or "Other"
        counts[cat] = counts.get(cat, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))


def equipment_groups(items: Iterable[Dict[str, Any]]) -> List[tuple]:
    """Group wiki-style items by equipment type for the Category dropdown.

    Wiki pseudo-items carry the equipment ``type`` in ``category`` and the
    ``displayType`` in ``section``.  Returns a list of
    ``(type, count, variants)`` sorted by count desc then name, where
    ``variants`` is a list of ``(display_type, count)`` pairs for types
    whose items report more than one distinct display type (e.g. Weapon
    -> Shattergun, Rocket, Rifle).  Flat types (displayType == type, such
    as Body or Hat) get an empty variant list, so callers can decide
    whether to render a sub-dropdown.
    """
    totals: Dict[str, int] = {}
    variants: Dict[str, Dict[str, int]] = {}
    for item in items:
        type_name = item.get("category")
        if not type_name:
            continue
        totals[type_name] = totals.get(type_name, 0) + 1
        display = item.get("section")
        if display and display != type_name:
            bucket = variants.setdefault(type_name, {})
            bucket[display] = bucket.get(display, 0) + 1
    ordered = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    return [
        (type_name, count,
         sorted(variants.get(type_name, {}).items(),
                key=lambda kv: (-kv[1], kv[0].lower())))
        for type_name, count in ordered
    ]


def facet_values(items: Iterable[Dict[str, Any]], field_name: str) -> List[str]:
    """Distinct, human-sorted values of an attribute (for filter widgets)."""
    values = {str(item.get(field_name)).strip()
              for item in items if item.get(field_name)}
    if field_name == "rarity":
        return sorted(values, key=lambda v: RARITY_ORDER.get(v.lower(), 99))
    return sorted(values, key=str.lower)
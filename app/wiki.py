"""FusionFall wiki integration.

Fetches item data (drops, crate chances, descriptions) from the
fusionfall.wiki JSON API and enriches cached inventory items with it.

The wiki exposes a static JSON API:
  /data/retrobution/index/items.json       – index of all items
  /data/retrobution/items/{typeId}.json    – per-type detail records

Detail records contain, among other fields:
  sources          -> [{kind: "mob", mob: {...}, boyProbability, ...}, ...]
  containingCrates -> [{ref: {...}, boyProbability, ...}, ...]

All data is cached locally in data/wiki_cache.json so the app works
offline and never hammers the wiki on every launch.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import HTTPAdapter

from app import config
from app.data_processor import normalize_name

log = logging.getLogger(__name__)

_WIKI_BASE = "https://fusionfall.wiki/data/retrobution"
_INDEX_URL = f"{_WIKI_BASE}/index/items.json"
_DETAIL_URL = f"{_WIKI_BASE}/items/{{type_id}}.json"
_ITEM_PAGE_URL = "https://fusionfall.wiki/retrobution/items/{route_id}"
_ICON_URL = "https://fusionfall.wiki/icons/{icon_name}"


class WikiUnavailableError(RuntimeError):
    """Raised when the wiki data could not be retrieved."""


def _get_json(url: str) -> Any:
    resp = requests.get(
        url,
        timeout=config.HTTP_TIMEOUT_SECONDS,
        headers={"User-Agent": config.USER_AGENT},
    )
    resp.raise_for_status()
    data = json.loads(resp.text)
    # The wiki SPA returns its HTML shell for unknown routes; detect that.
    if isinstance(data, str):
        raise WikiUnavailableError(f"Not JSON at {url}")
    return data


def fetch_wiki_payload(force_remote: bool = False) -> Dict[str, Any]:
    """Return {"items": [...], "details": {typeId: {...}}}, cached locally."""
    cache_path: Path = config.WIKI_CACHE_PATH
    if not force_remote and cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if cached.get("items"):
                log.info("Wiki cache hit (%d items)", len(cached["items"]))
                return cached
        except (json.JSONDecodeError, OSError):
            log.warning("Wiki cache unreadable; refetching")

    items = _get_json(_INDEX_URL)
    if not isinstance(items, list) or not items:
        raise WikiUnavailableError("Wiki item index was empty or malformed")

    type_ids = sorted({item.get("typeId") for item in items
                       if item.get("typeId") is not None})
    details: Dict[str, Any] = {}
    for type_id in type_ids:
        url = _DETAIL_URL.format(type_id=type_id)
        try:
            detail = _get_json(url)
            if isinstance(detail, dict):
                details[str(type_id)] = detail
        except (requests.RequestException, WikiUnavailableError,
                json.JSONDecodeError) as exc:
            # Some typeIds have no detail file (SPA fallback); that's fine.
            log.info("No wiki detail file for typeId %s (%s)", type_id, exc)

    payload = {"items": items, "details": details}
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(payload, ensure_ascii=False),
                              encoding="utf-8")
    except OSError:
        log.warning("Could not write wiki cache to %s", cache_path)

    log.info("Wiki fetched: %d items, %d detail sets", len(items), len(details))
    return payload


def _summarize_source(source: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Condense one wiki 'sources' entry into a display-friendly record."""
    kind = source.get("kind")
    if kind == "mob":
        mob = source.get("mob") or {}
        name = mob.get("name")
        if not name:
            return None
        return {
            "kind": "monster",
            "name": name,
            "icon": mob.get("icon"),
            "boy_probability": source.get("boyProbability"),
            "girl_probability": source.get("girlProbability"),
            "area": source.get("areaZone"),
        }
    if kind == "mission-crate":
        mission = source.get("mission") or {}
        npc = source.get("npc") or {}
        name = mission.get("name") or npc.get("name")
        if not name:
            return None
        return {
            "kind": "mission",
            "name": name,
            "icon": mission.get("icon") or npc.get("icon"),
            "boy_probability": source.get("boyProbability"),
            "girl_probability": source.get("girlProbability"),
            "area": source.get("areaZone"),
        }
    return None


def _summarize_crate(entry: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    ref = entry.get("ref") or {}
    name = ref.get("name")
    if not name:
        return None
    return {
        "name": name,
        "icon": ref.get("icon"),
        "boy_probability": entry.get("boyProbability"),
        "girl_probability": entry.get("girlProbability"),
    }


def icon_local_path(icon_name: Optional[str]):
    """Return the cached local path for a wiki icon, if already downloaded."""
    if not icon_name:
        return None
    path = config.WIKI_ICON_DIR / icon_name
    return path if path.exists() else None


def ensure_icons(icon_names) -> None:
    """Download any missing wiki icons into data/wiki_icons/ (best effort).

    Downloads run in parallel over a pooled HTTP session so a bulk
    refresh (thousands of icons) completes in reasonable time.
    """
    from concurrent.futures import ThreadPoolExecutor

    names = {n for n in icon_names if n}
    if not names:
        return
    missing = [n for n in names if not (config.WIKI_ICON_DIR / n).exists()]
    if not missing:
        return
    config.WIKI_ICON_DIR.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    adapter = HTTPAdapter(pool_connections=32, pool_maxsize=32)
    session.mount("https://", adapter)
    session.headers["User-Agent"] = config.USER_AGENT

    def _fetch(name: str) -> None:
        try:
            resp = session.get(_ICON_URL.format(icon_name=name),
                               timeout=config.HTTP_TIMEOUT_SECONDS)
            resp.raise_for_status()
            if resp.content:
                (config.WIKI_ICON_DIR / name).write_bytes(resp.content)
        except requests.RequestException:
            log.debug("Wiki icon download failed: %s", name)

    with ThreadPoolExecutor(max_workers=32) as pool:
        list(pool.map(_fetch, missing))


def collect_icon_names(summary: Dict[str, Any]) -> list:
    """All icon filenames referenced by a wiki summary (item, drops, crates)."""
    names = [summary.get("icon")]
    for d in summary.get("drops") or []:
        names.append(d.get("icon"))
    for c in summary.get("crates") or []:
        names.append(c.get("icon"))
    return [n for n in names if n]


def _detail_map(payload: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Flatten all detail files into {record id: detail record}.

    The wiki serves detail files per typeId bucket, but records inside
    carry their own globally-unique ``id`` (e.g. "0-250") that matches
    the index. Keying by that id is the only reliable join.
    """
    out: Dict[str, Dict[str, Any]] = {}
    for records in (payload.get("details", {}) or {}).values():
        if not isinstance(records, dict):
            continue
        for key, record in records.items():
            if not isinstance(record, dict):
                continue
            rid = record.get("id") or key
            out[str(rid)] = record
    return out


def _summarize_item(item: Dict[str, Any],
                    detail: Dict[str, Any]) -> Dict[str, Any]:
    """Condense one wiki index item (+ optional detail record) into a summary."""
    sources = [_summarize_source(s)
               for s in detail.get("sources", []) if isinstance(s, dict)]
    sources = [s for s in sources if s]
    crates = [_summarize_crate(c)
              for c in detail.get("containingCrates", [])
              if isinstance(c, dict)]
    crates = [c for c in crates if c]

    route_id = item.get("routeId")
    return {
        "wiki_id": item.get("id"),
        "name": item.get("name"),
        "icon": item.get("icon"),
        "level": item.get("requiredLevel") or item.get("contentLevel"),
        "rarity": item.get("rarity"),
        "description": detail.get("description") or item.get("description"),
        "drops": sources,
        "crates": crates,
        "url": _ITEM_PAGE_URL.format(route_id=route_id) if route_id else None,
    }


def build_lookup(payload: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Map normalized item name -> list of wiki summaries.

    Multiple wiki items can share a name (different levels/types); the
    matcher below disambiguates by level.
    """
    lookup: Dict[str, List[Dict[str, Any]]] = {}
    details = _detail_map(payload)
    for item in payload.get("items", []):
        name = item.get("name")
        if not name:
            continue
        key = normalize_name(name)
        if not key:
            continue

        detail = details.get(str(item.get("id")), {})
        summary = _summarize_item(item, detail)
        lookup.setdefault(key, []).append(summary)
    return lookup


def pick_best_match(candidates: List[Dict[str, Any]],
                    level: Optional[int]) -> Optional[Dict[str, Any]]:
    """Choose the wiki record that best fits an inventory item."""
    if not candidates:
        return None
    if level is not None:
        for candidate in candidates:
            if candidate.get("level") == level:
                return candidate
    return candidates[0]


def enrich_items(db_items: List[Dict[str, Any]],
                 lookup: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Match DB items to wiki summaries by name (+ level).

    Returns {item_id: wiki_summary} for the matches found.
    """
    matches: Dict[str, Any] = {}
    for item in db_items:
        key = normalize_name(item.get("name") or "")
        candidates = lookup.get(key)
        if not candidates:
            continue
        best = pick_best_match(candidates, item.get("level"))
        if best:
            matches[item.get("id")] = best
    log.info("Wiki matched %d of %d items", len(matches), len(db_items))
    return matches

def build_wiki_items(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Convert every wiki index item into an inventory-shaped dict.

    Used by the "Item Drop Details" tab: these pseudo-items carry wiki
    metadata (name, level, rarity, photo icon, drops, crates) so the
    existing card grid, search and filters work unchanged.
    """
    out: List[Dict[str, Any]] = []
    details = _detail_map(payload)
    for item in payload.get("items", []):
        name = item.get("name")
        if not name:
            continue
        detail = details.get(str(item.get("id")), {})
        summary = _summarize_item(item, detail)
        out.append({
            "id": f"wiki-{item.get('id')}",
            "name": name,
            "category": item.get("type") or "Wiki Item",
            "section": item.get("displayType"),
            "level": summary.get("level"),
            "rarity": item.get("rarity"),
            "price_raw": (f"${item['buyPrice']:,}"
                          if isinstance(item.get("buyPrice"), (int, float))
                          else None),
            "trend": None,
            "demand": None,
            "favorite": 0,
            "image": None,
            "icon": item.get("icon"),
            "source_label": "fusionfall.wiki",
            "wiki": summary,
        })
    return out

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
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import HTTPAdapter

from app import config
from app.data_processor import normalize_name

log = logging.getLogger(__name__)

_WIKI_BASE = "https://fusionfall.wiki/data/retrobution"
_INDEX_URL = f"{_WIKI_BASE}/index/items.json"
_DETAIL_URL = f"{_WIKI_BASE}/items/{{chunk}}.json"
_ITEM_PAGE_URL = "https://fusionfall.wiki/retrobution/items/{route_id}"
_SITE_URL = "https://fusionfall.wiki"
_ICON_URL = f"{_SITE_URL}/icons/{{icon_name}}"

# Bumped when the cache layout changes; stale caches are refetched.
_SCHEMA = 3

# Detail records carry many combat-stat fields we never display; only
# these are kept, which keeps the local cache small. playerPrice and
# buyPrice feed the conditional price display (player price first, buy
# price as a fallback).
_TRIM_KEYS = ("id", "name", "description", "sources",
              "containingCrates", "crateDrops",
              "playerPrice", "buyPrice")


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


def _detail_chunks(items: List[Dict[str, Any]]) -> List[int]:
    """Detail files are chunked by (typeId * 10000 + itemId) // 250.

    The wiki serves one JSON file per 250-id slice of that global order,
    so a record like "1-38" (Ben 10 Jacket) lives in chunk 40, not in a
    file named after its typeId.
    """
    chunks = set()
    for item in items:
        type_id = item.get("typeId")
        item_id = item.get("itemId")
        if type_id is None or item_id is None:
            continue
        try:
            chunks.add((int(type_id) * 10000 + int(item_id)) // 250)
        except (TypeError, ValueError):
            continue
    return sorted(chunks)


def cache_age_hours() -> Optional[float]:
    """Age of the local wiki cache in hours, or None when absent/unreadable."""
    cache_path: Path = config.WIKI_CACHE_PATH
    if not cache_path.exists():
        return None
    try:
        mtime = cache_path.stat().st_mtime
    except OSError:
        return None
    return (time.time() - mtime) / 3600.0


def needs_refresh(force_remote: bool = False) -> bool:
    """Whether a manual sync should refetch the wiki.

    Refetching costs 1 index request plus ~29 chunk requests, so it is
    rate-limited to at most once per WIKI_CACHE_MAX_AGE_HOURS. A stale
    cache is still used when a refresh would be too costly or has just
    run, so the caller never stalls.
    """
    if force_remote:
        return True
    age = cache_age_hours()
    if age is None:
        return True
    return age >= config.WIKI_CACHE_MAX_AGE_HOURS


def fetch_wiki_payload(force_remote: bool = False,
                       deadline: Optional[float] = None) -> Dict[str, Any]:
    """Return {"schema", "items": [...], "details": {record_id: {...}}}.

    Cached locally. Detail files are fetched in parallel and trimmed to
    the fields the app displays. ``deadline`` is an optional wall-clock
    time after which chunk fetching stops and whatever was retrieved is
    kept, so a slow wiki cannot stall the whole sync.
    """
    import threading
    from concurrent.futures import ThreadPoolExecutor

    cache_path: Path = config.WIKI_CACHE_PATH
    if not force_remote and cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if cached.get("items") and cached.get("schema") == _SCHEMA:
                log.info("Wiki cache hit (%d items)", len(cached["items"]))
                return cached
        except (json.JSONDecodeError, OSError):
            log.warning("Wiki cache unreadable; refetching")

    items = _get_json(_INDEX_URL)
    if not isinstance(items, list) or not items:
        raise WikiUnavailableError("Wiki item index was empty or malformed")

    session = requests.Session()
    adapter = HTTPAdapter(pool_connections=8, pool_maxsize=8)
    session.mount("https://", adapter)
    session.headers["User-Agent"] = config.USER_AGENT

    chunks = _detail_chunks(items)
    details: Dict[str, Dict[str, Any]] = {}
    lock = threading.Lock()

    def _fetch_chunk(chunk: int) -> None:
        if deadline is not None and time.time() > deadline:
            log.info("Wiki detail deadline reached; skipping chunk %s", chunk)
            return
        url = _DETAIL_URL.format(chunk=chunk)
        try:
            resp = session.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
            if not resp.ok:
                log.info("No wiki detail chunk %s (HTTP %s)", chunk,
                         resp.status_code)
                return
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            # Some chunks have no detail file (SPA fallback); that's fine.
            log.info("No wiki detail chunk %s (%s)", chunk, exc)
            return
        if not isinstance(data, dict):
            return
        trimmed = {}
        for key, record in data.items():
            if not isinstance(record, dict):
                continue
            rid = str(record.get("id") or key)
            trimmed[rid] = {k: record[k] for k in _TRIM_KEYS if k in record}
        with lock:
            details.update(trimmed)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_fetch_chunk, chunks))

    payload = {"schema": _SCHEMA, "items": items, "details": details}
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(payload, ensure_ascii=False),
                              encoding="utf-8")
    except OSError:
        log.warning("Could not write wiki cache to %s", cache_path)

    log.info("Wiki fetched: %d items, %d detail records", len(items),
             len(details))
    return payload


def _summarize_source(source: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Condense one wiki 'sources' entry into a display-friendly record.

    Kinds handled: mob, mission-crate, mission, vendor (shop character),
    egg, racing, code, character-creation.
    """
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
    if kind in ("mission-crate", "mission"):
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
    if kind == "vendor":
        npc = source.get("npc") or {}
        name = npc.get("name")
        if not name:
            return None
        return {
            "kind": "vendor",
            "name": name,
            "icon": npc.get("icon"),
            "price": source.get("price"),
            "area": source.get("areaZone"),
        }
    if kind == "egg":
        name = source.get("eggName")
        if not name:
            return None
        return {
            "kind": "egg",
            "name": name,
            "icon": source.get("icon"),
            "boy_probability": source.get("boyProbability"),
            "girl_probability": source.get("girlProbability"),
            "area": source.get("areaZone"),
        }
    if kind == "racing":
        npc = source.get("npc") or {}
        zone = source.get("infectedZone") or {}
        name = zone.get("name") or npc.get("name") \
            or source.get("instanceName")
        if not name:
            return None
        entry = {
            "kind": "race",
            "name": name,
            "icon": zone.get("icon") or npc.get("icon"),
            "boy_probability": source.get("boyProbability"),
            "girl_probability": source.get("girlProbability"),
            "area": source.get("areaZone"),
        }
        return entry
    if kind == "code":
        ref = source.get("ref") or {}
        name = ref.get("name") or source.get("code")
        if not name:
            return None
        return {"kind": "code", "name": name, "icon": ref.get("icon")}
    if kind == "character-creation":
        gender = source.get("gender") or "Any"
        return {"kind": "creation", "name": f"Character creation ({gender})",
                "icon": source.get("icon")}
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


def _icon_url(icon_name: str) -> str:
    """Build the download URL for a wiki icon.

    Most icons are content hashes served from the ``/icons`` bucket, but a
    handful (UI/EP art) are stored as site-relative paths such as
    ``/ui/ep/ep_big_18.png`` and must be resolved from the wiki root.
    """
    name = str(icon_name)
    if name.startswith("/"):
        return f"{_SITE_URL}{name}"
    return _ICON_URL.format(icon_name=name)


def _icon_rel_path(icon_name: str) -> Path:
    """Resolve a wiki icon name to its local cache path.

    Normalises slashes so every icon lands under ``data/wiki_icons`` instead
    of escaping to the drive root (a leading slash would otherwise root the
    joined path at the drive letter on Windows).
    """
    cleaned = str(icon_name).replace("\\", "/").strip("/")
    return config.WIKI_ICON_DIR / cleaned


def icon_local_path(icon_name: Optional[str]):
    """Return the cached local path for a wiki icon, if already downloaded."""
    if not icon_name:
        return None
    path = _icon_rel_path(icon_name)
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
    missing = [n for n in names if not _icon_rel_path(n).exists()]
    if not missing:
        return
    config.WIKI_ICON_DIR.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    adapter = HTTPAdapter(pool_connections=32, pool_maxsize=32)
    session.mount("https://", adapter)
    session.headers["User-Agent"] = config.USER_AGENT

    def _fetch(name: str) -> None:
        try:
            resp = session.get(_icon_url(name),
                               timeout=config.HTTP_TIMEOUT_SECONDS)
            resp.raise_for_status()
            # The SPA answers unknown routes with a 200 HTML shell; only
            # cache genuine image payloads so junk never lands as a .png.
            ctype = resp.headers.get("Content-Type", "")
            if resp.content and ctype.startswith("image/"):
                path = _icon_rel_path(name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(resp.content)
        except (requests.RequestException, OSError):
            log.debug("Wiki icon download failed: %s", name)

    with ThreadPoolExecutor(max_workers=32) as pool:
        list(pool.map(_fetch, missing))


def collect_icon_names(summary: Dict[str, Any]) -> list:
    """All icon filenames referenced by a wiki summary.

    Covers the item itself, its drops, crates and shop vendors.
    """
    names = [summary.get("icon")]
    for d in summary.get("drops") or []:
        names.append(d.get("icon"))
    for v in summary.get("vendors") or []:
        names.append(v.get("icon"))
    for c in summary.get("crates") or []:
        names.append(c.get("icon"))
    return [n for n in names if n]


def _detail_map(payload: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Return {record id: detail record} from the cached payload.

    Supports the flat layout ({id: record}) and the legacy nested
    layout ({bucket: {id: record}}).
    """
    out: Dict[str, Dict[str, Any]] = {}
    for key, value in (payload.get("details", {}) or {}).items():
        if not isinstance(value, dict):
            continue
        if "id" in value or "sources" in value or "name" in value:
            # Flat layout: value is itself a detail record.
            out[str(value.get("id") or key)] = value
        else:
            # Legacy nested layout: value maps record keys -> records.
            for rkey, record in value.items():
                if isinstance(record, dict):
                    out[str(record.get("id") or rkey)] = record
    return out


def _summarize_item(item: Dict[str, Any],
                    detail: Dict[str, Any]) -> Dict[str, Any]:
    """Condense one wiki index item (+ optional detail record) into a summary."""
    sources = [_summarize_source(s)
               for s in detail.get("sources", []) if isinstance(s, dict)]
    sources = [s for s in sources if s]
    vendors = [s for s in sources if s.get("kind") == "vendor"]
    drops = [s for s in sources if s.get("kind") == "monster"]
    mission = [s for s in sources
               if s.get("kind") not in ("vendor", "monster", "race",
                                        "creation")]
    races = [s for s in sources if s.get("kind") == "race"]
    starters = [s for s in sources if s.get("kind") == "creation"]
    crates = [_summarize_crate(c)
              for c in detail.get("containingCrates", [])
              if isinstance(c, dict)]
    crates = [c for c in crates if c]

    # On a crate itself, "crateDrops" lists the items inside it together with
    # their odds, which is what the guide shows as "in Knishmas Present".
    contents = [_summarize_crate(c)
                for c in detail.get("crateDrops", [])
                if isinstance(c, dict)]
    contents = [c for c in contents if c]
    if contents:
        contents.sort(key=lambda c: (c.get("boy_probability") or 0.0),
                      reverse=True)

    route_id = item.get("routeId")
    return {
        "wiki_id": item.get("id"),
        "name": item.get("name"),
        "icon": item.get("icon"),
        "level": item.get("requiredLevel") or item.get("contentLevel"),
        "rarity": item.get("rarity"),
        "description": detail.get("description") or item.get("description"),
        "drops": drops,
        "mission": mission,
        "races": races,
        "starters": starters,
        "vendors": vendors,
        "crates": crates,
        "crate_contents": contents,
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

def format_taros(value: float) -> str:
    """Format a Taros amount using the price guide's shorthand style.

    The community spreadsheet writes prices as "5k", "450k" or "1.5m", so
    wiki prices are rendered the same way rather than as "$1,358". The game
    currency is Taros, so no currency symbol is shown.
    """
    n = abs(float(value))
    if n >= 1_000_000:
        return f"{_trim_number(round(n / 1_000_000, 1))}m"
    if n >= 1_000:
        return f"{_trim_number(round(n / 1_000, 1))}k"
    return f"{_trim_number(round(n))}"


def _trim_number(value: float) -> str:
    """Render a number without a trailing '.0' (1.0 -> '1')."""
    text = f"{value:.10f}".rstrip("0").rstrip(".")
    return text if text else "0"


def _wiki_price_raw(item: Dict[str, Any],
                    detail: Dict[str, Any]) -> Optional[str]:
    """Resolve the display price for a wiki item, in Taros shorthand.

    Player price wins when present (non-zero); otherwise the buy price
    is shown; when neither exists the field is left empty (None).
    """
    player = detail.get("playerPrice")
    buy = detail.get("buyPrice")
    if buy is None:
        buy = item.get("buyPrice")
    if isinstance(player, (int, float)) and player > 0:
        return format_taros(player)
    if isinstance(buy, (int, float)) and buy > 0:
        return format_taros(buy)
    return None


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
            "price_raw": _wiki_price_raw(item, detail),
            "trend": None,
            "demand": None,
            "favorite": 0,
            "image": None,
            "icon": item.get("icon"),
            "source_label": "fusionfall.wiki",
            "wiki": summary,
        })
    return out

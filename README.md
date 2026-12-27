# RETROBUTION PRICE INDEX

> FusionFall Retrobution — community price guide for notable items.

A modern dark-themed Windows desktop app for browsing the
**FusionFall Retrobution Community Price Guide** Google Spreadsheet:
1,300+ items with embedded spreadsheet thumbnails, prices, trends, demand,
locations and full source references.

![stack](https://img.shields.io/badge/Python-3.11%2B-blue) ![qt](https://img.shields.io/badge/PySide6-6.x-green)

---

## Quick start

### Easiest — no Python needed (Windows)
Download **Retrobution-Price-Index-v1.1.0-windows.zip** from the
[latest release](https://github.com/Pleexus/retrobution-price-index/releases/latest),
unzip it, and run `Retrobution Price Index.exe`.

### From source (any platform)
```powershell
cd retrobution-price-index
.\setup.ps1     # creates .venv and installs dependencies (nothing global)
.\run.ps1       # launches the application
```

`setup.ps1` creates the virtual environment with `py -m venv .venv`
(falling back to `py -3.13` / `py -3.12` / `python` if needed) and installs
`requirements.txt` into it. `run.ps1` starts `app\main.py` with the venv's
interpreter.

## Data source

- Spreadsheet: *FusionFall Retrobution Community Price Guide*
  (`15ObDHwLa7rrd0b54RLJCJEsEIEtUHnEjtqV3kQBUCu4`), publicly readable.
- The app downloads the **XLSX export** (`/export?format=xlsx`) — a single
  request that contains every worksheet *and* the cell-embedded item images
  (CSV/HTML exports lose the images).
- Inventory sheets parsed: **Base-Game Items, Racing Items, Event Items,
  World Boss Items, Code Items, Most Valued Items** (~1,390 raw rows,
  ~1,387 unique items after de-duplication).
- The *ALL Sets Together* sheet is an aggregate of the others and is excluded
  by default (`INCLUDE_AGGREGATE_SHEETS` in `app/config.py`). *Information*
  and *Change Log* are not inventories and are skipped.
- The downloaded workbook is cached to `data/source_workbook.xlsx`; if Google
  is unreachable the app falls back to the cached copy (offline mode) and the
  status bar reports which source was used.

### How the data is normalized

- Each sheet repeats 6-column groups: `Image | Name (Lvl) | Price | Trend |
  Demand | Location(s)`. Both headered sheets (Base-Game, Event, World Boss,
  Code, Most Valued) and header-less sheets (Racing Items) are auto-detected.
- Item level and rarity are embedded in the name cell
  (e.g. `Cannonbolt Armor\n(Lvl 34)\nUltra Rare`) and parsed into separate
  fields; the original text is preserved in the item's `raw` fields.
- Community price strings (`5k`, `1.5m+`, `450k+`, `N/A`, `TBD`, `?`) are
  normalized to a numeric `price_value` where possible, with the original
  string kept in `price_raw`.
- Section banners ("The 7 Legendary Sets", crate names on Racing Items,
  holiday sections) become the `section` field of the items beneath them.
- Every item gets a stable 16-hex id derived from its source position and a
  content hash, so **favorites survive syncs** and re-syncs only touch what
  actually changed.

## Features

- **Dashboard stats** — total items, categories, unique rarities, last sync
  time, source status (online / cached).
- **Live search** — matches name, id, description, price, trend, demand and
  location across all attributes; case-insensitive, partial, debounced while
  typing; combines with all filters.
- **Dynamic filters** — Rarity, Trend, Demand and Price-range filters are
  generated from the actual data. The sidebar has two collapsible parent
  groups, **IN-DEMAND ITEM PRICES** (All Items plus each source category with counts)
  and **ALL ITEM DETAILS** (All Wiki Items plus an expandable **Category**
  dropdown that groups items by equipment type - Body, Legs, Shoes, Weapon,
  Glasses, Hat, Backpack - with a weapon sub-dropdown for Shattergun, Rocket,
  Rifle, etc.), separated by a divider, with a **★ All Favorites** view pinned
  to the top.
- **Sorting** — name, level, price, rarity (community rarity ordering) and
  category, ascending or descending.
- **Grid / List toggle**, item cards with spreadsheet thumbnails (placeholder
  when an item has no image), click for a full detail panel with every source
  attribute, the source cell reference (`Sheet!Cell`) and copy-name / copy-id
  buttons.
- **Refresh Inventory** — background sync with retries; reports new / updated /
  removed counts; keeps working offline from cache.
- **CSV export** of the current filtered view, persistent window/filter
  preferences (QSettings), and a **light/dark theme toggle**.

## FusionFall Wiki integration

Items are matched by name against the **fusionfall.wiki** Retrobution item
 database (`fusionfall.wiki/data/retrobution`), which enriches the app with:

- **Monster drops** — which monsters drop the item, with boy/girl odds and
  the area where they spawn.
- **Mission rewards** — the missions (and NPCs) that award the item.
- **Shop characters (vendors)** — for items with no drops, the NPC who
  sells it, with price and location (shown as **SOLD BY** in the details
  panel).
- **Containing crates** — the crates an item can appear in, with odds.
- **Item photos** — wiki icons for the item, its drops, crates and shop
  characters, downloaded in parallel and cached under `data/wiki_icons/`.

The wiki data powers the **ALL ITEM DETAILS** sidebar group, with an *All
Wiki Items* entry and an expandable **Category** dropdown that groups items by
equipment type (Body, Legs, Shoes, Weapon, Glasses, Hat, Backpack), with a
weapon sub-dropdown for the weapon variants (Shattergun, Rocket, Rifle, etc.).
The equipment types are generated dynamically from the live wiki data. The
wiki cache lives in `data/wiki_cache.json`. Wiki lookups are best-effort: if
the wiki is unreachable the app keeps working from the cached copy or simply
omits the enrichment.

## Project layout

```
retrobution-price-index/
├── app/
│   ├── main.py            # entry point
│   ├── config.py          # paths, spreadsheet id, HTTP settings, logging
│   ├── scraper.py         # XLSX download with retries + offline cache
│   ├── data_processor.py  # layout detection, parsing, normalization, dedupe
│   ├── database.py        # SQLite cache (items, favorites, sync metadata)
│   ├── filters.py         # search / filtering / sorting / facets
│   ├── wiki.py            # fusionfall.wiki enrichment (drops, shops, photos)
│   └── ui/                # PySide6 dark-dashboard UI components
├── tests/                 # pytest suite (parsing, filters, DB, scraper, wiki)
├── data/                  # SQLite DB + cached workbook + wiki cache/icons
├── requirements.txt
├── setup.ps1
└── run.ps1
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

The suite covers name/level/rarity parsing, price normalization, layout
detection (headered and header-less), de-duplication, search, filters,
sorting, database CRUD/sync-diffing, and an integration test that parses the
real spreadsheet export.

## Troubleshooting

- **Sync fails / offline**: the app automatically uses `data/source_workbook.xlsx`;
  the status bar shows `cached (offline)`. Details in `data/inventory_explorer.log`.
- **Reset everything**: delete `data/inventory.db*` (favorites included) and
  refresh.

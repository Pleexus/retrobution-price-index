# RETROBUTION PRICE INDEX

> FusionFall Retrobution — community price guide for notable items.

A modern dark-themed desktop app for browsing the
**FusionFall Retrobution Community Price Guide** Google Spreadsheet:
1,300+ items with embedded spreadsheet thumbnails, prices, trends, demand,
locations and full source references. Runs on **Windows, Linux and macOS**.

![stack](https://img.shields.io/badge/Python-3.11%2B-blue) ![qt](https://img.shields.io/badge/PySide6-6.x-green)

---

## Quick start

### Easiest — no Python needed
Download the zip for your platform from the
[latest release](https://github.com/Pleexus/retrobution-price-index/releases/latest):

- **Windows** — `Retrobution-Price-Index-v1.3.0-windows.zip`, then run `Retrobution Price Index.exe`
- **Linux** — `Retrobution-Price-Index-v1.3.0-linux.tar.gz`, then run `Retrobution Price Index`
- **macOS** — `Retrobution-Price-Index-v1.3.0-macos.tar.gz`, then follow the
  short `README-mac.txt` inside (one-time **Open Anyway** approval in System
  Settings, then double-click `Retrobution Price Index`)

> **macOS note:** the app is not notarized, so on first launch macOS may say
> "Apple could not verify …" or block it outright. To allow it, either:
>
> 1. Open **System Settings → Privacy & Security**, scroll down, and click
>    **Open Anyway** next to the blocked-app message; or
> 2. run `xattr -dr com.apple.quarantine "/path/to/Retrobution Price Index"`
>    in Terminal.
>
> Either way, subsequent launches open normally.

### From source

**Windows**
```powershell
cd retrobution-price-index
.\setup.ps1     # creates .venv and installs dependencies (nothing global)
.\run.ps1       # launches the application
```

**Linux / macOS**
```bash
cd retrobution-price-index
./setup.sh      # creates .venv and installs dependencies (nothing global)
./run.sh        # launches the application
```

On Debian/Ubuntu you may first need:

```bash
sudo apt install python3 python3-venv python3-pip libxcb-cursor0
```

The setup scripts create the virtual environment with `python -m venv .venv`
and install `requirements.txt` into it; nothing is installed globally.

### Building a frozen executable

```bash
./build.sh        # Linux / macOS -> dist/ plus a platform zip
```

On Windows, PyInstaller is invoked directly with the project venv:

```powershell
.venv\Scripts\python -m PyInstaller --noconfirm --clean --windowed `
  --name "Retrobution Price Index" `
  --icon "assets/retrobution_price_index_taros.ico" `
  --add-data "assets;assets" --collect-all app app/main.py
```

## Data source

- Spreadsheet: *FusionFall Retrobution Community Price Guide*
  (`15ObDHwLa7rrd0b54RLJCJEsEIEtUHnEjtqV3kQBUCu4`), publicly readable.
- The app downloads the **XLSX export** (`/export?format=xlsx`) — a single
  request that contains every worksheet *and* the cell-embedded item images
  (CSV/HTML exports lose the images).
- Inventory sheets parsed: **Base-Game Items, Racing Items, Event Items,
  World Boss Items, Code Items, Most Valued Items**.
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
├── setup.ps1 / setup.sh   # venv + dependencies (Windows / Linux-macOS)
├── run.ps1  / run.sh      # launch the app (Windows / Linux-macOS)
└── build.sh               # frozen Linux/macOS build via PyInstaller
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

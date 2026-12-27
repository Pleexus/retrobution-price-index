"""Tests for the fusionfall.wiki integration."""
from app import wiki


def _payload():
    return {
        "items": [
            {"id": "0-1", "typeId": 0, "itemId": 1, "name": "Disco Bomb",
             "routeId": "disco-bomb", "requiredLevel": 35,
             "rarity": "Uncommon", "type": "Weapon",
             "displayType": "Thrown"},
            {"id": "1-5", "typeId": 1, "itemId": 5, "name": "Iron Soubrettes",
             "routeId": "iron-soubrettes", "requiredLevel": 10,
             "rarity": "Common"},
        ],
        "details": {
            "0": {
                "0-1": {
                    "id": "0-1", "name": "Disco Bomb",
                    "description": "Throw the Boogie Man's Disco Bombs.",
                    "sources": [
                        {"kind": "mob",
                         "mob": {"name": "Fusion Utonium"},
                         "boyProbability": 0.09, "girlProbability": 0.07,
                         "areaZone": "Off the Grid - Huntor's Crest"},
                        {"kind": "mission-crate",
                         "mission": {"name": "Hello From Camp Kidney"},
                         "boyProbability": 0.5},
                    ],
                    "containingCrates": [
                        {"ref": {"name": "35Lv CRATE"},
                         "boyProbability": 0.32, "girlProbability": 0.24},
                    ],
                },
            },
        },
    }


def test_build_lookup_normalizes_names():
    lookup = wiki.build_lookup(_payload())
    assert "disco bomb" in lookup
    assert "iron soubrettes" in lookup


def test_summaries_contain_drops_and_crates():
    lookup = wiki.build_lookup(_payload())
    entry = lookup["disco bomb"][0]
    assert entry["level"] == 35
    assert entry["description"] == "Throw the Boogie Man's Disco Bombs."
    assert entry["url"] == \
        "https://fusionfall.wiki/retrobution/items/disco-bomb"
    drops = entry["drops"]
    assert any(d["kind"] == "monster" and d["name"] == "Fusion Utonium"
               for d in drops)
    mob = next(d for d in drops if d["kind"] == "monster")
    assert mob["boy_probability"] == 0.09
    assert mob["area"] == "Off the Grid - Huntor's Crest"
    assert entry["crates"][0]["name"] == "35Lv CRATE"
    assert entry["crates"][0]["boy_probability"] == 0.32


def test_item_without_detail_still_listed():
    lookup = wiki.build_lookup(_payload())
    entry = lookup["iron soubrettes"][0]
    assert entry["drops"] == []
    assert entry["crates"] == []


def test_pick_best_match_prefers_level():
    candidates = [{"level": 10}, {"level": 35}]
    assert wiki.pick_best_match(candidates, 35) == {"level": 35}
    # No level match -> first candidate; no candidates -> None.
    assert wiki.pick_best_match(candidates, 99) == {"level": 10}
    assert wiki.pick_best_match([], 5) is None


def test_enrich_items_matches_by_name():
    lookup = wiki.build_lookup(_payload())
    db_items = [
        {"id": "a", "name": "Disco Bomb", "level": 35},
        {"id": "b", "name": "Not In Wiki", "level": 3},
    ]
    matches = wiki.enrich_items(db_items, lookup)
    assert set(matches) == {"a"}
    assert matches["a"]["level"] == 35

def test_build_wiki_items_produces_inventory_shaped_dicts():
    items = wiki.build_wiki_items(_payload())
    by_name = {i["name"]: i for i in items}
    disco = by_name["Disco Bomb"]
    assert disco["id"] == "wiki-0-1"
    assert disco["category"] == "Weapon"
    assert disco["section"] == "Thrown"
    assert disco["level"] == 35
    assert disco["rarity"] == "Uncommon"
    assert disco["price_raw"] is None  # fixture has no buyPrice
    assert disco["source_label"] == "fusionfall.wiki"
    assert disco["wiki"]["drops"], "summary should carry drop records"
    assert disco["wiki"]["crates"], "summary should carry crate records"
    assert disco["favorite"] == 0


def test_build_wiki_items_formats_buy_price():
    payload = _payload()
    payload["items"][0]["buyPrice"] = 1358
    items = wiki.build_wiki_items(payload)
    disco = next(i for i in items if i["name"] == "Disco Bomb")
    assert disco["price_raw"] == "1.4k"


def test_build_wiki_items_player_price_wins_over_buy_price():
    payload = _payload()
    detail = payload["details"]["0"]["0-1"]
    detail["playerPrice"] = 50000
    detail["buyPrice"] = 1358
    payload["items"][0]["buyPrice"] = 999
    items = wiki.build_wiki_items(payload)
    disco = next(i for i in items if i["name"] == "Disco Bomb")
    assert disco["price_raw"] == "50k"


def test_build_wiki_items_falls_back_to_buy_price():
    payload = _payload()
    detail = payload["details"]["0"]["0-1"]
    detail["playerPrice"] = 0
    detail["buyPrice"] = 2000
    items = wiki.build_wiki_items(payload)
    disco = next(i for i in items if i["name"] == "Disco Bomb")
    assert disco["price_raw"] == "2k"


def test_build_wiki_items_empty_when_no_price_available():
    payload = _payload()
    detail = payload["details"]["0"]["0-1"]
    detail["playerPrice"] = 0
    detail["buyPrice"] = 0
    items = wiki.build_wiki_items(payload)
    disco = next(i for i in items if i["name"] == "Disco Bomb")
    assert disco["price_raw"] is None


def test_detail_chunks_use_wiki_chunking():
    items = [
        {"typeId": 0, "itemId": 38},    # (0*10000+38)//250 = 0
        {"typeId": 1, "itemId": 38},    # (10000+38)//250 = 40
        {"typeId": 1, "itemId": 5000},  # (10000+5000)//250 = 60
        {"typeId": 10, "itemId": 14},   # (100000+14)//250 = 400
        {"typeId": None, "itemId": 1},  # skipped
    ]
    assert wiki._detail_chunks(items) == [0, 40, 60, 400]


def test_vendor_sources_become_vendors_not_drops():
    payload = _payload()
    payload["items"].append(
        {"id": "10-14", "typeId": 10, "itemId": 14, "name": "Ben 10 Hoverboard",
         "routeId": "ben-10-hoverboard"})
    payload["details"]["0"]["10-14"] = {
        "id": "10-14", "name": "Ben 10 Hoverboard",
        "sources": [
            {"kind": "vendor",
             "npc": {"name": "Plumber Paul", "icon": "abc.png"},
             "price": 12000, "areaZone": "Offworld Plaza - Downtown"},
        ],
        "containingCrates": [],
    }
    lookup = wiki.build_lookup(payload)
    entry = lookup["ben 10 hoverboard"][0]
    assert entry["drops"] == []
    assert entry["vendors"][0]["name"] == "Plumber Paul"
    assert entry["vendors"][0]["price"] == 12000
    assert entry["vendors"][0]["area"] == "Offworld Plaza - Downtown"
    assert "abc.png" in wiki.collect_icon_names(entry)


def test_flat_details_layout_is_supported():
    payload = _payload()
    payload["schema"] = 2
    payload["details"] = {
        "0-1": payload["details"]["0"]["0-1"],
    }
    lookup = wiki.build_lookup(payload)
    entry = lookup["disco bomb"][0]
    assert entry["description"] == "Throw the Boogie Man's Disco Bombs."
    assert entry["drops"]


def test_icon_url_hash_icon_uses_icons_bucket():
    assert wiki._icon_url("abc123.png") == \
        "https://fusionfall.wiki/icons/abc123.png"


def test_icon_url_slash_icon_uses_site_root():
    # UI/EP art is stored as a site-relative path, not in the /icons bucket.
    assert wiki._icon_url("/ui/ep/ep_big_18.png") == \
        "https://fusionfall.wiki/ui/ep/ep_big_18.png"


def test_icon_rel_path_normalises_leading_slash():
    from app import config
    path = wiki._icon_rel_path("/ui/ep/ep_big_18.png")
    # Must stay under the cache dir (not escape to the drive root) and keep
    # the nested ui/ep structure.
    assert path.is_relative_to(config.WIKI_ICON_DIR)
    assert path.relative_to(config.WIKI_ICON_DIR).as_posix() == \
        "ui/ep/ep_big_18.png"


def test_icon_rel_path_hash_icon_unchanged():
    from app import config
    path = wiki._icon_rel_path("abc123.png")
    assert path == config.WIKI_ICON_DIR / "abc123.png"


def test_icon_local_path_missing_returns_none():
    assert wiki.icon_local_path("does-not-exist-xyz.png") is None


def test_format_taros_matches_guide_shorthand():
    """Prices are shown as Taros shorthand (5k, 1.5m), without a symbol."""
    assert wiki.format_taros(1358) == "1.4k"
    assert wiki.format_taros(5000) == "5k"
    assert wiki.format_taros(450000) == "450k"
    assert wiki.format_taros(1500000) == "1.5m"
    assert wiki.format_taros(1000000) == "1m"
    assert wiki.format_taros(246) == "246"

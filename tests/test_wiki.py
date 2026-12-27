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
    assert disco["price_raw"] == "$1,358"

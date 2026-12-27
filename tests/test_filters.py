"""Tests for search, filtering, sorting and facet discovery."""
from app import filters


def make_item(**overrides):
    item = {
        "id": "abc123",
        "name": "Cannonbolt Armor",
        "category": "Base-Game Items",
        "section": "The 7 Legendary Sets",
        "level": 34,
        "rarity": "Ultra Rare",
        "price_raw": "80k",
        "price_value": 80000.0,
        "trend": "Stable",
        "demand": "Average",
        "source_label": "Location(s)",
        "source_value": "Jurassic Centurion, A",
        "favorite": 0,
    }
    item.update(overrides)
    return item


SAMPLE = [
    make_item(id="1", name="Cannonbolt Armor", category="Base-Game Items",
              level=34, rarity="Ultra Rare", price_raw="80k",
              price_value=80000.0, trend="Stable", demand="Average"),
    make_item(id="2", name="Jungle Shirt", category="Base-Game Items",
              level=36, rarity="Ultra Rare", price_raw="30k",
              price_value=30000.0, trend="Stable", demand="Average"),
    make_item(id="3", name="Party Hat", category="Code Items",
              level=None, rarity=None, price_raw="20k",
              price_value=20000.0, trend="Stable", demand="Low",
              favorite=1),
    make_item(id="4", name="Racer D Helmet", category="Racing Items",
              level=4, rarity="Rare", price_raw="5k", price_value=5000.0,
              trend="Unstable", demand="Low"),
    make_item(id="5", name="Leprechaun Hat", category="Event Items",
              level=4, rarity="Ultra Rare", price_raw="5k",
              price_value=5000.0, trend="Unstable", demand="Low"),
]


class TestSearch:
    def test_by_name(self):
        assert [i["id"] for i in filters.search_items(SAMPLE, "cannonbolt")] == ["1"]

    def test_case_insensitive_partial(self):
        assert len(filters.search_items(SAMPLE, "helmet")) == 1

    def test_by_id(self):
        matches = filters.search_items(SAMPLE, SAMPLE[0]["id"])
        assert matches[0]["id"] == SAMPLE[0]["id"]

    def test_by_description_location(self):
        assert filters.search_items(SAMPLE, "jurassic")[0]["id"] == "1"

    def test_empty_query_returns_all(self):
        assert len(filters.search_items(SAMPLE, "")) == len(SAMPLE)
        assert len(filters.search_items(SAMPLE, "   ")) == len(SAMPLE)

    def test_no_match(self):
        assert filters.search_items(SAMPLE, "zzzzz") == []


class TestFilters:
    def test_category(self):
        state = filters.FilterState(categories=["Racing Items"])
        assert [i["id"] for i in filters.apply_filters(SAMPLE, state)] == ["4"]

    def test_rarity(self):
        state = filters.FilterState(rarities=["Rare"])
        assert [i["id"] for i in filters.apply_filters(SAMPLE, state)] == ["4"]

    def test_level_range(self):
        state = filters.FilterState(level_min=30, level_max=35)
        assert [i["id"] for i in filters.apply_filters(SAMPLE, state)] == ["1"]

    def test_multiple_simultaneous_filters(self):
        state = filters.FilterState(categories=["Base-Game Items"],
                                    rarities=["Ultra Rare"],
                                    demands=["Average"],
                                    level_min=35)
        assert [i["id"] for i in filters.apply_filters(SAMPLE, state)] == ["2"]

    def test_favorites_only(self):
        state = filters.FilterState(favorites_only=True)
        assert [i["id"] for i in filters.apply_filters(SAMPLE, state)] == ["3"]

    def test_empty_state_passes_all(self):
        assert len(filters.apply_filters(SAMPLE, filters.FilterState())) == 5


class TestSorting:
    def test_sort_by_name(self):
        result = filters.sort_items(SAMPLE, "name")
        assert [i["name"] for i in result] == sorted(
            i["name"] for i in SAMPLE)

    def test_sort_descending(self):
        result = filters.sort_items(SAMPLE, "name", descending=True)
        assert result[0]["name"] == "Racer D Helmet"

    def test_sort_by_level_none_last(self):
        result = filters.sort_items(SAMPLE, "level")
        assert result[-1]["name"] == "Party Hat"  # None level sinks

    def test_sort_by_rarity_order(self):
        result = filters.sort_items(SAMPLE, "rarity")
        assert result[0]["rarity"] in ("Common", None) or \
            filters.RARITY_ORDER[result[0]["rarity"].lower()] <= 2

    def test_sort_by_price(self):
        result = filters.sort_items(SAMPLE, "price", descending=True)
        assert result[0]["price_value"] == 80000.0


class TestAggregates:
    def test_categories_with_counts(self):
        counts = dict(filters.categories_with_counts(SAMPLE))
        assert counts["Base-Game Items"] == 2
        assert counts["Code Items"] == 1

    def test_facet_values(self):
        assert set(filters.facet_values(SAMPLE, "rarity")) == \
            {"Ultra Rare", "Rare"}
    def test_equipment_groups_sorts_by_count(self):
        wiki_items = [
            make_item(category="Body", section="Body"),
            make_item(category="Body", section="Body"),
            make_item(category="Hat", section="Hat"),
            make_item(category="Weapon", section="Shattergun"),
        ]
        groups = filters.equipment_groups(wiki_items)
        # Body (2) first, then Hat (1) and Weapon (1) alphabetically.
        assert [g[0] for g in groups] == ["Body", "Hat", "Weapon"]
        assert groups[0][1] == 2

    def test_equipment_groups_weapon_variants(self):
        wiki_items = [
            make_item(category="Weapon", section="Shattergun"),
            make_item(category="Weapon", section="Shattergun"),
            make_item(category="Weapon", section="Rocket"),
        ]
        groups = filters.equipment_groups(wiki_items)
        weapon = next(g for g in groups if g[0] == "Weapon")
        assert weapon[1] == 3
        assert weapon[2] == [("Shattergun", 2), ("Rocket", 1)]

    def test_equipment_groups_flat_type_has_no_variants(self):
        wiki_items = [
            make_item(category="Body", section="Body"),
            make_item(category="Hat", section="Hat"),
        ]
        groups = filters.equipment_groups(wiki_items)
        for type_name, _count, variants in groups:
            assert variants == []

    def test_equipment_groups_skips_uncategorised(self):
        wiki_items = [
            make_item(category="Body", section="Body"),
            make_item(category=None, section=None),
        ]
        groups = filters.equipment_groups(wiki_items)
        assert [g[0] for g in groups] == ["Body"]

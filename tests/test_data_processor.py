"""Tests for spreadsheet parsing and data normalization."""
import pytest

from app import data_processor as dp


class TestParseName:
    def test_standard_multiline(self):
        parsed = dp.parse_name("PPG Racing Helmet\n(Lvl 4)\nUltra Rare")
        assert parsed.name == "PPG Racing Helmet"
        assert parsed.level == 4
        assert parsed.rarity == "Ultra Rare"

    def test_stray_parenthesis(self):
        parsed = dp.parse_name("Firebreather Torso\n(Lvl 4)\nUltra Rare)")
        assert parsed.level == 4
        assert parsed.rarity == "Ultra Rare"
        assert ")" not in parsed.name

    def test_community_typo(self):
        parsed = dp.parse_name("Monkey's King Crown\n(Lvl 4)\nUtra Rare")
        assert parsed.rarity == "Ultra Rare"

    def test_no_level_no_rarity(self):
        parsed = dp.parse_name("Party Hat")
        assert parsed.name == "Party Hat"
        assert parsed.level is None
        assert parsed.rarity is None

    def test_rarity_only(self):
        parsed = dp.parse_name("Some Hat\n(Lvl 2)\nRare")
        assert parsed.rarity == "Rare"
        assert parsed.level == 2

    def test_none_input(self):
        parsed = dp.parse_name(None)
        assert parsed.name == ""


class TestParsePrice:
    @pytest.mark.parametrize("raw,expected", [
        ("5k", 5000.0),
        ("30k", 30000.0),
        ("1.5m+", 1_500_000.0),
        ("450k+", 450_000.0),
        ("1m+", 1_000_000.0),
        ("100,000", 100_000.0),
        ("N/A", None),
        ("TBD", None),
        ("?", None),
        ("", None),
        (None, None),
        ("weird", None),
    ])
    def test_prices(self, raw, expected):
        assert dp.parse_price(raw) == expected


class TestSheetParsing:
    def test_standard_layout(self, standard_sheet):
        items = dp.parse_sheet(standard_sheet)
        assert len(items) == 4  # duplicate removed

        by_name = {i["name"]: i for i in items}
        cannon = by_name["Cannonbolt Armor"]
        assert cannon["category"] == "Test Items"
        assert cannon["section"] == "The 7 Legendary Sets"
        assert cannon["level"] == 34
        assert cannon["rarity"] == "Ultra Rare"
        assert cannon["price_raw"] == "80k"
        assert cannon["price_value"] == 80000.0
        assert cannon["trend"] == "Stable"
        assert cannon["demand"] == "Average"
        assert cannon["source_value"] == "Jurassic Centurion, A"
        assert cannon["source_sheet"] == "Test Items"
        assert cannon["source_cell"] == "B3"

    def test_item_without_level(self, standard_sheet):
        items = dp.parse_sheet(standard_sheet)
        party = next(i for i in items if i["name"] == "Party Hat")
        assert party["level"] is None
        assert party["section"] == "The 7 Legendary Sets"

    def test_raw_fields_preserved(self, standard_sheet):
        items = dp.parse_sheet(standard_sheet)
        cannon = next(i for i in items if i["name"] == "Cannonbolt Armor")
        assert cannon["raw"]["Name (Lvl)"] == "Cannonbolt Armor\n(Lvl 34)\nUltra Rare"
        assert cannon["raw"]["Price"] == "80k"
        assert "Section" in cannon["raw"]

    def test_headerless_layout(self, headerless_sheet):
        layout = dp.detect_layout(headerless_sheet)
        assert layout.has_header_row is False
        assert [b.name_col for b in layout.blocks] == [1, 8]

        items = dp.parse_sheet(headerless_sheet)
        assert len(items) == 2
        names = {i["name"] for i in items}
        assert names == {"PPG Racing Helmet", "Racer D Helmet"}
        helmet = next(i for i in items if i["name"] == "PPG Racing Helmet")
        assert helmet["section"] == "Pokey Oaks Junior High"
        assert helmet["level"] == 4
        assert helmet["rarity"] == "Ultra Rare"
        racer = next(i for i in items if i["name"] == "Racer D Helmet")
        assert racer["section"] == "Mandark's House"


class TestDeduplication:
    def test_exact_duplicates_removed(self):
        base = {"category": "X", "name": "Party Hat", "price_raw": "20k",
                "trend": "Stable", "demand": "Low", "source_value": "Code"}
        dup = dict(base)
        other = dict(base, name="Different Hat")
        result = dp.dedupe_items([base, dict(dup), other])
        assert len(result) == 2

    def test_price_difference_kept(self):
        base = {"category": "X", "name": "Panzer Helmet", "price_raw": "10k",
                "trend": "Unstable", "demand": "Average",
                "source_value": "Green Gullet"}
        variant = dict(base, price_raw="20k")
        result = dp.dedupe_items([base, variant])
        assert len(result) == 2

    def test_ids_assigned_and_stable(self):
        items = dp.assign_ids([{"category": "X", "name": "Hat",
                                "content_hash": "abc"}])
        assert items[0]["id"]
        again = dp.assign_ids([{"category": "X", "name": "Hat",
                                "content_hash": "abc"}])
        assert items[0]["id"] == again[0]["id"]


class TestCellReference:
    def test_references(self):
        assert dp.cell_reference(0, 0) == "A1"
        assert dp.cell_reference(2, 1) == "B3"
        assert dp.cell_reference(0, 26) == "AA1"
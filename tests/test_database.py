"""Tests for SQLite database operations and the sync diff logic."""
from app import data_processor as dp
from app.database import InventoryDatabase


def make_items():
    items = dp.assign_ids([
        {"category": "Base-Game Items", "section": "S1",
         "name": "Cannonbolt Armor", "level": 34, "rarity": "Ultra Rare",
         "price_raw": "80k", "price_value": 80000.0, "trend": "Stable",
         "demand": "Average", "source_label": "Location(s)",
         "source_value": "Green Maw", "source_sheet": "Base-Game Items",
         "source_cell": "B3", "image": None,
         "raw": {"Name (Lvl)": "Cannonbolt Armor\n(Lvl 34)\nUltra Rare"}},
        {"category": "Code Items", "section": None,
         "name": "Party Hat", "level": None, "rarity": None,
         "price_raw": "20k", "price_value": 20000.0, "trend": "Stable",
         "demand": "Low", "source_label": "Code", "source_value": "partytime",
         "source_sheet": "Code Items", "source_cell": "B2", "image": None,
         "raw": {}},
    ])
    return items


class TestDatabase:
    def test_crud(self, tmp_path):
        db = InventoryDatabase(tmp_path / "test.db")
        try:
            assert db.item_count() == 0
            items = make_items()
            stats = db.sync_items(items)
            assert stats == {"added": 2, "updated": 0, "removed": 0}
            assert db.item_count() == 2

            item = db.get_item(items[0]["id"])
            assert item["name"] == "Cannonbolt Armor"
            assert item["favorite"] == 0

            db.set_favorite(items[0]["id"], True)
            assert db.get_item(items[0]["id"])["favorite"] == 1
        finally:
            db.close()

    def test_sync_updates_and_removes(self, tmp_path):
        db = InventoryDatabase(tmp_path / "test.db")
        try:
            items = make_items()
            db.sync_items(items)
            db.set_favorite(items[0]["id"], True)

            # Modify one item, drop the other, add a third.
            modified = dp.assign_ids(
                [dict(items[0], price_raw="90k", price_value=90000.0)])[0]
            assert modified["id"] == items[0]["id"]  # id is position-stable
            new_item = dp.assign_ids([
                {"category": "Event Items", "name": "New Hat", "level": 4,
                 "rarity": "Rare", "price_raw": "5k", "price_value": 5000.0,
                 "trend": "Unstable", "demand": "Low",
                 "source_label": "Source", "source_value": "Easter",
                 "source_sheet": "Event Items", "source_cell": "B5",
                 "image": None, "raw": {}}])[0]

            stats = db.sync_items([modified, new_item])
            assert stats["added"] == 1
            assert stats["updated"] == 1
            assert stats["removed"] == 1
            assert db.item_count() == 2

            # Favorite of the removed item is gone; unchanged favorites kept.
            kept = db.get_item(modified["id"])
            assert kept["favorite"] == 1
            assert kept["price_raw"] == "90k"
        finally:
            db.close()

    def test_meta_roundtrip(self, tmp_path):
        db = InventoryDatabase(tmp_path / "test.db")
        try:
            assert db.get_meta("last_sync") is None
            db.set_meta("last_sync", "2025-01-01 00:00:00 UTC")
            assert db.get_meta("last_sync") == "2025-01-01 00:00:00 UTC"
            assert db.health_check() is True
        finally:
            db.close()

    def test_idempotent_sync(self, tmp_path):
        db = InventoryDatabase(tmp_path / "test.db")
        try:
            items = make_items()
            db.sync_items(items)
            stats = db.sync_items(items)
            assert stats == {"added": 0, "updated": 0, "removed": 0}
        finally:
            db.close()
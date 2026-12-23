"""Tests for the scraper's retry/offline behavior and a real-data
integration test that runs against the cached spreadsheet export."""
import io

import pytest

from app import config, scraper


class _FakeResponse:
    def __init__(self, content, status=200):
        self.content = content
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise scraper.requests.HTTPError(f"status {self.status_code}")


class TestFetchWorkbook:
    def test_retry_then_success(self, monkeypatch, tmp_path):
        calls = {"n": 0}

        def fake_get(url, **kwargs):
            calls["n"] += 1
            if calls["n"] < 3:
                raise scraper.requests.ConnectionError("boom")
            return _FakeResponse(b"payload")

        monkeypatch.setattr(scraper.requests, "get", fake_get)
        monkeypatch.setattr(scraper.requests, "HTTPError", scraper.requests.HTTPError)
        monkeypatch.setattr(config, "HTTP_RETRY_BACKOFF_SECONDS", 0.01)
        monkeypatch.setattr(config, "CACHE_XLSX_PATH", tmp_path / "cache.xlsx")

        payload, from_cache, status = scraper.fetch_workbook(force_remote=True)
        assert payload == b"payload"
        assert from_cache is False
        assert status == "Online"
        assert calls["n"] == 3

    def test_offline_fallback_to_cache(self, monkeypatch, tmp_path):
        cache = tmp_path / "cache.xlsx"
        cache.write_bytes(b"cached-bytes")

        def fail_get(url, **kwargs):
            raise scraper.requests.ConnectionError("offline")

        monkeypatch.setattr(scraper.requests, "get", fail_get)
        monkeypatch.setattr(config, "CACHE_XLSX_PATH", cache)
        monkeypatch.setattr(config, "HTTP_RETRY_BACKOFF_SECONDS", 0.01)

        payload, from_cache, status = scraper.fetch_workbook(force_remote=True)
        assert payload == b"cached-bytes"
        assert from_cache is True
        assert "cached" in status

    def test_offline_without_cache_raises(self, monkeypatch, tmp_path):
        def fail_get(url, **kwargs):
            raise scraper.requests.ConnectionError("offline")

        monkeypatch.setattr(scraper.requests, "get", fail_get)
        monkeypatch.setattr(config, "CACHE_XLSX_PATH", tmp_path / "missing.xlsx")
        monkeypatch.setattr(config, "HTTP_RETRY_BACKOFF_SECONDS", 0.01)

        with pytest.raises(scraper.SourceUnavailableError):
            scraper.fetch_workbook(force_remote=True)


@pytest.fixture(scope="module")
def real_workbook_bytes():
    """Download the real spreadsheet once (or reuse the local cache)."""
    if config.CACHE_XLSX_PATH.exists():
        return config.CACHE_XLSX_PATH.read_bytes()
    try:
        payload, _, _ = scraper.fetch_workbook(force_remote=True)
        return payload
    except scraper.SourceUnavailableError:
        pytest.skip("Spreadsheet not reachable and no cache available")


class TestRealDataIntegration:
    def test_parses_real_inventory(self, real_workbook_bytes):
        from app import data_processor

        items = data_processor.parse_all(real_workbook_bytes)
        assert len(items) > 300, f"expected a large inventory, got {len(items)}"

        categories = {i["category"] for i in items}
        expected = {"Base-Game Items", "Event Items", "Racing Items",
                    "Code Items", "World Boss Items", "Most Valued Items"}
        assert expected.issubset(categories), categories

        # Level and rarity normalization works on real data.
        leveled = [i for i in items if i["level"] is not None]
        assert len(leveled) > 200
        rarities = {i["rarity"] for i in items if i["rarity"]}
        assert "Ultra Rare" in rarities and "Rare" in rarities

        # Prices are normalized where numeric.
        priced = [i for i in items if i["price_value"] is not None]
        assert len(priced) > 100

        # Many items carry their spreadsheet thumbnail.
        with_images = sum(1 for i in items if i.get("image"))
        assert with_images > 100

        # Every item keeps its source reference.
        assert all(i["source_sheet"] and i["source_cell"] for i in items)
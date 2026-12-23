"""Shared pytest fixtures and path setup."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import openpyxl
import pytest


def make_standard_sheet(rows):
    """Build a worksheet with the standard 6-column group layout."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Test Items"
    header = ["Image", "Name (Lvl)", "Price", "Trend", "Demand",
              "Location(s)"]
    for r, row in enumerate([header] + rows, start=1):
        for c, value in enumerate(row):
            if value is not None:
                ws.cell(row=r, column=c + 1, value=value)
    return ws


def make_headerless_sheet(rows):
    """Build a worksheet without headers (Racing Items style)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Headerless"
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row):
            if value is not None:
                ws.cell(row=r, column=c + 1, value=value)
    return ws


@pytest.fixture
def standard_sheet():
    return make_standard_sheet([
        ["The 7 Legendary Sets"],                                    # title row
        [None, "Cannonbolt Armor\n(Lvl 34)\nUltra Rare",
         "80k", "Stable", "Average", "Jurassic Centurion, A"],
        [None, "Jungle Shirt \n(Lvl 36)\nUltra Rare",
         "30k", "Stable", "Average", "Tera Claw, A"],
        [None, "Party Hat", "20k", "Stable", "Low", "Code Item"],
        [None, "Party Hat", "20k", "Stable", "Low", "Code Item"],   # duplicate
    ])


@pytest.fixture
def headerless_sheet():
    # Mirrors the real "Racing Items" geometry: 7-column stride, titles in
    # the first column of each block, item data starting one column later.
    return make_headerless_sheet([
        ["Pokey Oaks Junior High", None, None, None, None, None, None,
         "Mandark's House"],                                       # titles
        [None, "PPG Racing Helmet\n(Lvl 4)\nUltra Rare", "5k",
         "Unstable", "Low", "5 Star Pokey Oaks Crate"],
        [None, None, None, None, None, None, None, None,
         "Racer D Helmet\n(Lvl 4)\n Rare", "5k",
         "Unstable", "Low", "5 Star Mandark Crate"],
    ])
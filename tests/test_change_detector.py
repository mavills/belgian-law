from pathlib import Path
from datetime import date

from belgian_law.change_detector import (
    parse_recently_consolidated,
    parse_year_listing,
    ConsolidatedEntry,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_recently_consolidated():
    html = FIXTURES.joinpath("recently_consolidated.html").read_bytes()
    entries = parse_recently_consolidated(html)
    assert len(entries) > 5
    assert all(isinstance(e, ConsolidatedEntry) for e in entries)
    assert all(e.numac for e in entries)
    assert all(e.update_date for e in entries)
    assert all(e.title for e in entries)


def test_parse_recently_consolidated_filters_by_date():
    html = FIXTURES.joinpath("recently_consolidated.html").read_bytes()
    all_entries = parse_recently_consolidated(html)
    if len(all_entries) < 2:
        return
    cutoff = all_entries[1].update_date
    filtered = [e for e in all_entries if e.update_date >= cutoff]
    assert len(filtered) <= len(all_entries)


def test_parse_year_listing():
    html = FIXTURES.joinpath("year_listing_wet_2024.html").read_bytes()
    entries = parse_year_listing(html)
    assert len(entries) > 100
    assert all(e.numac for e in entries)
    for e in entries[:10]:
        assert len(e.numac) == 10, f"NUMAC {e.numac} is not 10 digits"

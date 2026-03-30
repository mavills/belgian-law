from datetime import date
from pathlib import Path

from belgian_law.parser import extract_cn, extract_version_count, extract_version_dates

FIXTURES = Path(__file__).parent / "fixtures"


def test_extract_version_count():
    html = FIXTURES.joinpath("current_page_with_versions_nl.html").read_bytes()
    count = extract_version_count(html)
    assert count == 36


def test_extract_version_count_no_versions():
    html = b"<html><body><div class='plain-text'><p>No versions</p></div></body></html>"
    count = extract_version_count(html)
    assert count == 0


def test_extract_cn():
    html = FIXTURES.joinpath("current_page_with_versions_nl.html").read_bytes()
    cn = extract_cn(html)
    assert cn == "2014042508"


def test_extract_cn_from_consolidated():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    cn = extract_cn(html)
    assert cn == "2014042508"


def test_extract_version_dates():
    html = FIXTURES.joinpath("archived_version_nl.html").read_bytes()
    dates = extract_version_dates(html)
    assert len(dates) >= 30
    assert all(isinstance(k, int) for k in dates)
    assert all(isinstance(v, date) for v in dates.values())
    assert 2 in dates or 3 in dates


def test_extract_version_dates_chronological():
    html = FIXTURES.joinpath("archived_version_nl.html").read_bytes()
    dates = extract_version_dates(html)
    sorted_versions = sorted(dates.keys())
    assert dates[sorted_versions[0]] < dates[sorted_versions[-1]], (
        "Earliest version date should precede latest version date"
    )

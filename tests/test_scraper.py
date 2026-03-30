from belgian_law.models import LawType
from belgian_law.scraper import (
    build_eli_url,
    build_recently_consolidated_url,
    build_year_listing_url,
)


def test_build_eli_url_nl():
    url = build_eli_url("2014003194", LawType.WET, "2014-04-25", language="nl")
    assert url == "https://www.ejustice.just.fgov.be/eli/wet/2014/04/25/2014003194/justel"


def test_build_eli_url_fr():
    url = build_eli_url("2014003194", LawType.WET, "2014-04-25", language="fr")
    assert url == "https://www.ejustice.just.fgov.be/eli/loi/2014/04/25/2014003194/justel"


def test_build_eli_url_besluit():
    url = build_eli_url("2024001234", LawType.BESLUIT, "2024-06-15", language="nl")
    assert url == "https://www.ejustice.just.fgov.be/eli/besluit/2024/06/15/2024001234/justel"


def test_build_recently_consolidated_url():
    url = build_recently_consolidated_url(language="nl")
    assert "cgi_wet/summary.pl" in url
    assert "type=cons" in url
    assert "language=nl" in url


def test_build_year_listing_url():
    url = build_year_listing_url(LawType.WET, 2024, language="nl")
    assert url == "https://www.ejustice.just.fgov.be/eli/wet/2024/"


def test_build_year_listing_url_fr():
    url = build_year_listing_url(LawType.WET, 2024, language="fr")
    assert url == "https://www.ejustice.just.fgov.be/eli/loi/2024/"

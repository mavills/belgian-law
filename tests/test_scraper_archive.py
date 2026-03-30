from belgian_law.scraper import build_archive_url, build_current_page_url


def test_build_archive_url():
    url = build_archive_url("2014003194", "2014042508", 36, "nl")
    assert "arch=036" in url
    assert "numac_search=2014003194" in url
    assert "cn_search=2014042508" in url
    assert "view_numac=2014003194nx2014042508nx2014042508nl" in url
    assert "language=nl" in url


def test_build_archive_url_fr():
    url = build_archive_url("2014003194", "2014042508", 1, "fr")
    assert "arch=001" in url
    assert "lg_txt=f" in url
    assert "view_numac=2014003194nx2014042508nx2014042508fr" in url


def test_build_archive_url_zero_pads():
    url = build_archive_url("2014003194", "2014042508", 5, "nl")
    assert "arch=005" in url


def test_build_current_page_url():
    url = build_current_page_url("2014003194", "2014042508", "nl")
    assert "&arch=" not in url
    assert "?arch=" not in url
    assert "numac_search=2014003194" in url
    assert "cn_search=2014042508" in url
    assert "view_numac=2014003194nx2014042508nx2014042508nl" in url

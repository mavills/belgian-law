from __future__ import annotations

import hashlib
import logging
import time
from pathlib import Path

import httpx

from belgian_law.models import LawType

logger = logging.getLogger(__name__)

BASE_URL = "https://www.ejustice.just.fgov.be"


def build_eli_url(numac: str, law_type: LawType, promulgation_date: str, language: str) -> str:
    slug = law_type.nl_slug if language == "nl" else law_type.fr_slug
    year, month, day = promulgation_date.split("-")
    return f"{BASE_URL}/eli/{slug}/{year}/{month}/{day}/{numac}/justel"


def build_recently_consolidated_url(language: str = "nl") -> str:
    return f"{BASE_URL}/cgi_wet/summary.pl?language={language}&type=cons&sort=date_upd"


def build_year_listing_url(law_type: LawType, year: int, language: str = "nl") -> str:
    slug = law_type.nl_slug if language == "nl" else law_type.fr_slug
    return f"{BASE_URL}/eli/{slug}/{year}/"


_LG_TXT_MAP = {"nl": "n", "fr": "f", "de": "d"}


def build_archive_url(numac: str, cn: str, version: int, language: str) -> str:
    lg_txt = _LG_TXT_MAP[language]
    view_numac = f"{numac}nx{cn}nx{cn}{language}"
    return (
        f"{BASE_URL}/cgi_loi/article.pl?"
        f"language={language}&arch={version:03d}&lg_txt={lg_txt}"
        f"&numac_search={numac}&cn_search={cn}"
        f"&caller=eli&view_numac={view_numac}"
    )


def build_current_page_url(numac: str, cn: str, language: str) -> str:
    lg_txt = _LG_TXT_MAP[language]
    view_numac = f"{numac}nx{cn}nx{cn}{language}"
    return (
        f"{BASE_URL}/cgi_loi/article.pl?"
        f"language={language}&lg_txt={lg_txt}"
        f"&numac_search={numac}&cn_search={cn}"
        f"&caller=eli&view_numac={view_numac}"
    )


class JustelScraper:
    def __init__(self, rate_limit: float = 1.0, cache_dir: Path | None = None):
        self._rate_limit = rate_limit
        self._last_request_time = 0.0
        self._cache_dir = cache_dir
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)
        self._client = httpx.Client(
            timeout=30.0,
            follow_redirects=True,
            headers={"User-Agent": "belgian-law-sync/0.1 (https://github.com/belgian-law)"},
        )

    def _cache_path(self, url: str) -> Path | None:
        if not self._cache_dir:
            return None
        url_hash = hashlib.sha256(url.encode()).hexdigest()[:16]
        return self._cache_dir / f"{url_hash}.html"

    def _wait_for_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < self._rate_limit:
            time.sleep(self._rate_limit - elapsed)

    def fetch(self, url: str) -> bytes:
        cache_path = self._cache_path(url)
        if cache_path and cache_path.exists():
            logger.debug("Cache hit: %s", url)
            return cache_path.read_bytes()

        self._wait_for_rate_limit()
        logger.info("Fetching %s", url)
        response = self._client.get(url)
        self._last_request_time = time.monotonic()
        response.raise_for_status()

        if cache_path:
            cache_path.write_bytes(response.content)

        return response.content

    def fetch_consolidated_law(self, numac: str, law_type: LawType, promulgation_date: str) -> tuple[bytes, bytes]:
        url_nl = build_eli_url(numac, law_type, promulgation_date, language="nl")
        url_fr = build_eli_url(numac, law_type, promulgation_date, language="fr")
        html_nl = self.fetch(url_nl)
        html_fr = self.fetch(url_fr)
        return html_nl, html_fr

    def fetch_recently_consolidated(self) -> bytes:
        url = build_recently_consolidated_url()
        return self.fetch(url)

    def fetch_year_listing(self, law_type: LawType, year: int) -> bytes:
        url = build_year_listing_url(law_type, year)
        return self.fetch(url)

    def fetch_archived_version(self, numac: str, cn: str, version: int, language: str) -> bytes:
        url = build_archive_url(numac, cn, version, language)
        return self.fetch(url)

    def fetch_current_page_raw(self, numac: str, cn: str, language: str) -> bytes:
        url = build_current_page_url(numac, cn, language)
        return self.fetch(url)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> JustelScraper:
        return self

    def __exit__(self, *args) -> None:
        self.close()

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from bs4 import BeautifulSoup

_DUTCH_MONTHS = {
    "januari": 1, "februari": 2, "maart": 3, "april": 4,
    "mei": 5, "juni": 6, "juli": 7, "augustus": 8,
    "september": 9, "oktober": 10, "november": 11, "december": 12,
}


@dataclass
class ConsolidatedEntry:
    numac: str
    title: str
    update_date: date


def _parse_date_header(text: str) -> date:
    text = text.replace("\xa0", " ").strip()
    parts = text.split()
    if len(parts) != 3:
        raise ValueError(f"Cannot parse date header: {text}")
    day = int(parts[0])
    month = _DUTCH_MONTHS.get(parts[1].lower())
    if month is None:
        raise ValueError(f"Unknown month in date header: {parts[1]}")
    year = int(parts[2])
    return date(year, month, day)


def parse_recently_consolidated(html: bytes) -> list[ConsolidatedEntry]:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    entries = []
    current_date = None

    for list_div in soup.find_all("div", class_="list"):
        h2 = list_div.find("h2", class_="list-title")
        if h2:
            try:
                current_date = _parse_date_header(h2.get_text())
            except ValueError:
                continue

        if current_date is None:
            continue

        for item in list_div.find_all("div", class_="list-item"):
            title_link = item.find("a", class_="list-item--title")
            if not title_link:
                continue
            title = title_link.get_text(strip=True)

            numac_btn = item.find("a", class_="read-more")
            if numac_btn:
                numac = numac_btn.get_text(strip=True)
            else:
                href = title_link.get("href", "")
                cn_match = re.search(r"cn_search=(\d+)", href)
                numac = cn_match.group(1) if cn_match else ""

            if numac:
                entries.append(ConsolidatedEntry(
                    numac=numac,
                    title=title,
                    update_date=current_date,
                ))

    return entries


def parse_year_listing(html: bytes) -> list[ConsolidatedEntry]:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    entries = []

    for row in soup.find_all("tr"):
        links = row.find_all("a", href=re.compile(r"/eli/.*?/justel"))
        if not links:
            continue

        href = links[0].get("href", "")
        numac_match = re.search(r"/(\d{10})/justel", href)
        if not numac_match:
            continue
        numac = numac_match.group(1)

        tds = row.find_all("td")
        title = ""
        if len(tds) >= 2:
            title = tds[1].get_text(strip=True)
            title = re.split(r"Gepubliceerd op|Bron\s*:", title)[0].strip()

        entries.append(ConsolidatedEntry(
            numac=numac,
            title=title,
            update_date=date.today(),
        ))

    return entries

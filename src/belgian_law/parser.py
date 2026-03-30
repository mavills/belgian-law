from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from belgian_law.models import LawMetadata, LawType

_ARTICLE_PATTERN = re.compile(
    r"<[Aa]\s+[^>]*[Nn][Aa][Mm][Ee]=[\"']Art\.([^\"']+)[\"'][^>]*>.*?</[Aa]>"
    r"(?:\s*<[Aa][^>]*>\s*(\S+)\s*</[Aa]>)?"
    r"\.\s*(.*)",
    re.IGNORECASE,
)

_HEADING_PATTERN = re.compile(
    r"<[Aa]\s+[^>]*[Nn][Aa][Mm][Ee]=[\"']LNK(\d+)[\"'][^>]*>(.*?)</[Aa]>\s*-?\s*(.*)",
    re.IGNORECASE,
)

_AMENDMENT_TITLE_PATTERN = re.compile(
    r"title=[\"']([^\"']*(?:Inwerkingtreding|En vigueur)[^\"']*)[\"']",
    re.IGNORECASE,
)

BASE_URL = "https://www.ejustice.just.fgov.be"

_META_LABELS = {
    "nl": {
        "source": "Bron",
        "publication": "Publicatie",
        "numac": "Nummer",
        "page": "bladzijde",
        "dossier": "Dossiernummer",
        "entry_into_force": "Inwerkingtreding",
    },
    "fr": {
        "source": "Source",
        "publication": "Publication",
        "numac": "Numéro",
        "page": "page",
        "dossier": "Dossier numéro",
        "entry_into_force": "Entrée en vigueur",
    },
}

_DUTCH_MONTHS = {
    "januari": 1, "februari": 2, "maart": 3, "april": 4,
    "mei": 5, "juni": 6, "juli": 7, "augustus": 8,
    "september": 9, "oktober": 10, "november": 11, "december": 12,
}

_FRENCH_MONTHS = {
    "janvier": 1, "février": 2, "mars": 3, "avril": 4,
    "mai": 5, "juin": 6, "juillet": 7, "août": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12,
}

_ALL_MONTHS = {**_DUTCH_MONTHS, **_FRENCH_MONTHS}


def _parse_date_text(text: str) -> date:
    text = text.strip().replace("\xa0", " ")
    parts = text.split()
    if len(parts) != 3:
        raise ValueError(f"Cannot parse date: {text}")
    day = int(parts[0])
    month_name = parts[1].lower()
    year = int(parts[2])
    month = _ALL_MONTHS.get(month_name)
    if month is None:
        raise ValueError(f"Unknown month: {month_name}")
    return date(year, month, day)


def _parse_promulgation_date(title_text: str) -> date:
    m = re.match(r"(\d{1,2})\s+(\w+)\s+(\d{4})", title_text.strip())
    if not m:
        raise ValueError(f"Cannot parse promulgation date from title: {title_text}")
    day = int(m.group(1))
    month_name = m.group(2).lower()
    year = int(m.group(3))
    month = _ALL_MONTHS.get(month_name)
    if month is None:
        raise ValueError(f"Unknown month: {month_name}")
    return date(year, month, day)


def _detect_law_type_from_title(title_text: str) -> LawType:
    after_dash = title_text.split(" - ", 1)[-1].strip().lower() if " - " in title_text else title_text.lower()
    type_keywords = {
        "wet ": LawType.WET, "loi ": LawType.WET,
        "koninklijk besluit": LawType.BESLUIT, "arrêté royal": LawType.BESLUIT,
        "ministerieel besluit": LawType.BESLUIT, "arrêté ministériel": LawType.BESLUIT,
        "besluit van de": LawType.BESLUIT, "arrêté du": LawType.BESLUIT,
        "decreet ": LawType.DECREET, "décret ": LawType.DECREET,
        "ordonnantie ": LawType.ORDONNANTIE, "ordonnance ": LawType.ORDONNANTIE,
        "grondwet": LawType.GRONDWET, "constitution": LawType.GRONDWET,
    }
    for keyword, law_type in type_keywords.items():
        if after_dash.startswith(keyword):
            return law_type
    raise ValueError(f"Cannot detect law type from title: {title_text}")


def _strip_label(label_text: str) -> str:
    """Strip trailing colon and spaces from a label, handling variants like 'Foo :', 'Foo:', 'Foo: '."""
    return label_text.strip().rstrip(":").strip()


def extract_metadata(html: bytes, language: str) -> LawMetadata:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    labels = _META_LABELS[language]

    meta_box = soup.find("div", id="list-title-1")
    if not meta_box:
        raise ValueError("Could not find metadata box (div#list-title-1)")

    numac_tag = meta_box.find("span", class_="tag")
    numac = numac_tag.get_text(strip=True) if numac_tag else ""

    title_tag = meta_box.find("p", class_="list-item--title")
    title_text = title_tag.get_text(strip=True) if title_tag else ""

    plain_text = meta_box.find("div", class_="plain-text")
    meta_values: dict[str, str] = {}
    if plain_text:
        for p in plain_text.find_all("p"):
            strong = p.find("strong")
            if strong:
                raw_label = strong.get_text(strip=True)
                normalized_label = _strip_label(raw_label)
                full_text = p.get_text(strip=True)
                value = full_text[len(raw_label):].strip()
                meta_values[normalized_label] = value

    source = meta_values.get(_strip_label(labels["source"]), "")
    pub_date_str = meta_values.get(_strip_label(labels["publication"]), "")
    dossier = meta_values.get(_strip_label(labels["dossier"]), "")
    eif_str = meta_values.get(_strip_label(labels["entry_into_force"]), "")

    promulgation_date = _parse_promulgation_date(title_text)
    publication_date = _parse_date_text(pub_date_str) if pub_date_str else promulgation_date
    entry_into_force = _parse_date_text(eif_str) if eif_str else publication_date
    law_type = _detect_law_type_from_title(title_text)

    return LawMetadata(
        numac=numac,
        law_type=law_type,
        date_promulgation=promulgation_date,
        date_publication=publication_date,
        date_entry_into_force=entry_into_force,
        source=source,
        dossier=dossier,
        title_nl=title_text if language == "nl" else "",
        title_fr=title_text if language == "fr" else "",
    )


def extract_text_blob(html: bytes) -> str:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    text_div = soup.find("div", id="list-title-3")
    if not text_div:
        raise ValueError("Could not find text section (div#list-title-3)")
    h2 = text_div.find("h2")
    if h2:
        h2.decompose()
    return str(text_div)


def _extract_amendments_from_line(line: str) -> list[str]:
    return _AMENDMENT_TITLE_PATTERN.findall(line)


def tokenize_text(blob: str) -> list[dict]:
    lines = re.split(r"<BR\s*/?>", blob, flags=re.IGNORECASE)
    tokens = []

    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue

        amendment_titles = _extract_amendments_from_line(line_stripped)

        heading_match = _HEADING_PATTERN.search(line_stripped)
        if heading_match:
            heading_text = re.sub(
                r"<[^>]+>", "", heading_match.group(2) + " - " + heading_match.group(3)
            ).strip()
            heading_text = heading_text.rstrip(" -").strip()
            tokens.append({
                "type": "heading",
                "text": heading_text,
                "anchor_id": heading_match.group(1),
                "amendments": amendment_titles,
            })
            continue

        article_match = _ARTICLE_PATTERN.search(line_stripped)
        if article_match:
            art_number = article_match.group(1)
            art_number = re.sub(r"[\"'].*", "", art_number)
            text_content = article_match.group(3) or ""
            text_content = re.sub(r"<[^>]+>", "", text_content).strip()
            text_content = text_content.replace("&nbsp;", " ").strip()
            tokens.append({
                "type": "article",
                "number": art_number,
                "text": text_content,
                "amendments": amendment_titles,
            })
            continue

        clean_text = re.sub(r"<[^>]+>", "", line_stripped)
        clean_text = clean_text.replace("&nbsp;", " ").strip()
        if clean_text:
            tokens.append({
                "type": "text",
                "text": clean_text,
                "amendments": amendment_titles,
            })

    return tokens

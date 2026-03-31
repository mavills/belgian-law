from __future__ import annotations

import re
from datetime import date

import yaml
from bs4 import BeautifulSoup

from belgian_law.models import Amendment, Article, Law, LawMetadata, LawType, Section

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

_VAN_KRACHT_PATTERN = re.compile(r"Van kracht tot.*?(\d{2}-\d{2}-\d{4})", re.DOTALL)
_ARCHIVE_HREF_PATTERN = re.compile(r"(?:amp;|[?&])arch=(\d+)")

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

_MINISTER_PATTERN = re.compile(
    r"(?:De|Het)\s+((?:Minister|Staatssecretaris)\s+(?:van|voor)\s+[^,]+),",
    re.IGNORECASE,
)

_KING_NAMES = {"FILIP", "PHILIPPE", "ALBERT", "BOUDEWIJN", "BAUDOUIN", "LEOPOLD"}

_DOSSIER_REF_PATTERN = re.compile(r"(?:Stukken?\s*:\s*)(\d{2}-\d{4})")

_DUTCH_MONTHS = {
    "januari": 1, "februari": 2, "maart": 3, "april": 4,
    "mei": 5, "juni": 6, "juli": 7, "augustus": 8,
    "september": 9, "oktober": 10, "november": 11, "december": 12,
}

_FRENCH_MONTHS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4,
    "mai": 5, "juin": 6, "juillet": 7, "août": 8, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}

_ALL_MONTHS = {**_DUTCH_MONTHS, **_FRENCH_MONTHS}


def _parse_date_text(text: str) -> date:
    text = text.strip().replace("\xa0", " ")
    # Handle concatenated dates like "1 januari 202413 december 2025" — extract just the first
    m = re.match(r"(\d{1,2})\s+(\w+)\s+(\d{4})", text)
    if not m:
        if text.lower() in ("onbepaald", "indéterminée", "indeterminee"):
            return date(9999, 12, 31)
        raise ValueError(f"Cannot parse date: {text}")
    day = int(m.group(1))
    month_name = m.group(2).lower()
    year = int(m.group(3))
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
        "programmawet": LawType.WET, "loi-programme": LawType.WET,
        "financiewet": LawType.WET, "loi de finances": LawType.WET,
        "herziening van": LawType.WET, "révision de": LawType.WET,
        "bijzondere wet": LawType.WET, "loi spéciale": LawType.WET,
        "wetboek": LawType.WET, "code ": LawType.WET,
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


_HEADING_HIERARCHY = {
    "BOEK": 1, "LIVRE": 1,
    "DEEL": 1, "PARTIE": 1,
    "TITEL": 2, "TITRE": 2,
    "HOOFDSTUK": 3, "CHAPITRE": 3,
    "AFDELING": 4, "SECTION": 4,
    "ONDERAFDELING": 5, "SOUS-SECTION": 5,
}


def _heading_level(text: str) -> int:
    first_word = text.split(".")[0].split(" ")[0].upper()
    return _HEADING_HIERARCHY.get(first_word, 6)


def build_ast(tokens: list[dict]) -> list[Section]:
    roots: list[Section] = []
    stack: list[Section] = []

    for token in tokens:
        if token["type"] == "heading":
            level = _heading_level(token["text"])
            section = Section(heading_nl=token["text"], heading_fr="", level=level)

            while stack and stack[-1].level >= level:
                stack.pop()

            if stack:
                stack[-1].children.append(section)
            else:
                roots.append(section)

            stack.append(section)

        elif token["type"] == "article":
            article = Article(
                number=token["number"],
                text_nl=token["text"],
                text_fr="",
                amendments=token.get("amendments", []),
            )
            if stack:
                stack[-1].articles.append(article)
            else:
                roots.append(article)  # type: ignore[arg-type]

        elif token["type"] == "text":
            if stack and stack[-1].articles:
                last_article = stack[-1].articles[-1]
                if last_article.text_nl:
                    last_article.text_nl = last_article.text_nl + "\n\n" + token["text"]
                else:
                    last_article.text_nl = token["text"]

    return roots


def _set_fr_fields(nodes: list[Section | Article]) -> None:
    for node in nodes:
        if isinstance(node, Article):
            node.text_fr = node.text_nl
            node.text_nl = ""
        elif isinstance(node, Section):
            node.heading_fr = node.heading_nl
            node.heading_nl = ""
            for article in node.articles:
                article.text_fr = article.text_nl
                article.text_nl = ""
            _set_fr_fields(node.children)


def _merge_sections(nl_nodes: list, fr_nodes: list) -> list:
    for i, nl_node in enumerate(nl_nodes):
        if i >= len(fr_nodes):
            break
        fr_node = fr_nodes[i]
        if isinstance(nl_node, Article) and isinstance(fr_node, Article):
            nl_node.text_fr = fr_node.text_fr
        elif isinstance(nl_node, Section) and isinstance(fr_node, Section):
            nl_node.heading_fr = fr_node.heading_fr
            for j, nl_article in enumerate(nl_node.articles):
                if j < len(fr_node.articles):
                    nl_article.text_fr = fr_node.articles[j].text_fr
            _merge_sections(nl_node.children, fr_node.children)
    return nl_nodes


def _render_frontmatter(meta: LawMetadata) -> str:
    data = {
        "numac": meta.numac,
        "type": meta.law_type.nl_slug,
        "date_promulgation": meta.date_promulgation.isoformat(),
        "date_publication": meta.date_publication.isoformat(),
        "date_entry_into_force": meta.date_entry_into_force.isoformat(),
        "source": meta.source,
        "dossier": meta.dossier,
        "eli_nl": meta.eli_nl,
        "eli_fr": meta.eli_fr,
        "title_nl": meta.title_nl,
        "title_fr": meta.title_fr,
    }
    return "---\n" + yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False) + "---\n"


def _render_article(article: Article) -> str:
    lines = [
        f"### Artikel {article.number} / Article {article.number}",
        "",
        f"**NL:** {article.text_nl}",
        "",
        f"**FR:** {article.text_fr}",
        "",
    ]
    return "\n".join(lines)


def _render_section(section: Section, depth: int = 1) -> str:
    prefix = "#" * depth
    heading = section.heading_nl or section.heading_fr
    lines = [f"{prefix} {heading}", ""]

    for article in section.articles:
        lines.append(_render_article(article))

    for child in section.children:
        lines.append(_render_section(child, depth + 1))

    return "\n".join(lines)


def render_markdown(law: Law) -> str:
    parts = [_render_frontmatter(law.metadata)]

    for section in law.sections:
        parts.append(_render_section(section, depth=1))

    for article in law.articles:
        parts.append(_render_article(article))

    return "\n".join(parts)


def extract_version_count(html: bytes) -> int:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    for a_tag in soup.find_all("a", href=re.compile(r"arch=")):
        text = a_tag.get_text(strip=True)
        m = re.search(r"(\d+)\s+gearchiveerde versies", text)
        if m:
            return int(m.group(1))
    return 0


def extract_cn(html: bytes) -> str:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    plain_text = soup.find("div", class_="plain-text")
    if not plain_text:
        raise ValueError("Could not find plain-text div for CN extraction")
    for p in plain_text.find_all("p"):
        strong = p.find("strong")
        if strong and "ossiernummer" in strong.get_text():
            raw = p.get_text(strip=True)
            dossier = raw.split(":")[-1].strip()
            return dossier.replace("-", "").replace("/", "")
    raise ValueError("Could not find Dossiernummer in HTML")


def extract_version_dates(html: bytes) -> dict[int, date]:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")

    wijziging_div = None
    for div in soup.find_all("div", class_="box"):
        h2 = div.find("h2")
        if h2 and ("Wijziging" in h2.get_text() or "sw_roi" in str(h2.get("id", ""))):
            wijziging_div = div
            break

    if not wijziging_div:
        return {}

    content = str(wijziging_div)
    entries = re.split(r"_{10,}", content)

    version_dates: dict[int, date] = {}

    for entry in entries:
        archive_links = _ARCHIVE_HREF_PATTERN.findall(entry)
        if not archive_links:
            continue
        archive_version = int(archive_links[-1])

        vk_dates = _VAN_KRACHT_PATTERN.findall(entry)
        if not vk_dates:
            continue
        last_date_str = vk_dates[-1]
        day, month, year = last_date_str.split("-")
        vk_date = date(int(year), int(month), int(day))

        version_dates[archive_version + 1] = vk_date

    return version_dates


def extract_signatories(html: bytes) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    sign_div = soup.find("div", id="list-title-sw_sign")
    if not sign_div:
        return []

    lines = [
        line.strip()
        for line in sign_div.get_text(separator="\n").splitlines()
        if line.strip()
    ]

    signatories: list[tuple[str, str]] = []
    current_role: str | None = None

    for line in lines:
        minister_match = _MINISTER_PATTERN.search(line)
        if minister_match:
            current_role = minister_match.group(1)
            continue

        if current_role and line and line[0].isupper() and line.upper() not in _KING_NAMES:
            cleaned = line.rstrip(".")
            if cleaned and not cleaned.startswith(("Van ", "Met ", "Kondigen", "Gegeven", "Handtekening")):
                signatories.append((cleaned, current_role))
                current_role = None

    return signatories


def extract_parliamentary_ref(html: bytes) -> str | None:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    parl_div = soup.find("div", id="list-title-sw_t")
    if not parl_div:
        return None
    text = parl_div.get_text()
    m = _DOSSIER_REF_PATTERN.search(text)
    if m:
        return m.group(1)
    return None


def parse_law(html_nl: bytes, html_fr: bytes) -> Law:
    meta_nl = extract_metadata(html_nl, language="nl")
    meta_fr = extract_metadata(html_fr, language="fr")
    meta_nl.title_fr = meta_fr.title_fr

    blob_nl = extract_text_blob(html_nl)
    blob_fr = extract_text_blob(html_fr)

    tokens_nl = tokenize_text(blob_nl)
    tokens_fr = tokenize_text(blob_fr)

    sections_nl = build_ast(tokens_nl)
    sections_fr = build_ast(tokens_fr)

    _set_fr_fields(sections_fr)
    merged = _merge_sections(sections_nl, sections_fr)

    top_level_articles = [s for s in merged if isinstance(s, Article)]
    top_level_sections = [s for s in merged if isinstance(s, Section)]

    return Law(
        metadata=meta_nl,
        sections=top_level_sections,
        articles=top_level_articles,
    )

# Daily Sync Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a CLI tool that syncs Belgian consolidated legislation from Justel into a Git repository as bilingual Markdown files with YAML frontmatter, one commit per modified law.

**Architecture:** Four-stage pipeline (change detection → scraping → parsing → committing) driven by a CLI. The change detector polls Justel's "recently consolidated" page. The scraper fetches NL+FR HTML via ELI URLs. The parser converts legacy HTML to an AST then renders bilingual Markdown. The committer writes files and creates git commits in a separate data repo.

**Tech Stack:** Python 3.14, beautifulsoup4, httpx, gitpython, click, pyyaml, pytest. Mise for environment management. uv pip for package installation.

---

## File Map

| File | Responsibility |
|------|---------------|
| `mise.toml` | Python 3.14 runtime + auto-venv with uv pip |
| `pyproject.toml` | Package metadata, dependencies, `[project.scripts]` CLI entry point |
| `src/belgian_law/__init__.py` | Package init |
| `src/belgian_law/models.py` | Dataclasses: `LawMetadata`, `Amendment`, `Article`, `Section`, `Law` |
| `src/belgian_law/parser.py` | 4-phase HTML→AST→Markdown parser + bilingual merger |
| `src/belgian_law/scraper.py` | HTTP client: fetch consolidated HTML, rate limiting, encoding |
| `src/belgian_law/change_detector.py` | Parse "recently consolidated" page + ELI year listings |
| `src/belgian_law/committer.py` | Git operations: write files, create commits, manage state.json |
| `src/belgian_law/cli.py` | Click CLI: `sync`, `fetch`, `backfill` commands |
| `tests/fixtures/consolidated_law_nl.html` | Real Justel NL HTML (already saved) |
| `tests/fixtures/consolidated_law_fr.html` | Real Justel FR HTML (already saved) |
| `tests/fixtures/recently_consolidated.html` | Real "recently consolidated" page (already saved) |
| `tests/fixtures/year_listing_wet_2024.html` | Real ELI year listing page (already saved) |
| `tests/test_models.py` | Tests for dataclass construction and ELI type mapping |
| `tests/test_parser.py` | Tests for all 4 parser phases + bilingual merge |
| `tests/test_change_detector.py` | Tests for recently-consolidated + year-listing parsing |
| `tests/test_scraper.py` | Tests for URL construction, encoding, rate limiting |
| `tests/test_committer.py` | Tests for file path generation, commit creation, state management |
| `tests/test_cli.py` | Integration tests for CLI commands |

---

### Task 1: Project Scaffolding

**Files:**
- Create: `mise.toml`
- Create: `pyproject.toml`
- Create: `src/belgian_law/__init__.py`

- [ ] **Step 1: Create mise.toml**

```toml
[tools]
python = "3.14"

[env]
_.python.venv = { path = ".venv", create = true, uv = true }
```

- [ ] **Step 2: Create pyproject.toml**

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "belgian-law"
version = "0.1.0"
description = "Automated pipeline to mirror Belgian legislation into a Git repository"
requires-python = ">=3.14"
dependencies = [
    "beautifulsoup4>=4.12",
    "httpx>=0.27",
    "gitpython>=3.1",
    "click>=8.1",
    "pyyaml>=6.0",
    "lxml>=5.0",
]

[project.scripts]
belgian-law = "belgian_law.cli:cli"

[tool.hatch.build.targets.wheel]
packages = ["src/belgian_law"]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-httpx>=0.35",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 3: Create src/belgian_law/__init__.py**

```python
```

(Empty file — just marks the package.)

- [ ] **Step 4: Install dependencies**

Run: `mise install && mise exec -- uv pip install -e ".[dev]"`
Expected: All dependencies installed, `belgian-law` CLI entry point registered.

- [ ] **Step 5: Verify installation**

Run: `mise exec -- python -c "import belgian_law; print('ok')"`
Expected: `ok`

- [ ] **Step 6: Commit**

```bash
git add mise.toml pyproject.toml src/belgian_law/__init__.py
git commit -m "feat: scaffold project with mise, pyproject.toml, and package structure"
```

---

### Task 2: Data Models

**Files:**
- Create: `src/belgian_law/models.py`
- Create: `tests/test_models.py`

- [ ] **Step 1: Write tests for ELI type mapping and LawMetadata**

```python
# tests/test_models.py
from datetime import date

from belgian_law.models import (
    Amendment,
    Article,
    Law,
    LawMetadata,
    LawType,
    Section,
)


def test_law_type_nl_slug():
    assert LawType.WET.nl_slug == "wet"
    assert LawType.BESLUIT.nl_slug == "besluit"
    assert LawType.DECREET.nl_slug == "decreet"
    assert LawType.ORDONNANTIE.nl_slug == "ordonnantie"
    assert LawType.GRONDWET.nl_slug == "grondwet"


def test_law_type_fr_slug():
    assert LawType.WET.fr_slug == "loi"
    assert LawType.BESLUIT.fr_slug == "arrete"
    assert LawType.DECREET.fr_slug == "decret"
    assert LawType.ORDONNANTIE.fr_slug == "ordonnance"
    assert LawType.GRONDWET.fr_slug == "constitution"


def test_law_type_from_nl_slug():
    assert LawType.from_slug("wet") == LawType.WET
    assert LawType.from_slug("besluit") == LawType.BESLUIT


def test_law_type_from_fr_slug():
    assert LawType.from_slug("loi") == LawType.WET
    assert LawType.from_slug("arrete") == LawType.BESLUIT


def test_law_metadata_eli_urls():
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet betreffende het statuut van...",
        title_fr="25 AVRIL 2014. - Loi relative au statut et au...",
    )
    assert meta.eli_nl == "/eli/wet/2014/04/25/2014003194/justel"
    assert meta.eli_fr == "/eli/loi/2014/04/25/2014003194/justel"


def test_law_metadata_repo_path():
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet betreffende het statuut van...",
        title_fr="25 AVRIL 2014. - Loi relative au statut et au...",
    )
    assert meta.repo_path == "wet/2014/04-25/2014003194.md"


def test_amendment_from_title_attr():
    title = "<W 2021-07-11/08, art. 17, 027; Inwerkingtreding : 06-10-2022>"
    amendment = Amendment.from_title_attr(title)
    assert amendment.law_ref == "2021-07-11/08"
    assert amendment.law_type_prefix == "W"
    assert amendment.article == "17"
    assert amendment.version == "027"
    assert amendment.entry_into_force == date(2022, 10, 6)


def test_amendment_from_title_attr_fr():
    title = "<L 2021-07-11/08, art. 17, 027; En vigueur : 06-10-2022>"
    amendment = Amendment.from_title_attr(title)
    assert amendment.law_ref == "2021-07-11/08"
    assert amendment.law_type_prefix == "L"
    assert amendment.article == "17"
    assert amendment.version == "027"
    assert amendment.entry_into_force == date(2022, 10, 6)


def test_amendment_from_inserted():
    title = "<Ingevoegd bij W 2021-07-11/08, art. 22, 027; Inwerkingtreding : 06-10-2022>"
    amendment = Amendment.from_title_attr(title)
    assert amendment.law_ref == "2021-07-11/08"
    assert amendment.article == "22"


def test_article_construction():
    art = Article(
        number="14/1",
        text_nl="De Nationale Bank van België is bevoegd...",
        text_fr="La Banque nationale de Belgique est compétente...",
        amendments=[],
    )
    assert art.number == "14/1"


def test_section_with_children():
    section = Section(
        heading_nl="BOEK I. - TOEPASSINGSGEBIED",
        heading_fr="LIVRE Ier. - CHAMP D'APPLICATION",
        level=1,
        children=[],
        articles=[],
    )
    assert section.level == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'belgian_law.models'`

- [ ] **Step 3: Implement models**

```python
# src/belgian_law/models.py
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class LawType(Enum):
    WET = ("wet", "loi")
    BESLUIT = ("besluit", "arrete")
    DECREET = ("decreet", "decret")
    ORDONNANTIE = ("ordonnantie", "ordonnance")
    GRONDWET = ("grondwet", "constitution")

    def __init__(self, nl_slug: str, fr_slug: str):
        self.nl_slug = nl_slug
        self.fr_slug = fr_slug

    @classmethod
    def from_slug(cls, slug: str) -> LawType:
        for member in cls:
            if slug in (member.nl_slug, member.fr_slug):
                return member
        raise ValueError(f"Unknown law type slug: {slug}")


@dataclass
class Amendment:
    law_ref: str
    law_type_prefix: str
    article: str
    version: str
    entry_into_force: date

    _PATTERN = re.compile(
        r"<(?:Ingevoegd bij |Inséré par |Remplacé par |Vervangen bij )?"
        r"([A-Z]+)\s+"
        r"(\d{4}-\d{2}-\d{2}/\d+),\s*"
        r"art\.\s*(\d+\S*),\s*"
        r"(\d{3});\s*"
        r"(?:Inwerkingtreding|En vigueur)\s*:\s*"
        r"(\d{2}-\d{2}-\d{4})>"
    )

    @classmethod
    def from_title_attr(cls, title: str) -> Amendment:
        m = cls._PATTERN.search(title)
        if not m:
            raise ValueError(f"Cannot parse amendment from title: {title}")
        day, month, year = m.group(5).split("-")
        return cls(
            law_type_prefix=m.group(1),
            law_ref=m.group(2),
            article=m.group(3),
            version=m.group(4),
            entry_into_force=date(int(year), int(month), int(day)),
        )


@dataclass
class Article:
    number: str
    text_nl: str
    text_fr: str
    amendments: list[Amendment] = field(default_factory=list)


@dataclass
class Section:
    heading_nl: str
    heading_fr: str
    level: int
    children: list[Section] = field(default_factory=list)
    articles: list[Article] = field(default_factory=list)


@dataclass
class LawMetadata:
    numac: str
    law_type: LawType
    date_promulgation: date
    date_publication: date
    date_entry_into_force: date
    source: str
    dossier: str
    title_nl: str
    title_fr: str
    last_amended_by: Amendment | None = None

    @property
    def eli_nl(self) -> str:
        d = self.date_promulgation
        return f"/eli/{self.law_type.nl_slug}/{d.year}/{d.month:02d}/{d.day:02d}/{self.numac}/justel"

    @property
    def eli_fr(self) -> str:
        d = self.date_promulgation
        return f"/eli/{self.law_type.fr_slug}/{d.year}/{d.month:02d}/{d.day:02d}/{self.numac}/justel"

    @property
    def repo_path(self) -> str:
        d = self.date_promulgation
        return f"{self.law_type.nl_slug}/{d.year}/{d.month:02d}-{d.day:02d}/{self.numac}.md"


@dataclass
class Law:
    metadata: LawMetadata
    sections: list[Section] = field(default_factory=list)
    articles: list[Article] = field(default_factory=list)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_models.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/models.py tests/test_models.py
git commit -m "feat: add data models for law structure, ELI types, and amendments"
```

---

### Task 3: Parser — Phase 1 (Metadata Extraction)

**Files:**
- Create: `src/belgian_law/parser.py`
- Create: `tests/test_parser.py`
- Read: `tests/fixtures/consolidated_law_nl.html`, `tests/fixtures/consolidated_law_fr.html`

- [ ] **Step 1: Write test for metadata extraction from real NL fixture**

```python
# tests/test_parser.py
from datetime import date
from pathlib import Path

from belgian_law.models import LawType
from belgian_law.parser import extract_metadata

FIXTURES = Path(__file__).parent / "fixtures"


def test_extract_metadata_nl():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    meta = extract_metadata(html, language="nl")
    assert meta.numac == "2014003194"
    assert meta.law_type == LawType.WET
    assert meta.date_promulgation == date(2014, 4, 25)
    assert meta.source == "Financiën - Justitie"
    assert meta.dossier == "2014-04-25/08"
    assert "Wet" in meta.title_nl or "wet" in meta.title_nl


def test_extract_metadata_fr():
    html = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()
    meta = extract_metadata(html, language="fr")
    assert meta.numac == "2014003194"
    assert meta.law_type == LawType.WET
    assert "Loi" in meta.title_fr or "loi" in meta.title_fr
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_parser.py::test_extract_metadata_nl -v`
Expected: FAIL — `ImportError: cannot import name 'extract_metadata'`

- [ ] **Step 3: Implement metadata extraction**

Before implementing, read a sample of the NL fixture to see the exact metadata HTML:

Run: `mise exec -- python -c "from pathlib import Path; html=Path('tests/fixtures/consolidated_law_nl.html').read_text(encoding='iso-8859-1'); start=html.find('id=\"list-title-1\"'); print(html[start:start+2000])"`

Then implement:

```python
# src/belgian_law/parser.py
from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup, Tag

from belgian_law.models import LawMetadata, LawType

BASE_URL = "https://www.ejustice.just.fgov.be"

# Metadata label mappings per language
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


def _parse_date_text(text: str) -> date:
    """Parse dates like '7 mei 2014' or '7 mai 2014'."""
    text = text.strip().replace("\xa0", " ")
    parts = text.split()
    if len(parts) != 3:
        raise ValueError(f"Cannot parse date: {text}")
    day = int(parts[0])
    month_name = parts[1].lower()
    year = int(parts[2])
    months = {**_DUTCH_MONTHS, **_FRENCH_MONTHS}
    month = months.get(month_name)
    if month is None:
        raise ValueError(f"Unknown month: {month_name}")
    return date(year, month, day)


def _parse_promulgation_date(title_text: str) -> date:
    """Extract date from title like '25 APRIL 2014. - Wet betreffende...'"""
    m = re.match(r"(\d{1,2})\s+(\w+)\s+(\d{4})", title_text.strip())
    if not m:
        raise ValueError(f"Cannot parse promulgation date from title: {title_text}")
    day = int(m.group(1))
    month_name = m.group(2).lower()
    year = int(m.group(3))
    months = {**_DUTCH_MONTHS, **_FRENCH_MONTHS}
    month = months.get(month_name)
    if month is None:
        raise ValueError(f"Unknown month: {month_name}")
    return date(year, month, day)


def _detect_law_type_from_title(title_text: str) -> LawType:
    """Detect law type from title text like '25 APRIL 2014. - Wet betreffende...'"""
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


def extract_metadata(html: bytes, language: str) -> LawMetadata:
    """Extract metadata from a Justel consolidated law page.

    Args:
        html: Raw HTML bytes (ISO-8859-1 encoded).
        language: 'nl' or 'fr'.
    """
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
                label = strong.get_text(strip=True).rstrip(" :")
                value = p.get_text(strip=True).replace(strong.get_text(), "", 1).strip()
                meta_values[label] = value

    source = meta_values.get(labels["source"], "")
    pub_date_str = meta_values.get(labels["publication"], "")
    dossier = meta_values.get(labels["dossier"], "")
    eif_str = meta_values.get(labels["entry_into_force"], "")

    promulgation_date = _parse_promulgation_date(title_text)
    publication_date = _parse_date_text(pub_date_str) if pub_date_str else promulgation_date
    entry_into_force = _parse_date_text(eif_str) if eif_str else publication_date
    law_type = _detect_law_type_from_title(title_text)

    meta = LawMetadata(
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
    return meta
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_parser.py -v`
Expected: Both metadata tests PASS. (May require adjusting assertions based on actual fixture content — check the exact strings in the HTML.)

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/parser.py tests/test_parser.py
git commit -m "feat: implement parser phase 1 — metadata extraction from Justel HTML"
```

---

### Task 4: Parser — Phase 2 (Text Tokenization)

**Files:**
- Modify: `src/belgian_law/parser.py`
- Modify: `tests/test_parser.py`

- [ ] **Step 1: Write tests for text tokenization**

```python
# append to tests/test_parser.py
from belgian_law.parser import extract_text_blob, tokenize_text


def test_extract_text_blob_nl():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    blob = extract_text_blob(html)
    assert len(blob) > 1000
    assert "Art." in blob or "Artikel" in blob


def test_tokenize_identifies_headings():
    blob = (
        "<A NAME='LNK0001' HREF='#LNKR0001'>BOEK I.</A> - TOEPASSINGSGEBIED<BR>"
        "<A NAME='LNK0002' HREF='#LNKR0002'>TITEL I.</A> - Toepassingsgebied<BR>"
    )
    tokens = tokenize_text(blob)
    headings = [t for t in tokens if t["type"] == "heading"]
    assert len(headings) == 2
    assert "BOEK I." in headings[0]["text"]


def test_tokenize_identifies_articles():
    blob = (
        "<A NAME='Art.1'></A>Artikel <A HREF='#Art.2'> 1</A>. De wet is van toepassing.<BR>"
        "<A NAME='Art.2' HREF='#Art.1'>Art.</A> <A HREF='#Art.3'> 2</A>. Definities.<BR>"
    )
    tokens = tokenize_text(blob)
    articles = [t for t in tokens if t["type"] == "article"]
    assert len(articles) == 2
    assert articles[0]["number"] == "1"
    assert articles[1]["number"] == "2"


def test_tokenize_identifies_amendments():
    blob = (
        "[<sup><font color=red><a href=#t title='<W 2021-07-11/08, art. 17, 027; "
        "Inwerkingtreding : 06-10-2022>'><span style='color:red;'>5</span></a></font></sup>"
        " gewijzigde tekst"
        "]<sup><font color=red><a href=#t title='<W 2021-07-11/08, art. 17, 027; "
        "Inwerkingtreding : 06-10-2022>'><span style='color:red;'>5</span></a></font></sup><BR>"
    )
    tokens = tokenize_text(blob)
    assert any(t.get("amendments") for t in tokens)


def test_tokenize_real_fixture():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    blob = extract_text_blob(html)
    tokens = tokenize_text(blob)
    articles = [t for t in tokens if t["type"] == "article"]
    headings = [t for t in tokens if t["type"] == "heading"]
    assert len(articles) > 10
    assert len(headings) > 3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_parser.py::test_extract_text_blob_nl -v`
Expected: FAIL — `ImportError: cannot import name 'extract_text_blob'`

- [ ] **Step 3: Implement text blob extraction and tokenization**

```python
# Add to src/belgian_law/parser.py

_ARTICLE_PATTERN = re.compile(
    r"<A\s+NAME='Art\.([^']+)'[^>]*>.*?</A>"
    r"(?:\s*<A[^>]*>\s*(\S+)\s*</A>)?"
    r"\.\s*(.*)",
    re.IGNORECASE,
)

_HEADING_PATTERN = re.compile(
    r"<A\s+NAME='LNK(\d+)'[^>]*>(.*?)</A>\s*-?\s*(.*)",
    re.IGNORECASE,
)

_AMENDMENT_TITLE_PATTERN = re.compile(
    r"title='([^']*(?:Inwerkingtreding|En vigueur)[^']*)'"
)


def extract_text_blob(html: bytes) -> str:
    """Extract the raw text blob from div#list-title-3."""
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    text_div = soup.find("div", id="list-title-3")
    if not text_div:
        raise ValueError("Could not find text section (div#list-title-3)")
    h2 = text_div.find("h2")
    if h2:
        h2.decompose()
    return str(text_div)


def _extract_amendments_from_line(line: str) -> list[str]:
    """Extract amendment title attributes from a line of HTML."""
    return _AMENDMENT_TITLE_PATTERN.findall(line)


def tokenize_text(blob: str) -> list[dict]:
    """Split the text blob into typed tokens.

    Returns a list of dicts, each with:
      - type: "heading", "article", or "text"
      - text: the cleaned text content
      - number: (articles only) the article number
      - amendments: (if present) list of amendment title strings
      - anchor_id: (headings) the LNK anchor number
    """
    lines = re.split(r"<BR\s*/?>", blob, flags=re.IGNORECASE)
    tokens = []

    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue

        amendment_titles = _extract_amendments_from_line(line_stripped)

        heading_match = _HEADING_PATTERN.search(line_stripped)
        if heading_match:
            heading_text = re.sub(r"<[^>]+>", "", heading_match.group(2) + " - " + heading_match.group(3)).strip()
            heading_text = heading_text.rstrip(" -")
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
            # Clean the article number: remove trailing anchor artifacts
            art_number = re.sub(r"'.*", "", art_number)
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_parser.py -v`
Expected: All tokenization tests PASS. The real fixture test confirms we find >10 articles and >3 headings.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/parser.py tests/test_parser.py
git commit -m "feat: implement parser phase 2 — text blob tokenization"
```

---

### Task 5: Parser — Phase 3 (AST Construction) and Phase 4 (Markdown Rendering)

**Files:**
- Modify: `src/belgian_law/parser.py`
- Modify: `tests/test_parser.py`

- [ ] **Step 1: Write tests for AST building and Markdown rendering**

```python
# append to tests/test_parser.py
from belgian_law.models import Law
from belgian_law.parser import build_ast, render_markdown, parse_law


def test_build_ast_from_tokens():
    tokens = [
        {"type": "heading", "text": "BOEK I. - TOEPASSINGSGEBIED", "anchor_id": "0001", "amendments": []},
        {"type": "heading", "text": "TITEL I. - Toepassingsgebied", "anchor_id": "0002", "amendments": []},
        {"type": "article", "number": "1", "text": "De wet is van toepassing.", "amendments": []},
        {"type": "article", "number": "2", "text": "Definities.", "amendments": []},
        {"type": "heading", "text": "TITEL II. - Vergunning", "anchor_id": "0003", "amendments": []},
        {"type": "article", "number": "3", "text": "Vergunningsplicht.", "amendments": []},
    ]
    sections = build_ast(tokens)
    assert len(sections) == 1
    assert "BOEK I" in sections[0].heading_nl
    assert len(sections[0].children) == 2
    assert len(sections[0].children[0].articles) == 2


def test_render_markdown_simple():
    law = Law(
        metadata=LawMetadata(
            numac="2014003194",
            law_type=LawType.WET,
            date_promulgation=date(2014, 4, 25),
            date_publication=date(2014, 5, 7),
            date_entry_into_force=date(2014, 5, 7),
            source="Financiën - Justitie",
            dossier="2014-04-25/08",
            title_nl="25 APRIL 2014. - Wet test",
            title_fr="25 AVRIL 2014. - Loi test",
        ),
        sections=[],
        articles=[
            Article(number="1", text_nl="Tekst NL.", text_fr="Texte FR.", amendments=[]),
        ],
    )
    md = render_markdown(law)
    assert "---" in md
    assert 'numac: "2014003194"' in md
    assert "### Artikel 1 / Article 1" in md
    assert "**NL:**" in md
    assert "Tekst NL." in md
    assert "**FR:**" in md
    assert "Texte FR." in md


def test_parse_law_real_fixture():
    """End-to-end: parse real NL fixture into a Law, then render Markdown."""
    html_nl = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    html_fr = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()
    law = parse_law(html_nl, html_fr)
    assert law.metadata.numac == "2014003194"
    md = render_markdown(law)
    assert "---" in md
    assert "2014003194" in md
    assert "Artikel" in md or "Art." in md
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_parser.py::test_build_ast_from_tokens -v`
Expected: FAIL — `ImportError: cannot import name 'build_ast'`

- [ ] **Step 3: Implement AST building**

```python
# Add to src/belgian_law/parser.py
from belgian_law.models import Amendment, Article, Law, Section

_HEADING_HIERARCHY = {
    "BOEK": 1, "LIVRE": 1,
    "DEEL": 1, "PARTIE": 1,
    "TITEL": 2, "TITRE": 2,
    "HOOFDSTUK": 3, "CHAPITRE": 3,
    "AFDELING": 4, "SECTION": 4,
    "ONDERAFDELING": 5, "SOUS-SECTION": 5,
}


def _heading_level(text: str) -> int:
    """Determine heading level from the heading text."""
    first_word = text.split(".")[0].split(" ")[0].upper()
    return _HEADING_HIERARCHY.get(first_word, 6)


def build_ast(tokens: list[dict]) -> list[Section]:
    """Build a tree of Sections from flat tokens. Articles attach to their nearest parent section."""
    root_sections: list[Section] = []
    section_stack: list[Section] = []

    for token in tokens:
        if token["type"] == "heading":
            level = _heading_level(token["text"])
            section = Section(
                heading_nl=token["text"],
                heading_fr="",
                level=level,
            )
            while section_stack and section_stack[-1].level >= level:
                section_stack.pop()
            if section_stack:
                section_stack[-1].children.append(section)
            else:
                root_sections.append(section)
            section_stack.append(section)

        elif token["type"] == "article":
            amendments = []
            for title_str in token.get("amendments", []):
                try:
                    amendments.append(Amendment.from_title_attr(title_str))
                except ValueError:
                    pass
            article = Article(
                number=token["number"],
                text_nl=token["text"],
                text_fr="",
                amendments=amendments,
            )
            if section_stack:
                section_stack[-1].articles.append(article)

        elif token["type"] == "text" and section_stack:
            # Continuation text: append to the last article in current section
            if section_stack[-1].articles:
                section_stack[-1].articles[-1].text_nl += "\n" + token["text"]

    return root_sections
```

- [ ] **Step 4: Implement bilingual merge**

```python
# Add to src/belgian_law/parser.py

def _merge_sections(nl_sections: list[Section], fr_sections: list[Section]) -> list[Section]:
    """Merge NL and FR section trees by position. FR headings and article texts fill in the blanks."""
    merged = []
    for i, nl_sec in enumerate(nl_sections):
        fr_sec = fr_sections[i] if i < len(fr_sections) else None
        section = Section(
            heading_nl=nl_sec.heading_nl,
            heading_fr=fr_sec.heading_fr if fr_sec else "",
            level=nl_sec.level,
        )
        # Merge articles by position within section
        for j, nl_art in enumerate(nl_sec.articles):
            fr_art = fr_sec.articles[j] if fr_sec and j < len(fr_sec.articles) else None
            section.articles.append(Article(
                number=nl_art.number,
                text_nl=nl_art.text_nl,
                text_fr=fr_art.text_fr if fr_art else "",
                amendments=nl_art.amendments,
            ))
        # Recurse into children
        fr_children = fr_sec.children if fr_sec else []
        section.children = _merge_sections(nl_sec.children, fr_children)
        merged.append(section)
    return merged
```

- [ ] **Step 5: Implement Markdown rendering**

```python
# Add to src/belgian_law/parser.py
import yaml


def _render_frontmatter(meta: LawMetadata) -> str:
    """Render YAML frontmatter for the law."""
    data: dict = {
        "numac": meta.numac,
        "type": meta.law_type.nl_slug,
        "date_promulgation": meta.date_promulgation.isoformat(),
        "date_publication": meta.date_publication.isoformat(),
        "date_entry_into_force": meta.date_entry_into_force.isoformat(),
        "source": meta.source,
        "dossier": meta.dossier,
        "eli": {
            "nl": meta.eli_nl,
            "fr": meta.eli_fr,
        },
        "title": {
            "nl": meta.title_nl,
            "fr": meta.title_fr,
        },
    }
    if meta.last_amended_by:
        a = meta.last_amended_by
        data["last_amended_by"] = {
            "numac": a.law_ref,
            "article": a.article,
            "version": a.version,
            "entry_into_force": a.entry_into_force.isoformat(),
        }
    return "---\n" + yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False) + "---\n"


def _render_section(section: Section, depth: int = 1) -> str:
    """Recursively render a section and its children/articles."""
    lines = []
    prefix = "#" * depth
    heading = section.heading_nl
    if section.heading_fr:
        heading += " / " + section.heading_fr
    lines.append(f"{prefix} {heading}\n")

    for article in section.articles:
        lines.append(f"{'#' * (depth + 1)} Artikel {article.number} / Article {article.number}\n")
        if article.text_nl:
            lines.append("**NL:**")
            lines.append(article.text_nl + "\n")
        if article.text_fr:
            lines.append("**FR:**")
            lines.append(article.text_fr + "\n")
        if article.amendments:
            for i, a in enumerate(article.amendments, 1):
                lines.append(
                    f"[^{article.number}-{i}]: {a.law_type_prefix} {a.law_ref}, "
                    f"art. {a.article}, {a.version}; "
                    f"Inwerkingtreding: {a.entry_into_force.strftime('%d-%m-%Y')}\n"
                )

    for child in section.children:
        lines.append(_render_section(child, depth + 1))

    return "\n".join(lines)


def render_markdown(law: Law) -> str:
    """Render a Law as Markdown with YAML frontmatter."""
    parts = [_render_frontmatter(law.metadata)]

    for section in law.sections:
        parts.append(_render_section(section))

    # Top-level articles (not inside any section)
    for article in law.articles:
        parts.append(f"### Artikel {article.number} / Article {article.number}\n")
        if article.text_nl:
            parts.append("**NL:**")
            parts.append(article.text_nl + "\n")
        if article.text_fr:
            parts.append("**FR:**")
            parts.append(article.text_fr + "\n")

    return "\n".join(parts)
```

- [ ] **Step 6: Implement the top-level parse_law function**

```python
# Add to src/belgian_law/parser.py

def parse_law(html_nl: bytes, html_fr: bytes) -> Law:
    """Parse NL and FR HTML into a single bilingual Law object."""
    meta_nl = extract_metadata(html_nl, language="nl")
    meta_fr = extract_metadata(html_fr, language="fr")

    # Merge metadata
    meta_nl.title_fr = meta_fr.title_fr if meta_fr.title_fr else meta_fr.title_nl

    blob_nl = extract_text_blob(html_nl)
    blob_fr = extract_text_blob(html_fr)

    tokens_nl = tokenize_text(blob_nl)
    tokens_fr = tokenize_text(blob_fr)

    sections_nl = build_ast(tokens_nl)
    sections_fr = build_ast(tokens_fr)

    # FR AST: fill heading_fr and article text_fr
    def _set_fr_fields(sections: list[Section]) -> None:
        for s in sections:
            s.heading_fr = s.heading_nl
            s.heading_nl = ""
            for a in s.articles:
                a.text_fr = a.text_nl
                a.text_nl = ""
            _set_fr_fields(s.children)
    _set_fr_fields(sections_fr)

    merged_sections = _merge_sections(sections_nl, sections_fr)

    return Law(metadata=meta_nl, sections=merged_sections)
```

- [ ] **Step 7: Run all parser tests**

Run: `mise exec -- pytest tests/test_parser.py -v`
Expected: All tests PASS including the real fixture end-to-end test.

- [ ] **Step 8: Commit**

```bash
git add src/belgian_law/parser.py tests/test_parser.py
git commit -m "feat: implement parser phases 3-4 — AST construction, bilingual merge, and Markdown rendering"
```

---

### Task 6: Change Detector

**Files:**
- Create: `src/belgian_law/change_detector.py`
- Create: `tests/test_change_detector.py`
- Read: `tests/fixtures/recently_consolidated.html`, `tests/fixtures/year_listing_wet_2024.html`

- [ ] **Step 1: Write tests for recently-consolidated page parsing**

```python
# tests/test_change_detector.py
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
    # Use the second entry's date as cutoff — should exclude some
    cutoff = all_entries[1].update_date
    filtered = [e for e in all_entries if e.update_date >= cutoff]
    assert len(filtered) <= len(all_entries)


def test_parse_year_listing():
    html = FIXTURES.joinpath("year_listing_wet_2024.html").read_bytes()
    entries = parse_year_listing(html)
    assert len(entries) > 100
    assert all(e.numac for e in entries)
    # Verify NUMAC format: 10 digits
    for e in entries[:10]:
        assert len(e.numac) == 10, f"NUMAC {e.numac} is not 10 digits"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_change_detector.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement change detector**

First, inspect the recently_consolidated fixture to confirm the HTML structure:

Run: `mise exec -- python -c "from pathlib import Path; html=Path('tests/fixtures/recently_consolidated.html').read_text(encoding='iso-8859-1'); start=html.find('list-item--title'); print(html[max(0,start-200):start+500])"`

Then implement:

```python
# src/belgian_law/change_detector.py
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
    """Parse date from header like '27 maart 2026' (with possible &nbsp;)."""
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
    """Parse the Justel 'recently consolidated' page into entries."""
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

            # Extract NUMAC from the button or from the URL cn_search param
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
    """Parse an ELI year listing page (legacy HTML table) into entries."""
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    entries = []

    for row in soup.find_all("tr"):
        # Find links to ELI justel URLs to extract NUMAC
        links = row.find_all("a", href=re.compile(r"/eli/.*?/justel"))
        if not links:
            continue

        href = links[0].get("href", "")
        numac_match = re.search(r"/(\d{10})/justel", href)
        if not numac_match:
            continue
        numac = numac_match.group(1)

        # Get the title from the middle column (the wide one)
        tds = row.find_all("td")
        title = ""
        if len(tds) >= 2:
            title = tds[1].get_text(strip=True)
            # Clean up: remove "Gepubliceerd op :" and "Bron :" suffix
            title = re.split(r"Gepubliceerd op|Bron\s*:", title)[0].strip()

        entries.append(ConsolidatedEntry(
            numac=numac,
            title=title,
            update_date=date.today(),
        ))

    return entries
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_change_detector.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/change_detector.py tests/test_change_detector.py
git commit -m "feat: implement change detector — parse recently-consolidated and year-listing pages"
```

---

### Task 7: Scraper

**Files:**
- Create: `src/belgian_law/scraper.py`
- Create: `tests/test_scraper.py`

- [ ] **Step 1: Write tests for URL construction and scraper logic**

```python
# tests/test_scraper.py
import httpx
import pytest

from belgian_law.models import LawType
from belgian_law.scraper import (
    build_eli_url,
    build_recently_consolidated_url,
    build_year_listing_url,
    JustelScraper,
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_scraper.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement scraper**

```python
# src/belgian_law/scraper.py
from __future__ import annotations

import asyncio
import logging
import time

import httpx

from belgian_law.models import LawType

logger = logging.getLogger(__name__)

BASE_URL = "https://www.ejustice.just.fgov.be"


def build_eli_url(numac: str, law_type: LawType, promulgation_date: str, language: str) -> str:
    """Build an ELI URL for a consolidated law text.

    Args:
        numac: The 10-digit NUMAC identifier.
        law_type: The LawType enum member.
        promulgation_date: Date string in 'YYYY-MM-DD' format.
        language: 'nl' or 'fr'.
    """
    slug = law_type.nl_slug if language == "nl" else law_type.fr_slug
    year, month, day = promulgation_date.split("-")
    return f"{BASE_URL}/eli/{slug}/{year}/{month}/{day}/{numac}/justel"


def build_recently_consolidated_url(language: str = "nl") -> str:
    return f"{BASE_URL}/cgi_wet/summary.pl?language={language}&type=cons&sort=date_upd"


def build_year_listing_url(law_type: LawType, year: int, language: str = "nl") -> str:
    slug = law_type.nl_slug if language == "nl" else law_type.fr_slug
    return f"{BASE_URL}/eli/{slug}/{year}/"


class JustelScraper:
    """Rate-limited HTTP client for fetching pages from ejustice.just.fgov.be."""

    def __init__(self, rate_limit: float = 1.0):
        self._rate_limit = rate_limit
        self._last_request_time = 0.0
        self._client = httpx.Client(
            timeout=30.0,
            follow_redirects=True,
            headers={"User-Agent": "belgian-law-sync/0.1 (https://github.com/belgian-law)"},
        )

    def _wait_for_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < self._rate_limit:
            time.sleep(self._rate_limit - elapsed)

    def fetch(self, url: str) -> bytes:
        """Fetch a URL and return raw bytes. Handles rate limiting."""
        self._wait_for_rate_limit()
        logger.info("Fetching %s", url)
        response = self._client.get(url)
        self._last_request_time = time.monotonic()
        response.raise_for_status()
        return response.content

    def fetch_consolidated_law(self, numac: str, law_type: LawType, promulgation_date: str) -> tuple[bytes, bytes]:
        """Fetch both NL and FR versions of a consolidated law.

        Returns: (html_nl, html_fr) as raw bytes.
        """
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

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> JustelScraper:
        return self

    def __exit__(self, *args) -> None:
        self.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_scraper.py -v`
Expected: All URL construction tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/scraper.py tests/test_scraper.py
git commit -m "feat: implement scraper with ELI URL construction and rate-limited HTTP client"
```

---

### Task 8: Committer

**Files:**
- Create: `src/belgian_law/committer.py`
- Create: `tests/test_committer.py`

- [ ] **Step 1: Write tests for committer**

```python
# tests/test_committer.py
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from belgian_law.committer import (
    LawCommitter,
    build_commit_message,
    read_state,
    write_state,
)
from belgian_law.models import Amendment, LawMetadata, LawType


@pytest.fixture
def data_repo(tmp_path):
    """Create a temporary git repo to use as the data repo."""
    import git

    repo_path = tmp_path / "belgian-law-data"
    repo_path.mkdir()
    repo = git.Repo.init(repo_path)
    # Create initial commit so we have a branch
    (repo_path / "README.md").write_text("# Belgian Law Data\n")
    repo.index.add(["README.md"])
    repo.index.commit("Initial commit")
    return repo_path


def test_build_commit_message_update():
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet test",
        title_fr="25 AVRIL 2014. - Loi test",
        last_amended_by=Amendment(
            law_ref="2021-07-11/08",
            law_type_prefix="W",
            article="17",
            version="027",
            entry_into_force=date(2022, 10, 6),
        ),
    )
    msg = build_commit_message(meta, is_new=False)
    assert msg.startswith("Update ")
    assert "2014003194" in msg
    assert "W 2021-07-11/08" in msg
    assert "/eli/wet/" in msg
    assert "/eli/loi/" in msg


def test_build_commit_message_import():
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet test",
        title_fr="25 AVRIL 2014. - Loi test",
    )
    msg = build_commit_message(meta, is_new=True)
    assert msg.startswith("Import ")


def test_write_and_read_state(tmp_path):
    state_path = tmp_path / "state.json"
    now = datetime(2026, 3, 28, 18, 0, 0, tzinfo=timezone.utc)
    write_state(state_path, now)
    state = read_state(state_path)
    assert state["last_sync"] == "2026-03-28T18:00:00+00:00"
    assert state["schema_version"] == 1


def test_read_state_missing(tmp_path):
    state_path = tmp_path / "state.json"
    state = read_state(state_path)
    assert state["last_sync"] is None
    assert state["schema_version"] == 1


def test_committer_writes_file_and_commits(data_repo):
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet test",
        title_fr="25 AVRIL 2014. - Loi test",
    )
    content = "---\nnumac: '2014003194'\n---\n# Test Law\n"

    committer = LawCommitter(data_repo)
    committed = committer.commit_law(meta, content)
    assert committed is True
    assert (data_repo / "wet" / "2014" / "04-25" / "2014003194.md").exists()


def test_committer_skips_identical_content(data_repo):
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet test",
        title_fr="25 AVRIL 2014. - Loi test",
    )
    content = "---\nnumac: '2014003194'\n---\n# Test Law\n"

    committer = LawCommitter(data_repo)
    committer.commit_law(meta, content)
    committed_again = committer.commit_law(meta, content)
    assert committed_again is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_committer.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement committer**

```python
# src/belgian_law/committer.py
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import git

from belgian_law.models import LawMetadata

logger = logging.getLogger(__name__)

BASE_ELI = "https://www.ejustice.just.fgov.be"


def build_commit_message(meta: LawMetadata, is_new: bool) -> str:
    verb = "Import" if is_new else "Update"
    title = meta.title_nl or meta.title_fr

    lines = [f"{verb} {title}"]
    lines.append("")

    if meta.last_amended_by:
        a = meta.last_amended_by
        lines.append(f"Amended by: {a.law_type_prefix} {a.law_ref}, art. {a.article} (version {a.version})")
        lines.append(f"Entry into force: {a.entry_into_force.isoformat()}")
        lines.append("")

    lines.append(f"NUMAC: {meta.numac}")
    lines.append(f"ELI (NL): {BASE_ELI}{meta.eli_nl}")
    lines.append(f"ELI (FR): {BASE_ELI}{meta.eli_fr}")
    lines.append(f"Synced: {datetime.now(timezone.utc).isoformat()}")

    return "\n".join(lines)


def read_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    return {"last_sync": None, "schema_version": 1}


def write_state(path: Path, sync_time: datetime) -> None:
    state = {
        "last_sync": sync_time.isoformat(),
        "schema_version": 1,
    }
    path.write_text(json.dumps(state, indent=2) + "\n")


class LawCommitter:
    """Writes law files to the data repo and creates git commits."""

    def __init__(self, data_repo_path: Path):
        self._repo_path = Path(data_repo_path)
        self._repo = git.Repo(self._repo_path)

    def commit_law(self, meta: LawMetadata, content: str) -> bool:
        """Write a law file and commit it. Returns False if content is unchanged."""
        rel_path = meta.repo_path
        file_path = self._repo_path / rel_path
        is_new = not file_path.exists()

        if not is_new and file_path.read_text(encoding="utf-8") == content:
            logger.info("Skipping %s — content unchanged", meta.numac)
            return False

        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")

        self._repo.index.add([rel_path])
        msg = build_commit_message(meta, is_new=is_new)
        self._repo.index.commit(msg)
        logger.info("Committed %s (%s)", meta.numac, "new" if is_new else "updated")
        return True

    def update_state(self, sync_time: datetime) -> None:
        state_path = self._repo_path / "state.json"
        write_state(state_path, sync_time)
        self._repo.index.add(["state.json"])
        self._repo.index.commit(f"Update sync state: {sync_time.isoformat()}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_committer.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/committer.py tests/test_committer.py
git commit -m "feat: implement committer — file writing, git commits, and state management"
```

---

### Task 9: CLI

**Files:**
- Create: `src/belgian_law/cli.py`
- Create: `tests/test_cli.py`

- [ ] **Step 1: Write test for CLI commands**

```python
# tests/test_cli.py
from click.testing import CliRunner

from belgian_law.cli import cli


def test_cli_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "sync" in result.output
    assert "fetch" in result.output
    assert "backfill" in result.output


def test_sync_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["sync", "--help"])
    assert result.exit_code == 0
    assert "--since" in result.output
    assert "--data-repo" in result.output


def test_fetch_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["fetch", "--help"])
    assert result.exit_code == 0
    assert "NUMAC" in result.output.upper() or "numac" in result.output


def test_backfill_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["backfill", "--help"])
    assert result.exit_code == 0
    assert "--type" in result.output
    assert "--year" in result.output
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_cli.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement CLI**

```python
# src/belgian_law/cli.py
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timezone
from pathlib import Path

import click

from belgian_law.change_detector import parse_recently_consolidated, parse_year_listing
from belgian_law.committer import LawCommitter, read_state
from belgian_law.models import LawType
from belgian_law.parser import (
    _DUTCH_MONTHS,
    _FRENCH_MONTHS,
    _detect_law_type_from_title,
    parse_law,
    render_markdown,
)
from belgian_law.scraper import JustelScraper

logger = logging.getLogger(__name__)


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging.")
def cli(verbose: bool) -> None:
    """Belgian Law — mirror Belgian legislation into a Git repository."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(levelname)s: %(message)s")


@cli.command()
@click.option("--since", type=click.DateTime(formats=["%Y-%m-%d"]), default=None,
              help="Sync changes since this date (default: last sync date from state.json).")
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              default=Path("../belgian-law-data"), help="Path to the data repository.")
def sync(since: datetime | None, data_repo: Path) -> None:
    """Sync recently consolidated legislation from Justel."""
    committer = LawCommitter(data_repo)
    state = read_state(data_repo / "state.json")

    if since:
        since_date = since.date()
    elif state["last_sync"]:
        since_date = date.fromisoformat(state["last_sync"][:10])
    else:
        click.echo("No --since date and no previous sync state. Use --since or run backfill first.")
        raise SystemExit(1)

    click.echo(f"Syncing changes since {since_date}...")

    with JustelScraper() as scraper:
        html = scraper.fetch_recently_consolidated()
        entries = parse_recently_consolidated(html)
        new_entries = [e for e in entries if e.update_date >= since_date]

        click.echo(f"Found {len(new_entries)} updated laws.")

        for entry in new_entries:
            try:
                # Detect law type from title
                law_type = _detect_type_from_title(entry.title)
                prom_date = _extract_promulgation_date(entry.title)
                html_nl, html_fr = scraper.fetch_consolidated_law(entry.numac, law_type, prom_date)
                law = parse_law(html_nl, html_fr)
                md = render_markdown(law)
                committer.commit_law(law.metadata, md)
            except Exception:
                logger.exception("Failed to process %s: %s", entry.numac, entry.title)
                continue

    committer.update_state(datetime.now(timezone.utc))
    click.echo("Sync complete.")


@cli.command()
@click.argument("numac")
@click.option("--type", "law_type", type=click.Choice([t.nl_slug for t in LawType], case_sensitive=False),
              required=True, help="Law type (e.g., wet, besluit).")
@click.option("--date", "prom_date", required=True, help="Promulgation date (YYYY-MM-DD).")
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              default=Path("../belgian-law-data"), help="Path to the data repository.")
def fetch(numac: str, law_type: str, prom_date: str, data_repo: Path) -> None:
    """Fetch and parse a single law by NUMAC."""
    lt = LawType.from_slug(law_type)
    click.echo(f"Fetching {numac} ({lt.nl_slug})...")

    with JustelScraper() as scraper:
        html_nl, html_fr = scraper.fetch_consolidated_law(numac, lt, prom_date)

    law = parse_law(html_nl, html_fr)
    md = render_markdown(law)

    committer = LawCommitter(data_repo)
    committer.commit_law(law.metadata, md)
    click.echo(f"Done. File: {law.metadata.repo_path}")


@cli.command()
@click.option("--type", "law_type", type=click.Choice([t.nl_slug for t in LawType], case_sensitive=False),
              required=True, help="Law type to backfill.")
@click.option("--year", type=int, required=True, help="Year to backfill.")
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              default=Path("../belgian-law-data"), help="Path to the data repository.")
def backfill(law_type: str, year: int, data_repo: Path) -> None:
    """Backfill all laws of a given type for a year."""
    lt = LawType.from_slug(law_type)
    click.echo(f"Backfilling {lt.nl_slug} for {year}...")

    with JustelScraper() as scraper:
        html = scraper.fetch_year_listing(lt, year)
        entries = parse_year_listing(html)
        click.echo(f"Found {len(entries)} entries.")

        committer = LawCommitter(data_repo)
        for entry in entries:
            try:
                prom_date = _extract_promulgation_date(entry.title)
                html_nl, html_fr = scraper.fetch_consolidated_law(entry.numac, lt, prom_date)
                law = parse_law(html_nl, html_fr)
                md = render_markdown(law)
                committer.commit_law(law.metadata, md)
            except Exception:
                logger.exception("Failed to process %s: %s", entry.numac, entry.title)
                continue

    click.echo("Backfill complete.")


def _detect_type_from_title(title: str) -> LawType:
    """Best-effort law type detection from a title string."""
    try:
        return _detect_law_type_from_title(title)
    except ValueError:
        return LawType.WET


def _extract_promulgation_date(title: str) -> str:
    """Extract promulgation date from title like '25 april 2014. - Wet...'"""
    m = re.match(r"(\d{1,2})\s+(\w+)\s+(\d{4})", title.strip())
    if not m:
        raise ValueError(f"Cannot extract date from title: {title}")
    day = int(m.group(1))
    month_name = m.group(2).lower()
    months = {**_DUTCH_MONTHS, **_FRENCH_MONTHS}
    month = months.get(month_name)
    if month is None:
        raise ValueError(f"Unknown month: {month_name}")
    year = int(m.group(3))
    return f"{year}-{month:02d}-{day:02d}"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_cli.py -v`
Expected: All CLI help tests PASS.

- [ ] **Step 5: Verify CLI entry point works**

Run: `mise exec -- belgian-law --help`
Expected: Shows help with `sync`, `fetch`, `backfill` commands.

- [ ] **Step 6: Commit**

```bash
git add src/belgian_law/cli.py tests/test_cli.py
git commit -m "feat: implement CLI with sync, fetch, and backfill commands"
```

---

### Task 10: End-to-End Integration Test

**Files:**
- Create: `tests/test_integration.py`

- [ ] **Step 1: Write integration test that exercises the full pipeline with fixtures**

```python
# tests/test_integration.py
from datetime import date
from pathlib import Path

import git
import pytest

from belgian_law.committer import LawCommitter
from belgian_law.parser import parse_law, render_markdown

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def data_repo(tmp_path):
    repo_path = tmp_path / "belgian-law-data"
    repo_path.mkdir()
    repo = git.Repo.init(repo_path)
    (repo_path / "README.md").write_text("# Belgian Law Data\n")
    repo.index.add(["README.md"])
    repo.index.commit("Initial commit")
    return repo_path


def test_full_pipeline_with_real_fixtures(data_repo):
    """Parse real NL+FR HTML fixtures, render Markdown, commit to data repo."""
    html_nl = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    html_fr = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()

    law = parse_law(html_nl, html_fr)
    assert law.metadata.numac == "2014003194"
    assert law.metadata.law_type.nl_slug == "wet"
    assert law.metadata.title_nl
    assert law.metadata.title_fr

    md = render_markdown(law)
    assert "---" in md
    assert "2014003194" in md
    assert "/eli/wet/" in md
    assert "/eli/loi/" in md
    assert "**NL:**" in md
    assert "**FR:**" in md

    committer = LawCommitter(data_repo)
    committed = committer.commit_law(law.metadata, md)
    assert committed is True

    # Verify file exists at correct path
    expected_path = data_repo / "wet" / "2014" / "04-25" / "2014003194.md"
    assert expected_path.exists()

    # Verify git log has the commit
    repo = git.Repo(data_repo)
    commits = list(repo.iter_commits())
    assert len(commits) == 2
    assert "2014003194" in commits[0].message

    # Second commit with same content should be skipped
    committed_again = committer.commit_law(law.metadata, md)
    assert committed_again is False
    assert len(list(repo.iter_commits())) == 2
```

- [ ] **Step 2: Run integration test**

Run: `mise exec -- pytest tests/test_integration.py -v`
Expected: PASS — full pipeline works end-to-end with real HTML fixtures.

- [ ] **Step 3: Run all tests**

Run: `mise exec -- pytest -v`
Expected: All tests PASS.

- [ ] **Step 4: Commit**

```bash
git add tests/test_integration.py
git commit -m "feat: add end-to-end integration test with real Justel HTML fixtures"
```

---

### Task 11: Add Test Fixtures to Git and Final Cleanup

**Files:**
- Track: `tests/fixtures/*.html`
- Create: `.gitignore`

- [ ] **Step 1: Create .gitignore**

```
__pycache__/
*.pyc
.venv/
*.egg-info/
dist/
build/
.superpowers/
```

- [ ] **Step 2: Commit fixtures and .gitignore**

```bash
git add .gitignore tests/fixtures/
git commit -m "chore: add Justel HTML test fixtures and .gitignore"
```

- [ ] **Step 3: Run full test suite one final time**

Run: `mise exec -- pytest -v --tb=short`
Expected: All tests PASS. Zero failures.

- [ ] **Step 4: Verify CLI end-to-end (dry run)**

Run: `mise exec -- belgian-law --help`
Expected: Shows all three commands with proper help text.

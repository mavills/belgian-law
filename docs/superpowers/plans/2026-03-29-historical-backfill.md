# Historical Backfill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `discover` and `execute` CLI commands that reconstruct the complete legislative history of Belgian law as a chronological git commit history, with every amendment as a backdated commit.

**Architecture:** Two-phase pipeline. Phase 1 (discover) crawls Justel to build a sorted manifest of (law, version, date) tuples. Phase 2 (execute) walks the manifest chronologically, fetching each version's HTML, parsing to Markdown, and committing with backdated `GIT_AUTHOR_DATE`/`GIT_COMMITTER_DATE`. Progress tracking enables resumability for both phases.

**Tech Stack:** Python 3.14, beautifulsoup4, httpx, gitpython, click, pyyaml. Extends the existing `belgian-law` CLI.

---

## File Map

| File | Responsibility |
|------|---------------|
| `src/belgian_law/manifest.py` | NEW: ManifestEntry dataclass, JSONL I/O, progress tracking |
| `src/belgian_law/parser.py` | MODIFY: add extract_version_count, extract_cn, extract_version_dates |
| `src/belgian_law/scraper.py` | MODIFY: add fetch_archived_version, fetch_current_page_raw, build_archive_url |
| `src/belgian_law/committer.py` | MODIFY: add commit_date parameter to commit_law, build_versioned_commit_message |
| `src/belgian_law/cli.py` | MODIFY: add discover and execute commands |
| `tests/test_manifest.py` | NEW: tests for manifest I/O and progress tracking |
| `tests/test_parser_versions.py` | NEW: tests for version count, CN extraction, version-date parsing |
| `tests/test_scraper_archive.py` | NEW: tests for archive URL construction |
| `tests/test_committer_backdate.py` | NEW: tests for backdated commits |
| `tests/fixtures/archived_version_nl.html` | NEW: real archived version HTML fixture |
| `tests/fixtures/current_page_nl.html` | NEW: real current page HTML fixture (with version count) |

---

### Task 1: Manifest Module

**Files:**
- Create: `src/belgian_law/manifest.py`
- Create: `tests/test_manifest.py`

- [ ] **Step 1: Write tests for ManifestEntry and JSONL I/O**

```python
# tests/test_manifest.py
import json
from datetime import date
from pathlib import Path

from belgian_law.manifest import (
    ManifestEntry,
    append_entries,
    finalize_manifest,
    load_discovered_numacs,
    mark_progress,
    read_manifest,
    read_progress,
)


def test_manifest_entry_to_json():
    entry = ManifestEntry(
        date=date(2014, 5, 7),
        numac="2014003194",
        version=1,
        type="wet",
        cn="2014042508",
        title="25 APRIL 2014. - Wet test",
        total_versions=36,
        promulgation_date="2014-04-25",
    )
    line = entry.to_json()
    parsed = json.loads(line)
    assert parsed["numac"] == "2014003194"
    assert parsed["version"] == 1
    assert parsed["date"] == "2014-05-07"


def test_manifest_entry_from_json():
    line = '{"date": "2014-05-07", "numac": "2014003194", "version": 1, "type": "wet", "cn": "2014042508", "title": "test", "total_versions": 36, "promulgation_date": "2014-04-25"}'
    entry = ManifestEntry.from_json(line)
    assert entry.numac == "2014003194"
    assert entry.date == date(2014, 5, 7)
    assert entry.version == 1


def test_append_and_read_entries(tmp_path):
    path = tmp_path / "manifest.partial.jsonl"
    entries = [
        ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
    ]
    append_entries(entries, path)
    result = list(read_manifest(path))
    assert len(result) == 2
    assert result[0].version == 2


def test_finalize_manifest_sorts_by_date(tmp_path):
    partial = tmp_path / "manifest.partial.jsonl"
    output = tmp_path / "manifest.jsonl"
    entries = [
        ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(1804, 3, 21), numac="1804032150", version=0, type="wet", cn="1804032150", title="old", total_versions=0, promulgation_date="1804-03-21"),
    ]
    append_entries(entries, partial)
    finalize_manifest(partial, output)
    result = list(read_manifest(output))
    assert result[0].date == date(1804, 3, 21)
    assert result[1].date == date(2014, 5, 7)
    assert result[2].date == date(2014, 11, 4)


def test_finalize_manifest_stable_sort_same_date(tmp_path):
    partial = tmp_path / "manifest.partial.jsonl"
    output = tmp_path / "manifest.jsonl"
    entries = [
        ManifestEntry(date=date(2014, 5, 7), numac="2014009999", version=1, type="wet", cn="2014050799", title="b", total_versions=1, promulgation_date="2014-05-07"),
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="a", total_versions=36, promulgation_date="2014-04-25"),
    ]
    append_entries(entries, partial)
    finalize_manifest(partial, output)
    result = list(read_manifest(output))
    assert result[0].numac == "2014003194"
    assert result[1].numac == "2014009999"


def test_load_discovered_numacs(tmp_path):
    path = tmp_path / "manifest.partial.jsonl"
    entries = [
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(1804, 3, 21), numac="1804032150", version=0, type="wet", cn="1804032150", title="old", total_versions=0, promulgation_date="1804-03-21"),
    ]
    append_entries(entries, path)
    numacs = load_discovered_numacs(path)
    assert numacs == {"2014003194", "1804032150"}


def test_progress_tracking(tmp_path):
    path = tmp_path / "manifest.progress"
    entry1 = ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25")
    entry2 = ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25")

    assert read_progress(path) == set()
    mark_progress(path, entry1)
    assert read_progress(path) == {"2014003194:1"}
    mark_progress(path, entry2)
    assert read_progress(path) == {"2014003194:1", "2014003194:2"}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_manifest.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement manifest module**

```python
# src/belgian_law/manifest.py
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass
class ManifestEntry:
    date: date
    numac: str
    version: int
    type: str
    cn: str
    title: str
    total_versions: int
    promulgation_date: str

    def to_json(self) -> str:
        return json.dumps({
            "date": self.date.isoformat(),
            "numac": self.numac,
            "version": self.version,
            "type": self.type,
            "cn": self.cn,
            "title": self.title,
            "total_versions": self.total_versions,
            "promulgation_date": self.promulgation_date,
        })

    @classmethod
    def from_json(cls, line: str) -> ManifestEntry:
        data = json.loads(line)
        return cls(
            date=date.fromisoformat(data["date"]),
            numac=data["numac"],
            version=data["version"],
            type=data["type"],
            cn=data["cn"],
            title=data["title"],
            total_versions=data["total_versions"],
            promulgation_date=data["promulgation_date"],
        )

    @property
    def progress_key(self) -> str:
        return f"{self.numac}:{self.version}"


def append_entries(entries: list[ManifestEntry], path: Path) -> None:
    with open(path, "a", encoding="utf-8") as f:
        for entry in entries:
            f.write(entry.to_json() + "\n")


def finalize_manifest(partial_path: Path, output_path: Path) -> None:
    entries = list(read_manifest(partial_path))
    seen = set()
    deduped = []
    for entry in entries:
        key = entry.progress_key
        if key not in seen:
            seen.add(key)
            deduped.append(entry)
    deduped.sort(key=lambda e: (e.date, e.numac, e.version))
    with open(output_path, "w", encoding="utf-8") as f:
        for entry in deduped:
            f.write(entry.to_json() + "\n")


def read_manifest(path: Path) -> list[ManifestEntry]:
    entries = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(ManifestEntry.from_json(line))
    return entries


def load_discovered_numacs(path: Path) -> set[str]:
    if not path.exists():
        return set()
    numacs = set()
    for entry in read_manifest(path):
        numacs.add(entry.numac)
    return numacs


def read_progress(path: Path) -> set[str]:
    if not path.exists():
        return set()
    keys = set()
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                keys.add(line)
    return keys


def mark_progress(path: Path, entry: ManifestEntry) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.write(entry.progress_key + "\n")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_manifest.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/manifest.py tests/test_manifest.py
git commit -m "feat: add manifest module for historical backfill — JSONL I/O and progress tracking"
```

---

### Task 2: Download Archived Version Fixture

**Files:**
- Create: `tests/fixtures/archived_version_nl.html`
- Create: `tests/fixtures/current_page_with_versions_nl.html`

We need real HTML fixtures for the version-related parsing tests.

- [ ] **Step 1: Download archived version fixture**

Run:
```bash
mise exec -- python -c "
import httpx
client = httpx.Client(timeout=30, follow_redirects=True)

# Archived version 036 (highest) of the Banking Law — contains full Wijziging(en) section
url = 'https://www.ejustice.just.fgov.be/cgi_loi/article.pl?language=nl&arch=036&lg_txt=n&numac_search=2014003194&cn_search=2014042508&caller=eli&view_numac=2014003194nx2014042508nx2014042508nl'
resp = client.get(url)
open('tests/fixtures/archived_version_nl.html', 'wb').write(resp.content)
print(f'Archived version: {len(resp.content)} bytes')

# Current page (non-archived) — contains '36 gearchiveerde versies' link
url2 = 'https://www.ejustice.just.fgov.be/cgi_loi/article.pl?language=nl&lg_txt=n&numac_search=2014003194&cn_search=2014042508&caller=eli&view_numac=2014003194nx2014042508nx2014042508nl'
resp2 = client.get(url2)
open('tests/fixtures/current_page_with_versions_nl.html', 'wb').write(resp2.content)
print(f'Current page: {len(resp2.content)} bytes')

client.close()
"
```

Expected: Two files created, each ~500KB-2MB.

- [ ] **Step 2: Verify fixtures contain expected content**

Run:
```bash
mise exec -- python -c "
from pathlib import Path
# Verify archived version has Wijziging(en) section
html = Path('tests/fixtures/archived_version_nl.html').read_text(encoding='iso-8859-1')
assert 'sw_roi' in html or 'Wijziging' in html, 'Missing Wijziging section'
assert 'Van kracht tot' in html, 'Missing Van kracht tot entries'
print('Archived version OK')

# Verify current page has version count
html2 = Path('tests/fixtures/current_page_with_versions_nl.html').read_text(encoding='iso-8859-1')
assert 'gearchiveerde versies' in html2, 'Missing version count link'
assert 'Dossiernummer' in html2, 'Missing Dossiernummer'
print('Current page OK')
"
```

- [ ] **Step 3: Commit**

```bash
git add tests/fixtures/archived_version_nl.html tests/fixtures/current_page_with_versions_nl.html
git commit -m "feat: add archived version and current page HTML fixtures for version parsing tests"
```

---

### Task 3: Parser — Version Count and CN Extraction

**Files:**
- Modify: `src/belgian_law/parser.py`
- Create: `tests/test_parser_versions.py`

- [ ] **Step 1: Write tests**

```python
# tests/test_parser_versions.py
from pathlib import Path

from belgian_law.parser import extract_cn, extract_version_count

FIXTURES = Path(__file__).parent / "fixtures"


def test_extract_version_count():
    html = FIXTURES.joinpath("current_page_with_versions_nl.html").read_bytes()
    count = extract_version_count(html)
    assert count == 36


def test_extract_version_count_no_versions():
    # Minimal HTML with no archived versions link
    html = b"<html><body><div class='plain-text'><p>No versions</p></div></body></html>"
    count = extract_version_count(html)
    assert count == 0


def test_extract_cn():
    html = FIXTURES.joinpath("current_page_with_versions_nl.html").read_bytes()
    cn = extract_cn(html)
    assert cn == "2014042508"


def test_extract_cn_from_dossier_format():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    cn = extract_cn(html)
    assert cn == "2014042508"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_parser_versions.py -v`
Expected: FAIL — `ImportError`

- [ ] **Step 3: Implement extract_version_count and extract_cn**

Add to `src/belgian_law/parser.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_parser_versions.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/parser.py tests/test_parser_versions.py
git commit -m "feat: add extract_version_count and extract_cn to parser"
```

---

### Task 4: Parser — Version-to-Date Extraction

**Files:**
- Modify: `src/belgian_law/parser.py`
- Modify: `tests/test_parser_versions.py`

- [ ] **Step 1: Write tests**

```python
# append to tests/test_parser_versions.py
from datetime import date

from belgian_law.parser import extract_version_dates


def test_extract_version_dates():
    html = FIXTURES.joinpath("archived_version_nl.html").read_bytes()
    dates = extract_version_dates(html)
    # Banking Law has 36 archived versions; the Wijziging(en) section maps versions to dates
    assert len(dates) >= 30
    # Version keys should be integers
    assert all(isinstance(k, int) for k in dates)
    # All values should be date objects
    assert all(isinstance(v, date) for v in dates.values())
    # Version 1 should not be in the map (it uses publication date)
    # Versions 2+ should have dates
    assert 2 in dates or 3 in dates


def test_extract_version_dates_has_correct_mapping():
    html = FIXTURES.joinpath("archived_version_nl.html").read_bytes()
    dates = extract_version_dates(html)
    # The "Van kracht tot" of version N = entry-into-force of version N+1
    # So dates[N+1] should be the "Van kracht tot" date from version N's entry
    # Check that dates are chronologically ordered
    sorted_versions = sorted(dates.keys())
    for i in range(len(sorted_versions) - 1):
        v1, v2 = sorted_versions[i], sorted_versions[i + 1]
        assert dates[v1] <= dates[v2], f"Version {v1} date {dates[v1]} > version {v2} date {dates[v2]}"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_parser_versions.py::test_extract_version_dates -v`
Expected: FAIL — `ImportError`

- [ ] **Step 3: Implement extract_version_dates**

First, inspect the Wijziging(en) section to confirm the HTML structure:

Run: `mise exec -- python -c "
from pathlib import Path
from bs4 import BeautifulSoup
html = Path('tests/fixtures/archived_version_nl.html').read_bytes()
soup = BeautifulSoup(html, 'lxml', from_encoding='iso-8859-1')
div = soup.find('div', id='list-title-sw_roi')
if div:
    text = div.get_text()[:2000]
    print(text)
else:
    print('No sw_roi div found')
    # Try alternative: search for Wijziging text
    for div in soup.find_all('div', class_='box'):
        h2 = div.find('h2')
        if h2 and 'Wijziging' in h2.get_text():
            print(f'Found: {h2.get_text()}')
            print(str(div)[:2000])
            break
"`

Then implement. The key parsing logic:
- Find the Wijziging(en) section (div with h2 containing "Wijziging")
- Split entries by the `____` separator
- For each entry, find "Van kracht tot" dates and "Gearchiveerde versie nr. NNN" links
- The "Van kracht tot" date from an entry with "Gearchiveerde versie nr. N" is the entry-into-force date of version N+1

```python
_VAN_KRACHT_PATTERN = re.compile(r"Van kracht tot\s+(\d{2}-\d{2}-\d{4})")
_ARCHIVE_VERSION_PATTERN = re.compile(r"Gearchiveerde versie nr\.\s*(\d+)")
_ARCHIVE_HREF_PATTERN = re.compile(r"arch=(\d+)")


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

        # "Van kracht tot" of version N = entry-into-force of version N+1
        version_dates[archive_version + 1] = vk_date

    return version_dates
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_parser_versions.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/parser.py tests/test_parser_versions.py
git commit -m "feat: add extract_version_dates — parse Wijziging(en) section for version-to-date mapping"
```

---

### Task 5: Scraper — Archive URL Construction and Fetch Methods

**Files:**
- Modify: `src/belgian_law/scraper.py`
- Create: `tests/test_scraper_archive.py`

- [ ] **Step 1: Write tests**

```python
# tests/test_scraper_archive.py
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
    assert "arch=" not in url
    assert "numac_search=2014003194" in url
    assert "cn_search=2014042508" in url
    assert "view_numac=2014003194nx2014042508nx2014042508nl" in url
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_scraper_archive.py -v`
Expected: FAIL — `ImportError`

- [ ] **Step 3: Implement URL builders and fetch methods**

Add to `src/belgian_law/scraper.py`:

```python
_LG_TXT_MAP = {"nl": "n", "fr": "f", "de": "d"}


def build_archive_url(numac: str, cn: str, version: int, language: str) -> str:
    lg_txt = _LG_TXT_MAP[language]
    lang_suffix = language
    view_numac = f"{numac}nx{cn}nx{cn}{lang_suffix}"
    return (
        f"{BASE_URL}/cgi_loi/article.pl?"
        f"language={language}&arch={version:03d}&lg_txt={lg_txt}"
        f"&numac_search={numac}&cn_search={cn}"
        f"&caller=eli&view_numac={view_numac}"
    )


def build_current_page_url(numac: str, cn: str, language: str) -> str:
    lg_txt = _LG_TXT_MAP[language]
    lang_suffix = language
    view_numac = f"{numac}nx{cn}nx{cn}{lang_suffix}"
    return (
        f"{BASE_URL}/cgi_loi/article.pl?"
        f"language={language}&lg_txt={lg_txt}"
        f"&numac_search={numac}&cn_search={cn}"
        f"&caller=eli&view_numac={view_numac}"
    )
```

Add methods to `JustelScraper`:

```python
def fetch_archived_version(self, numac: str, cn: str, version: int, language: str) -> bytes:
    url = build_archive_url(numac, cn, version, language)
    return self.fetch(url)

def fetch_current_page_raw(self, numac: str, cn: str, language: str) -> bytes:
    url = build_current_page_url(numac, cn, language)
    return self.fetch(url)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_scraper_archive.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/scraper.py tests/test_scraper_archive.py
git commit -m "feat: add archive URL construction and fetch methods to scraper"
```

---

### Task 6: Committer — Backdated Commits and Versioned Commit Messages

**Files:**
- Modify: `src/belgian_law/committer.py`
- Create: `tests/test_committer_backdate.py`

- [ ] **Step 1: Write tests**

```python
# tests/test_committer_backdate.py
from datetime import date, datetime, timezone
from pathlib import Path

import git
import pytest

from belgian_law.committer import LawCommitter, build_versioned_commit_message
from belgian_law.models import LawMetadata, LawType


@pytest.fixture
def data_repo(tmp_path):
    repo_path = tmp_path / "belgian-law-data"
    repo_path.mkdir()
    repo = git.Repo.init(repo_path)
    (repo_path / "README.md").write_text("# Belgian Law Data\n")
    repo.index.add(["README.md"])
    repo.index.commit("Initial commit")
    return repo_path


def test_build_versioned_commit_message_import():
    meta = LawMetadata(
        numac="2014003194", law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25), date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7), source="Test", dossier="2014-04-25/08",
        title_nl="Wet test", title_fr="Loi test",
    )
    msg = build_versioned_commit_message(meta, version=1, total_versions=36)
    assert msg.startswith("Import ")
    assert "(v1/36)" in msg


def test_build_versioned_commit_message_update():
    meta = LawMetadata(
        numac="2014003194", law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25), date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7), source="Test", dossier="2014-04-25/08",
        title_nl="Wet test", title_fr="Loi test",
    )
    msg = build_versioned_commit_message(meta, version=5, total_versions=36)
    assert msg.startswith("Update ")
    assert "(v5/36)" in msg


def test_build_versioned_commit_message_unversioned():
    meta = LawMetadata(
        numac="1804032150", law_type=LawType.WET,
        date_promulgation=date(1804, 3, 21), date_publication=date(1804, 3, 21),
        date_entry_into_force=date(1804, 3, 21), source="Test", dossier="1804-03-21/00",
        title_nl="Burgerlijk Wetboek", title_fr="Code civil",
    )
    msg = build_versioned_commit_message(meta, version=0, total_versions=0)
    assert msg.startswith("Import ")
    assert "(v" not in msg


def test_commit_law_with_backdate(data_repo):
    meta = LawMetadata(
        numac="2014003194", law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25), date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7), source="Test", dossier="2014-04-25/08",
        title_nl="Wet test", title_fr="Loi test",
    )
    content = "---\nnumac: '2014003194'\n---\n# Test\n"
    committer = LawCommitter(data_repo)
    committed = committer.commit_law(meta, content, commit_date=date(2014, 5, 7))
    assert committed is True

    repo = git.Repo(data_repo)
    last_commit = repo.head.commit
    # GIT_AUTHOR_DATE should be set to 2014-05-07
    author_date = last_commit.authored_datetime
    assert author_date.year == 2014
    assert author_date.month == 5
    assert author_date.day == 7
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_committer_backdate.py -v`
Expected: FAIL — `ImportError: cannot import name 'build_versioned_commit_message'`

- [ ] **Step 3: Implement build_versioned_commit_message and modify commit_law**

Add to `src/belgian_law/committer.py`:

```python
from datetime import date as date_type

def build_versioned_commit_message(meta: LawMetadata, version: int, total_versions: int) -> str:
    is_new = version <= 1
    verb = "Import" if is_new else "Update"
    title = meta.title_nl or meta.title_fr

    version_suffix = ""
    if total_versions > 0:
        version_suffix = f" (v{version}/{total_versions})"

    lines = [f"{verb} {title}{version_suffix}"]
    lines.append("")
    lines.append(f"NUMAC: {meta.numac}")
    lines.append(f"ELI (NL): {BASE_ELI}{meta.eli_nl}")
    lines.append(f"ELI (FR): {BASE_ELI}{meta.eli_fr}")

    return "\n".join(lines)
```

Modify the existing `commit_law` method to accept an optional `commit_date`:

```python
def commit_law(self, meta: LawMetadata, content: str, commit_date: date_type | None = None) -> bool:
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

    if commit_date:
        date_str = f"{commit_date.isoformat()}T12:00:00+00:00"
        self._repo.index.commit(
            msg,
            author_date=date_str,
            commit_date=date_str,
        )
    else:
        self._repo.index.commit(msg)

    logger.info("Committed %s (%s)", meta.numac, "new" if is_new else "updated")
    return True
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_committer_backdate.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Run all existing tests to verify no regressions**

Run: `mise exec -- pytest -v`
Expected: All tests PASS (existing committer tests still work since commit_date defaults to None).

- [ ] **Step 6: Commit**

```bash
git add src/belgian_law/committer.py tests/test_committer_backdate.py
git commit -m "feat: add backdated commits and versioned commit messages to committer"
```

---

### Task 7: CLI — Discover Command

**Files:**
- Modify: `src/belgian_law/cli.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: Write test**

```python
# append to tests/test_cli.py

def test_discover_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["discover", "--help"])
    assert result.exit_code == 0
    assert "--output" in result.output
    assert "--type" in result.output or "all types" in result.output.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `mise exec -- pytest tests/test_cli.py::test_discover_help -v`
Expected: FAIL — `No such command 'discover'`

- [ ] **Step 3: Implement discover command**

Add imports to the top of `src/belgian_law/cli.py`:

```python
from belgian_law.manifest import ManifestEntry, append_entries, finalize_manifest, load_discovered_numacs
from belgian_law.parser import extract_cn, extract_metadata, extract_version_count, extract_version_dates
from belgian_law.scraper import build_archive_url
```

Add the `TYPE_YEAR_RANGES` constant and `discover` command:

```python
TYPE_YEAR_RANGES = {
    LawType.WET: (1836, 2025),
    LawType.BESLUIT: (1930, 2025),
    LawType.DECREET: (1972, 2025),
    LawType.ORDONNANTIE: (1990, 2025),
    LawType.GRONDWET: (1994, 1994),
}


@cli.command()
@click.option("--output", type=click.Path(path_type=Path), default=Path("manifest.jsonl"),
              help="Output path for the final sorted manifest.")
@click.option("--type", "law_types", type=click.Choice([t.nl_slug for t in LawType], case_sensitive=False),
              multiple=True, default=None, help="Law types to discover (default: all).")
def discover(output: Path, law_types: tuple[str, ...]) -> None:
    """Discover all laws and their versions, building a sorted manifest."""
    partial_path = output.with_suffix(".partial.jsonl")
    already_discovered = load_discovered_numacs(partial_path)

    if already_discovered:
        click.echo(f"Resuming — {len(already_discovered)} NUMACs already discovered.")

    types_to_process = [LawType.from_slug(t) for t in law_types] if law_types else list(TYPE_YEAR_RANGES.keys())

    with JustelScraper() as scraper:
        for law_type in types_to_process:
            start_year, end_year = TYPE_YEAR_RANGES[law_type]
            click.echo(f"Discovering {law_type.nl_slug} ({start_year}-{end_year})...")

            for year in range(start_year, end_year + 1):
                try:
                    html = scraper.fetch_year_listing(law_type, year)
                except Exception:
                    logger.exception("Failed to fetch year listing %s/%d", law_type.nl_slug, year)
                    continue

                entries = parse_year_listing(html)
                click.echo(f"  {law_type.nl_slug}/{year}: {len(entries)} laws")

                for entry in entries:
                    if entry.numac in already_discovered:
                        continue

                    try:
                        cn, version_count, pub_date, title = _discover_law_metadata(scraper, entry.numac, law_type)
                        version_dates = {}
                        if version_count > 0:
                            arch_html = scraper.fetch_archived_version(entry.numac, cn, version_count, "nl")
                            version_dates = extract_version_dates(arch_html)

                        manifest_entries = _build_manifest_entries(
                            entry.numac, law_type.nl_slug, cn, title, version_count, pub_date, version_dates,
                        )
                        append_entries(manifest_entries, partial_path)
                        already_discovered.add(entry.numac)

                    except Exception:
                        logger.exception("Failed to discover %s", entry.numac)
                        continue

    click.echo("Finalizing manifest...")
    finalize_manifest(partial_path, output)
    manifest_entries_final = list(read_manifest(output))
    click.echo(f"Manifest written: {len(manifest_entries_final)} entries → {output}")
```

Add the helper functions (still in cli.py):

```python
def _discover_law_metadata(scraper: JustelScraper, numac: str, law_type: LawType) -> tuple[str, int, str, str]:
    """Fetch current page and extract CN, version count, publication date, and title."""
    # First try fetching via ELI to get basic metadata
    html_nl = scraper.fetch(
        f"{scraper._client.base_url or 'https://www.ejustice.just.fgov.be'}"
        f"/cgi_loi/article.pl?language=nl&lg_txt=n&numac_search={numac}&caller=eli"
    )
    meta = extract_metadata(html_nl, language="nl")
    cn = extract_cn(html_nl)
    version_count = extract_version_count(html_nl)
    pub_date = meta.date_publication.isoformat()
    title = meta.title_nl
    return cn, version_count, pub_date, title


def _build_manifest_entries(
    numac: str, type_slug: str, cn: str, title: str,
    version_count: int, pub_date: str, version_dates: dict[int, date],
) -> list[ManifestEntry]:
    """Build manifest entries for a law and all its versions."""
    promulgation_date = pub_date  # Use publication date as promulgation approximation
    entries = []

    if version_count == 0:
        entries.append(ManifestEntry(
            date=date.fromisoformat(pub_date),
            numac=numac, version=0, type=type_slug, cn=cn,
            title=title, total_versions=0, promulgation_date=promulgation_date,
        ))
    else:
        # Version 1: original, use publication date
        entries.append(ManifestEntry(
            date=date.fromisoformat(pub_date),
            numac=numac, version=1, type=type_slug, cn=cn,
            title=title, total_versions=version_count, promulgation_date=promulgation_date,
        ))
        # Versions 2 through total_versions: use dates from version_dates map
        for v in range(2, version_count + 1):
            v_date = version_dates.get(v, date.fromisoformat(pub_date))
            entries.append(ManifestEntry(
                date=v_date,
                numac=numac, version=v, type=type_slug, cn=cn,
                title=title, total_versions=version_count, promulgation_date=promulgation_date,
            ))

    return entries
```

Also add the missing import for `read_manifest`:
```python
from belgian_law.manifest import ManifestEntry, append_entries, finalize_manifest, load_discovered_numacs, read_manifest
```

- [ ] **Step 4: Run test to verify it passes**

Run: `mise exec -- pytest tests/test_cli.py -v`
Expected: All CLI tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/cli.py tests/test_cli.py
git commit -m "feat: add discover CLI command for building historical backfill manifest"
```

---

### Task 8: CLI — Execute Command

**Files:**
- Modify: `src/belgian_law/cli.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: Write test**

```python
# append to tests/test_cli.py

def test_execute_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["execute", "--help"])
    assert result.exit_code == 0
    assert "--manifest" in result.output
    assert "--data-repo" in result.output
```

- [ ] **Step 2: Run test to verify it fails**

Run: `mise exec -- pytest tests/test_cli.py::test_execute_help -v`
Expected: FAIL — `No such command 'execute'`

- [ ] **Step 3: Implement execute command**

Add to `src/belgian_law/cli.py`:

```python
from belgian_law.manifest import ManifestEntry, append_entries, finalize_manifest, load_discovered_numacs, mark_progress, read_manifest, read_progress


@cli.command()
@click.option("--manifest", "manifest_path", type=click.Path(exists=True, path_type=Path),
              required=True, help="Path to the sorted manifest.jsonl.")
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              required=True, help="Path to the data repository.")
def execute(manifest_path: Path, data_repo: Path) -> None:
    """Execute the historical backfill from a manifest."""
    progress_path = manifest_path.with_suffix(".progress")
    completed = read_progress(progress_path)

    entries = read_manifest(manifest_path)
    remaining = [e for e in entries if e.progress_key not in completed]

    click.echo(f"Manifest: {len(entries)} total, {len(completed)} done, {len(remaining)} remaining.")

    committer = LawCommitter(data_repo)

    with JustelScraper() as scraper:
        for i, entry in enumerate(remaining):
            try:
                html_nl, html_fr = _fetch_version(scraper, entry)
                law = parse_law(html_nl, html_fr)
                md = render_markdown(law)

                msg = build_versioned_commit_message(law.metadata, entry.version, entry.total_versions)
                _commit_with_message(committer, law.metadata, md, msg, entry.date)

                mark_progress(progress_path, entry)

                if (i + 1) % 100 == 0:
                    click.echo(f"  Progress: {len(completed) + i + 1}/{len(entries)}")

            except Exception:
                logger.exception("Failed to process %s v%d", entry.numac, entry.version)
                continue

    click.echo("Execute complete.")


def _fetch_version(scraper: JustelScraper, entry: ManifestEntry) -> tuple[bytes, bytes]:
    """Fetch NL+FR HTML for a manifest entry."""
    if entry.version == 0 or entry.version == entry.total_versions:
        html_nl = scraper.fetch_current_page_raw(entry.numac, entry.cn, "nl")
        html_fr = scraper.fetch_current_page_raw(entry.numac, entry.cn, "fr")
    else:
        html_nl = scraper.fetch_archived_version(entry.numac, entry.cn, entry.version, "nl")
        html_fr = scraper.fetch_archived_version(entry.numac, entry.cn, entry.version, "fr")
    return html_nl, html_fr


def _commit_with_message(committer: LawCommitter, meta: LawMetadata, content: str, msg: str, commit_date: date) -> bool:
    """Write file and commit with a custom message and backdated date."""
    rel_path = meta.repo_path
    file_path = committer._repo_path / rel_path
    is_new = not file_path.exists()

    if not is_new and file_path.read_text(encoding="utf-8") == content:
        return False

    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")

    committer._repo.index.add([rel_path])
    date_str = f"{commit_date.isoformat()}T12:00:00+00:00"
    committer._repo.index.commit(msg, author_date=date_str, commit_date=date_str)
    return True
```

Add import for `build_versioned_commit_message`:
```python
from belgian_law.committer import LawCommitter, build_versioned_commit_message, read_state
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_cli.py -v`
Expected: All CLI tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/cli.py tests/test_cli.py
git commit -m "feat: add execute CLI command for streaming historical backfill with backdated commits"
```

---

### Task 9: Integration Test — Small-Scale Historical Backfill

**Files:**
- Create: `tests/test_historical_integration.py`

- [ ] **Step 1: Write integration test using fixtures**

This test simulates a small historical backfill using the existing fixtures, without network access.

```python
# tests/test_historical_integration.py
from datetime import date
from pathlib import Path

import git
import pytest

from belgian_law.committer import LawCommitter, build_versioned_commit_message
from belgian_law.manifest import ManifestEntry, append_entries, finalize_manifest, mark_progress, read_manifest, read_progress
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


def test_manifest_roundtrip(tmp_path):
    """Create manifest entries, finalize, read back sorted."""
    partial = tmp_path / "manifest.partial.jsonl"
    output = tmp_path / "manifest.jsonl"

    entries = [
        ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="Wet v2", total_versions=2, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="Wet v1", total_versions=2, promulgation_date="2014-04-25"),
    ]
    append_entries(entries, partial)
    finalize_manifest(partial, output)
    result = read_manifest(output)
    assert result[0].version == 1
    assert result[1].version == 2
    assert result[0].date < result[1].date


def test_backdated_commit_with_real_fixture(data_repo):
    """Parse real fixture, commit with a backdated date, verify git history."""
    html_nl = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    html_fr = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()

    law = parse_law(html_nl, html_fr)
    md = render_markdown(law)

    committer = LawCommitter(data_repo)
    committed = committer.commit_law(law.metadata, md, commit_date=date(2014, 5, 7))
    assert committed is True

    repo = git.Repo(data_repo)
    last_commit = repo.head.commit
    assert last_commit.authored_datetime.year == 2014
    assert last_commit.authored_datetime.month == 5
    assert "2014003194" in last_commit.message


def test_progress_tracking_resumability(tmp_path):
    """Verify that progress tracking enables resuming after a crash."""
    progress_path = tmp_path / "manifest.progress"
    entry1 = ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=2, promulgation_date="2014-04-25")
    entry2 = ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=2, promulgation_date="2014-04-25")

    mark_progress(progress_path, entry1)
    completed = read_progress(progress_path)

    remaining = [e for e in [entry1, entry2] if e.progress_key not in completed]
    assert len(remaining) == 1
    assert remaining[0].version == 2
```

- [ ] **Step 2: Run integration tests**

Run: `mise exec -- pytest tests/test_historical_integration.py -v`
Expected: All tests PASS.

- [ ] **Step 3: Run full test suite**

Run: `mise exec -- pytest -v`
Expected: All tests PASS — no regressions.

- [ ] **Step 4: Commit**

```bash
git add tests/test_historical_integration.py
git commit -m "feat: add historical backfill integration tests"
```

---

### Task 10: Final Verification

- [ ] **Step 1: Run full test suite**

Run: `mise exec -- pytest -v --tb=short`
Expected: All tests PASS.

- [ ] **Step 2: Verify CLI commands**

Run:
```bash
mise exec -- belgian-law --help
mise exec -- belgian-law discover --help
mise exec -- belgian-law execute --help
```

Expected: All commands show proper help text with the correct options.

- [ ] **Step 3: Commit any outstanding changes**

```bash
git status
# If any unstaged changes, stage and commit them
```

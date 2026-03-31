# Commit Attribution Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add legislative actor attribution to git commits — signing ministers as trailers and full parliamentary vote data as git notes.

**Architecture:** Two parts. Part 1 modifies the parser and committer to extract signatories and parliamentary references from Justel HTML and add them as commit trailers. Part 2 adds a new `enrich` CLI command that matches commits to vote records from zijwerkenvooru.be (parquet) and parlement.thundr.be (JSON), attaching structured data as git notes under `refs/notes/votes`.

**Tech Stack:** Python 3.14, beautifulsoup4, gitpython, pyarrow (new dependency for parquet). Extends the existing `belgian-law` CLI.

---

## File Map

| File | Responsibility |
|------|---------------|
| `src/belgian_law/parser.py` | MODIFY: add `extract_signatories`, `extract_parliamentary_ref` |
| `src/belgian_law/committer.py` | MODIFY: add trailers to `build_versioned_commit_message` |
| `src/belgian_law/cli.py` | MODIFY: pass signatories/dossier to commit, add `enrich` command |
| `src/belgian_law/enrichment.py` | NEW: vote data download, parsing, matching, git notes |
| `tests/test_parser_attribution.py` | NEW: tests for signatory and parliamentary ref extraction |
| `tests/test_committer_trailers.py` | NEW: tests for trailer formatting |
| `tests/test_enrichment.py` | NEW: tests for vote data loading and matching |

---

### Task 1: Parser — Extract Signatories

**Files:**
- Modify: `src/belgian_law/parser.py`
- Create: `tests/test_parser_attribution.py`

- [ ] **Step 1: Write tests for signatory extraction**

```python
# tests/test_parser_attribution.py
from pathlib import Path

from belgian_law.parser import extract_parliamentary_ref, extract_signatories

FIXTURES = Path(__file__).parent / "fixtures"


def test_extract_signatories_from_real_fixture():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    signatories = extract_signatories(html)
    assert len(signatories) >= 1
    names = [name for name, role in signatories]
    roles = [role for name, role in signatories]
    assert any("GEENS" in n for n in names)
    assert any("Financiën" in r or "Financien" in r for r in roles)


def test_extract_signatories_excludes_king():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    signatories = extract_signatories(html)
    names = [name for name, _ in signatories]
    assert "FILIP" not in names
    assert "ALBERT" not in names


def test_extract_signatories_no_section():
    html = b"<html><body><p>No signature section</p></body></html>"
    signatories = extract_signatories(html)
    assert signatories == []


def test_extract_signatories_from_synthetic():
    html = b"""<html><body>
    <div id="list-title-sw_sign" class="box">
    <h2>Handtekening</h2>
    <p class="plain-text">
    Gegeven te Brussel, 20 januari 2025.<BR>
    FILIP<BR>
    Van Koningswege :<BR>
    De Minister van Economie,<BR>
    P.-Y. DERMAGNE<BR>
    Met 's Lands zegel gezegeld :<BR>
    De Minister van Justitie,<BR>
    P. VAN TIGCHELT
    </p></div></body></html>"""
    signatories = extract_signatories(html)
    assert len(signatories) == 2
    assert signatories[0] == ("P.-Y. DERMAGNE", "Minister van Economie")
    assert signatories[1] == ("P. VAN TIGCHELT", "Minister van Justitie")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_parser_attribution.py -v`
Expected: FAIL — `ImportError`

- [ ] **Step 3: Implement extract_signatories**

Add to `src/belgian_law/parser.py`:

```python
_MINISTER_PATTERN = re.compile(
    r"(?:De|Het)\s+((?:Minister|Staatssecretaris)\s+(?:van|voor)\s+[^,]+),",
    re.IGNORECASE,
)

_KING_NAMES = {"FILIP", "PHILIPPE", "ALBERT", "BOUDEWIJN", "BAUDOUIN", "LEOPOLD"}


def extract_signatories(html: bytes) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml", from_encoding="iso-8859-1")
    sign_div = soup.find("div", id="list-title-sw_sign")
    if not sign_div:
        return []

    text = sign_div.get_text()
    lines = [line.strip() for line in re.split(r"\n|<br\s*/?>", text, flags=re.IGNORECASE) if line.strip()]

    signatories = []
    current_role = None

    for line in lines:
        minister_match = _MINISTER_PATTERN.search(line)
        if minister_match:
            current_role = minister_match.group(1)
            continue

        if current_role and line and line[0].isupper() and line.upper() not in _KING_NAMES:
            cleaned = line.rstrip(".")
            if cleaned and not cleaned.startswith(("Van ", "Met ", "Kondigen", "Gegeven")):
                signatories.append((cleaned, current_role))
                current_role = None

    return signatories
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_parser_attribution.py::test_extract_signatories_from_real_fixture tests/test_parser_attribution.py::test_extract_signatories_excludes_king tests/test_parser_attribution.py::test_extract_signatories_no_section tests/test_parser_attribution.py::test_extract_signatories_from_synthetic -v`
Expected: All PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/parser.py tests/test_parser_attribution.py
git commit -m "feat: add extract_signatories to parser — parse signing ministers from Handtekening section"
```

---

### Task 2: Parser — Extract Parliamentary Reference

**Files:**
- Modify: `src/belgian_law/parser.py`
- Modify: `tests/test_parser_attribution.py`

- [ ] **Step 1: Write tests**

```python
# append to tests/test_parser_attribution.py

def test_extract_parliamentary_ref_from_real_fixture():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    ref = extract_parliamentary_ref(html)
    assert ref is not None
    assert "53-3406" in ref


def test_extract_parliamentary_ref_no_section():
    html = b"<html><body><p>No parliamentary section</p></body></html>"
    ref = extract_parliamentary_ref(html)
    assert ref is None


def test_extract_parliamentary_ref_from_synthetic():
    html = b"""<html><body>
    <div id="list-title-sw_t" class="box">
    <h2>Parlementaire werkzaamheden</h2>
    <p class="plain-text">
    Kamer van volksvertegenwoordigers (www.dekamer.be) Stukken : 56-0302 Integraal Verslag : 16 januari 2025
    </p></div></body></html>"""
    ref = extract_parliamentary_ref(html)
    assert ref == "56-0302"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_parser_attribution.py::test_extract_parliamentary_ref_from_real_fixture -v`
Expected: FAIL — `ImportError`

- [ ] **Step 3: Implement extract_parliamentary_ref**

Add to `src/belgian_law/parser.py`:

```python
_DOSSIER_REF_PATTERN = re.compile(r"(?:Stukken?\s*:\s*)(\d{2}-\d{4})")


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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_parser_attribution.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/parser.py tests/test_parser_attribution.py
git commit -m "feat: add extract_parliamentary_ref to parser — parse dossier reference from parliamentary section"
```

---

### Task 3: Committer — Add Trailers to Versioned Commit Messages

**Files:**
- Modify: `src/belgian_law/committer.py`
- Create: `tests/test_committer_trailers.py`

- [ ] **Step 1: Write tests**

```python
# tests/test_committer_trailers.py
from datetime import date

from belgian_law.committer import build_versioned_commit_message
from belgian_law.models import LawMetadata, LawType


def _make_meta() -> LawMetadata:
    return LawMetadata(
        numac="2025003859", law_type=LawType.WET,
        date_promulgation=date(2025, 1, 20), date_publication=date(2025, 5, 30),
        date_entry_into_force=date(2026, 6, 1), source="Economie, KMO, Middenstand en Energie",
        dossier="2025-01-20/06",
        title_nl="20 JANUARI 2025. - Wet test", title_fr="20 JANVIER 2025. - Loi test",
    )


def test_versioned_message_with_signatories():
    meta = _make_meta()
    msg = build_versioned_commit_message(
        meta, version=1, total_versions=3,
        signatories=[("P.-Y. DERMAGNE", "Minister van Economie"), ("P. VAN TIGCHELT", "Minister van Justitie")],
        dossier="56-0302",
        source="Economie, KMO, Middenstand en Energie",
    )
    assert "Signed-off-by: P.-Y. DERMAGNE <Minister van Economie>" in msg
    assert "Signed-off-by: P. VAN TIGCHELT <Minister van Justitie>" in msg
    assert "Dossier: 56-0302" in msg
    assert "Source: Economie, KMO, Middenstand en Energie" in msg


def test_versioned_message_no_signatories():
    meta = _make_meta()
    msg = build_versioned_commit_message(
        meta, version=1, total_versions=0,
    )
    assert "Signed-off-by" not in msg
    assert "Dossier" not in msg


def test_versioned_message_with_dossier_no_signatories():
    meta = _make_meta()
    msg = build_versioned_commit_message(
        meta, version=2, total_versions=5,
        dossier="56-0302",
        source="Economie",
    )
    assert "Dossier: 56-0302" in msg
    assert "Source: Economie" in msg
    assert "Signed-off-by" not in msg
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_committer_trailers.py -v`
Expected: FAIL — `TypeError` (extra keyword arguments not accepted yet)

- [ ] **Step 3: Modify build_versioned_commit_message**

Replace the existing `build_versioned_commit_message` in `src/belgian_law/committer.py`:

```python
def build_versioned_commit_message(
    meta: LawMetadata,
    version: int,
    total_versions: int,
    signatories: list[tuple[str, str]] | None = None,
    dossier: str | None = None,
    source: str | None = None,
) -> str:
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

    if dossier:
        lines.append(f"Dossier: {dossier}")
    if source:
        lines.append(f"Source: {source}")
    if signatories:
        for name, role in signatories:
            lines.append(f"Signed-off-by: {name} <{role}>")

    return "\n".join(lines)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_committer_trailers.py tests/test_committer_backdate.py -v`
Expected: All PASS (new tests + existing backdate tests since signature is optional).

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/committer.py tests/test_committer_trailers.py
git commit -m "feat: add Dossier, Source, and Signed-off-by trailers to versioned commit messages"
```

---

### Task 4: CLI — Wire Signatories and Dossier into Execute

**Files:**
- Modify: `src/belgian_law/cli.py`

- [ ] **Step 1: Modify the execute command to extract and pass signatories**

In `src/belgian_law/cli.py`, update the `execute` command's loop body. The current code (around line 219) does:

```python
html_nl, html_fr = _fetch_version(scraper, entry)
law = parse_law(html_nl, html_fr)
md = render_markdown(law)

msg = build_versioned_commit_message(law.metadata, entry.version, entry.total_versions)
_commit_with_message(committer, law.metadata, md, msg, entry.date)
```

Change it to:

```python
html_nl, html_fr = _fetch_version(scraper, entry)
law = parse_law(html_nl, html_fr)
md = render_markdown(law)

signatories = extract_signatories(html_nl)
parl_ref = extract_parliamentary_ref(html_nl)

msg = build_versioned_commit_message(
    law.metadata, entry.version, entry.total_versions,
    signatories=signatories,
    dossier=parl_ref,
    source=law.metadata.source,
)
_commit_with_message(committer, law.metadata, md, msg, entry.date)
```

Add `extract_signatories` and `extract_parliamentary_ref` to the parser imports at the top of cli.py:

```python
from belgian_law.parser import (
    _ALL_MONTHS,
    _detect_law_type_from_title,
    extract_cn,
    extract_metadata,
    extract_parliamentary_ref,
    extract_signatories,
    extract_version_count,
    extract_version_dates,
    parse_law,
    render_markdown,
)
```

- [ ] **Step 2: Run all tests**

Run: `mise exec -- pytest -v`
Expected: All tests PASS.

- [ ] **Step 3: Test with the 2025 dataset**

Run:
```bash
rm -f manifest.progress
cd ../belgian-law-data && rm -rf .git wet && git init && echo "# Belgian Law Data" > README.md && git add . && git commit -m "Initial commit" && cd ../belgian-law
mise exec -- belgian-law execute --manifest manifest.jsonl --data-repo ../belgian-law-data --cache-dir .cache 2>&1 | tail -3
```

Then verify trailers:
```bash
cd ../belgian-law-data && git log --format="%b" -1 | grep -E "(Signed-off-by|Dossier|Source)"
```

Expected: commit trailers with minister names, dossier ref, and source ministry.

- [ ] **Step 4: Commit**

```bash
git add src/belgian_law/cli.py
git commit -m "feat: wire signatory and parliamentary ref extraction into execute command"
```

---

### Task 5: Enrichment Module — Vote Data Loading

**Files:**
- Create: `src/belgian_law/enrichment.py`
- Create: `tests/test_enrichment.py`
- Modify: `pyproject.toml` (add pyarrow dependency)

- [ ] **Step 1: Add pyarrow dependency**

Add `"pyarrow>=18.0"` to the `dependencies` list in `pyproject.toml`, then run:

```bash
mise exec -- uv pip install -e ".[dev]"
```

- [ ] **Step 2: Write tests for VoteRecord and vote data loading**

```python
# tests/test_enrichment.py
import json
from datetime import date
from pathlib import Path

from belgian_law.enrichment import VoteRecord, match_dossier_ref, parse_dossier_ref


def test_parse_dossier_ref():
    legislature, dossier_id = parse_dossier_ref("56-0302")
    assert legislature == 56
    assert dossier_id == "0302"


def test_parse_dossier_ref_53():
    legislature, dossier_id = parse_dossier_ref("53-3406")
    assert legislature == 53
    assert dossier_id == "3406"


def test_parse_dossier_ref_invalid():
    result = parse_dossier_ref("invalid")
    assert result is None


def test_vote_record_to_json():
    record = VoteRecord(
        dossier="56-0302",
        legislature=56,
        vote_date=date(2025, 1, 16),
        result={"ja": 87, "nee": 45, "onthoudingen": 2},
        parties={"N-VA": {"ja": 25, "nee": 0, "onthoudingen": 0}},
        members={"ja": ["Bracke Siegfried"], "nee": ["Kitir Meryame"], "onthoudingen": []},
        source="zijwerkenvooru.be",
    )
    j = record.to_json()
    parsed = json.loads(j)
    assert parsed["dossier"] == "56-0302"
    assert parsed["result"]["ja"] == 87
    assert parsed["parties"]["N-VA"]["ja"] == 25


def test_match_dossier_ref_found():
    vote_data = {
        "0302": VoteRecord(
            dossier="56-0302", legislature=56, vote_date=date(2025, 1, 16),
            result={"ja": 87, "nee": 45, "onthoudingen": 2},
            parties={}, members={"ja": [], "nee": [], "onthoudingen": []},
            source="test",
        )
    }
    result = match_dossier_ref("56-0302", {56: vote_data})
    assert result is not None
    assert result.dossier == "56-0302"


def test_match_dossier_ref_not_found():
    result = match_dossier_ref("56-9999", {56: {}})
    assert result is None


def test_match_dossier_ref_legislature_not_loaded():
    result = match_dossier_ref("50-0001", {56: {}})
    assert result is None
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `mise exec -- pytest tests/test_enrichment.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 4: Implement enrichment module**

```python
# src/belgian_law/enrichment.py
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

ZIJWERKENVOORU_URL = "https://zijwerkenvooru.be/data/votes.parquet"


@dataclass
class VoteRecord:
    dossier: str
    legislature: int
    vote_date: date
    result: dict
    parties: dict
    members: dict
    source: str

    def to_json(self) -> str:
        return json.dumps({
            "dossier": self.dossier,
            "legislature": self.legislature,
            "vote_date": self.vote_date.isoformat(),
            "result": self.result,
            "parties": self.parties,
            "members": self.members,
            "source": self.source,
        }, ensure_ascii=False)


_DOSSIER_PATTERN = re.compile(r"^(\d{2})-(\d{4})$")


def parse_dossier_ref(ref: str) -> tuple[int, str] | None:
    m = _DOSSIER_PATTERN.match(ref.strip())
    if not m:
        return None
    return int(m.group(1)), m.group(2)


def match_dossier_ref(ref: str, vote_data: dict[int, dict[str, VoteRecord]]) -> VoteRecord | None:
    parsed = parse_dossier_ref(ref)
    if not parsed:
        return None
    legislature, dossier_id = parsed
    legislature_data = vote_data.get(legislature)
    if not legislature_data:
        return None
    return legislature_data.get(dossier_id)


def download_votes_parquet(cache_dir: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / "votes.parquet"
    if path.exists():
        logger.info("Using cached votes.parquet")
        return path
    logger.info("Downloading votes.parquet from zijwerkenvooru.be...")
    resp = httpx.get(ZIJWERKENVOORU_URL, timeout=60, follow_redirects=True)
    resp.raise_for_status()
    path.write_bytes(resp.content)
    return path


def load_votes_parquet(path: Path) -> dict[int, dict[str, VoteRecord]]:
    import pyarrow.parquet as pq
    table = pq.read_table(path)
    df = table.to_pydict()
    result: dict[int, dict[str, VoteRecord]] = {}
    # Actual column mapping depends on the parquet schema — this will be adapted
    # during implementation based on the real schema
    logger.info("Loaded %d vote records from parquet", len(df.get("dossier", [])))
    return result


def fetch_thundr_votes(legislature: int, cache_dir: Path) -> dict[str, VoteRecord]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"thundr_leg{legislature}.json"
    if cache_path.exists():
        logger.info("Using cached thundr data for legislature %d", legislature)
        data = json.loads(cache_path.read_text())
    else:
        url = f"https://parlement.thundr.be/api/v1/legislatures/{legislature}/votes"
        logger.info("Fetching thundr.be votes for legislature %d...", legislature)
        resp = httpx.get(url, timeout=60, follow_redirects=True)
        resp.raise_for_status()
        data = resp.json()
        cache_path.write_text(json.dumps(data))
    result: dict[str, VoteRecord] = {}
    # Actual parsing depends on the thundr.be response schema — this will be
    # adapted during implementation based on the real response
    logger.info("Loaded %d vote records from thundr.be for legislature %d", len(result), legislature)
    return result
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_enrichment.py -v`
Expected: All tests PASS.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml src/belgian_law/enrichment.py tests/test_enrichment.py
git commit -m "feat: add enrichment module with VoteRecord, dossier matching, and data source helpers"
```

---

### Task 6: CLI — Enrich Command

**Files:**
- Modify: `src/belgian_law/cli.py`

- [ ] **Step 1: Write test**

```python
# append to tests/test_cli.py

def test_enrich_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["enrich", "--help"])
    assert result.exit_code == 0
    assert "--data-repo" in result.output
    assert "--cache-dir" in result.output
```

- [ ] **Step 2: Run test to verify it fails**

Run: `mise exec -- pytest tests/test_cli.py::test_enrich_help -v`
Expected: FAIL — `No such command 'enrich'`

- [ ] **Step 3: Implement enrich command**

Add imports at top of `src/belgian_law/cli.py`:

```python
from belgian_law.enrichment import (
    download_votes_parquet,
    fetch_thundr_votes,
    load_votes_parquet,
    match_dossier_ref,
)
```

Add the command:

```python
@cli.command()
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              required=True, help="Path to the data repository.")
@click.option("--cache-dir", type=click.Path(path_type=Path), default=Path(".cache"),
              help="Cache directory for vote data downloads.")
def enrich(data_repo: Path, cache_dir: Path) -> None:
    """Enrich commits with parliamentary vote data as git notes."""
    import git as gitmodule

    repo = gitmodule.Repo(data_repo)

    click.echo("Loading vote datasets...")
    vote_data: dict[int, dict] = {}

    try:
        parquet_path = download_votes_parquet(cache_dir)
        parquet_votes = load_votes_parquet(parquet_path)
        vote_data.update(parquet_votes)
        click.echo(f"  Legislature 56: loaded from zijwerkenvooru.be")
    except Exception:
        logger.exception("Failed to load zijwerkenvooru.be parquet")

    for leg in range(52, 56):
        try:
            thundr_votes = fetch_thundr_votes(leg, cache_dir)
            vote_data[leg] = thundr_votes
            click.echo(f"  Legislature {leg}: loaded from parlement.thundr.be")
        except Exception:
            logger.exception("Failed to load thundr.be data for legislature %d", leg)

    click.echo("Walking commits...")
    matched = 0
    skipped = 0

    for commit in repo.iter_commits():
        dossier_line = None
        for line in commit.message.split("\n"):
            if line.startswith("Dossier: "):
                dossier_line = line[len("Dossier: "):].strip()
                break

        if not dossier_line:
            skipped += 1
            continue

        vote = match_dossier_ref(dossier_line, vote_data)
        if not vote:
            skipped += 1
            continue

        try:
            repo.git.notes("--ref=votes", "add", "-f", "-m", vote.to_json(), commit.hexsha)
            matched += 1
        except Exception:
            logger.exception("Failed to add note for %s", commit.hexsha)

    click.echo(f"Enrichment complete: {matched} commits enriched, {skipped} skipped.")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `mise exec -- pytest tests/test_cli.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/belgian_law/cli.py tests/test_cli.py
git commit -m "feat: add enrich CLI command — attach parliamentary vote data as git notes"
```

---

### Task 7: Integration Test and Final Verification

**Files:**
- Create: `tests/test_attribution_integration.py`

- [ ] **Step 1: Write integration test for trailers**

```python
# tests/test_attribution_integration.py
from datetime import date
from pathlib import Path

import git
import pytest

from belgian_law.committer import LawCommitter, build_versioned_commit_message
from belgian_law.models import LawMetadata, LawType
from belgian_law.parser import extract_parliamentary_ref, extract_signatories, parse_law, render_markdown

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


def test_full_pipeline_with_attribution(data_repo):
    html_nl = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    html_fr = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()

    law = parse_law(html_nl, html_fr)
    md = render_markdown(law)

    signatories = extract_signatories(html_nl)
    parl_ref = extract_parliamentary_ref(html_nl)

    msg = build_versioned_commit_message(
        law.metadata, version=1, total_versions=36,
        signatories=signatories,
        dossier=parl_ref,
        source=law.metadata.source,
    )

    rel_path = law.metadata.repo_path
    file_path = data_repo / rel_path
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(md, encoding="utf-8")

    repo = git.Repo(data_repo)
    repo.index.add([rel_path])
    repo.index.commit(msg)

    last_commit = repo.head.commit
    assert "Signed-off-by:" in last_commit.message
    assert "GEENS" in last_commit.message or "TURTELBOOM" in last_commit.message
    assert "Dossier:" in last_commit.message
    assert "Source:" in last_commit.message
```

- [ ] **Step 2: Run integration test**

Run: `mise exec -- pytest tests/test_attribution_integration.py -v`
Expected: PASS.

- [ ] **Step 3: Run full test suite**

Run: `mise exec -- pytest -v`
Expected: All tests PASS.

- [ ] **Step 4: Commit**

```bash
git add tests/test_attribution_integration.py
git commit -m "feat: add attribution integration test — verify trailers in commit messages"
```

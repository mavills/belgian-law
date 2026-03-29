# Daily Sync Pipeline — Design Spec

Automated pipeline to mirror Belgian consolidated legislation from Justel into a
Git repository. Each legislative modification becomes a Git commit with full
traceability to the original source.

## Approach: Justel-First

Use Justel's "recently consolidated" page as the change feed. Scrape
consolidated texts directly. No NLP parsing of Staatsblad amendment instructions
— Justel already applies the patches.

Trade-off: D+1 delay (Justel updates the day after Staatsblad publication).
Acceptable for v1. Staatsblad metadata can be layered on later (Hybrid approach)
for richer commit messages and earlier change detection.

## Data Sources

All endpoints are under `https://www.ejustice.just.fgov.be/`.

| Purpose                             | Endpoint                                                 |
| ----------------------------------- | -------------------------------------------------------- |
| Recently consolidated (change feed) | `cgi_wet/summary.pl?language=nl&type=cons&sort=date_upd` |
| Consolidated text (NL)              | `eli/{nl_type}/{YYYY}/{MM}/{DD}/{NUMAC}/justel`          |
| Consolidated text (FR)              | `eli/{fr_type}/{YYYY}/{MM}/{DD}/{NUMAC}/justel`          |
| Year listing (backfill discovery)   | `eli/{type}/{YYYY}/`                                     |

ELI type slugs determine the response language:

| Dutch         | French         | Meaning                  |
| ------------- | -------------- | ------------------------ |
| `wet`         | `loi`          | Federal law              |
| `besluit`     | `arrete`       | Royal/ministerial decree |
| `decreet`     | `decret`       | Regional decree          |
| `ordonnantie` | `ordonnance`   | Brussels ordinance       |
| `grondwet`    | `constitution` | Constitution             |

No REST API, RSS, or structured data exists. All access is HTML scraping of
ISO-8859-1 encoded pages. Belgium only implements ELI Pillar 1 (URIs). Data is
CC0-licensed per data.gov.be.

### Identifiers

- **NUMAC**: 10-digit publication ID (first 4 digits = submission year).
  Globally unique. Used as filename.
- **ELI URI**: Stable deep link. Type slug determines language. Maps directly to
  file paths.
- **Dossier/CN number**: Based on promulgation date + sequence suffix (e.g.,
  `2014-04-25/08`). Used internally by Justel.

## Architecture

Four pipeline stages, each a standalone Python module:

### 1. Change Detector (`change_detector.py`)

Scrapes Justel's "recently consolidated" page. Extracts (NUMAC, update_date)
pairs. Filters against last sync date from `state.json`. Outputs a list of
NUMACs to fetch.

For backfill mode, uses ELI year listing endpoints (`/eli/{type}/{YYYY}/`) to
discover all NUMACs for a given type and year.

### 2. Scraper (`scraper.py`)

Fetches consolidated HTML for each NUMAC via ELI URLs — both NL and FR versions.
Handles ISO-8859-1 → UTF-8 encoding. Rate-limited at 1 request per second to be
polite to ejustice.just.fgov.be.

### 3. Parser (`parser.py`)

Transforms legacy Justel HTML into structured data, then renders bilingual
Markdown. Four phases:

**Phase 1 — Extract Sections**: Use BeautifulSoup to split the page by
`div#list-title-N` IDs. Extract metadata key-value pairs from section 1 (title,
source, publication date, NUMAC, dossier number, entry-into-force date). Extract
the raw text blob from section 3.

**Phase 2 — Tokenize Text Blob**: The entire law text lives on a single HTML
line with `<BR>` tags as line breaks and `&nbsp;` for indentation. Split on
`<BR>`, then classify each token by anchor patterns:

- `NAME='LNK*'` → structural heading (Book, Title, Chapter, Section)
- `NAME='Art.*'` → article start
- `[<sup>...<a title='<W ...>'>...</sup> ... ]<sup>` → amendment-annotated text

Amendment annotations in `title` attributes follow the pattern:
`<W YYYY-MM-DD/NN, art. X, VVV; Inwerkingtreding : DD-MM-YYYY>` — modifying law
reference, article, version number, entry-into-force date.

**Phase 3 — Build AST**: Assemble tokens into a dataclass tree:
`Law → Book → Title → Chapter → Article`. Each article holds its text content
and amendment references. Heading hierarchy is inferred from anchor nesting
patterns.

**Phase 4 — Render Markdown**: Walk the AST and emit Markdown. Headings become
`#`/`##`/`###`. Articles become `### Artikel N / Article N`. Amendment
annotations become footnotes `[^N]`.

**Bilingual merging**: The parser runs independently on NL and FR HTML,
producing two ASTs. The merger aligns them by article number
(language-independent) and interleaves into the bilingual format. If an article
exists in one language only (rare historical edge case), it's included with a
note.

### 4. Committer (`committer.py`)

Writes rendered Markdown files to the data repo at the correct path. Creates one
git commit per modified law. Skips commit if parsed content is identical to the
existing file (no empty/no-op commits).

## Repository Structure

### Operational Repo: `belgian-law/`

```
belgian-law/
├── CLAUDE.md
├── mise.toml
├── pyproject.toml
├── src/
│   └── belgian_law/
│       ├── __init__.py
│       ├── cli.py              # CLI entrypoint
│       ├── change_detector.py
│       ├── scraper.py
│       ├── parser.py
│       ├── committer.py
│       └── models.py           # Dataclasses for law structure
└── tests/
    ├── fixtures/               # Sample HTML pages from Justel
    ├── test_parser.py
    └── test_change_detector.py
```

### Data Repo: `belgian-law-data/`

```
belgian-law-data/
├── wet/                        # Federal laws
│   ├── 1804/
│   │   └── 03-21/
│   │       └── 1804032150.md
│   └── 2014/
│       └── 04-25/
│           └── 2014003194.md
├── besluit/                    # Royal/ministerial decrees
├── decreet/                    # Regional decrees
├── ordonnantie/                # Brussels ordinances
├── grondwet/                   # Constitution
└── state.json
```

### Path Convention

```
{type}/{promulgation_year}/{MM-DD}/{NUMAC}.md
```

Maps directly to ELI: `/eli/{type}/{YYYY}/{MM}/{DD}/{NUMAC}/justel`.

Top-level directories use Dutch ELI type slugs (`wet`, `besluit`, `decreet`,
`ordonnantie`, `grondwet`). Content is bilingual. NUMAC as filename prevents
collisions (multiple laws can share a promulgation date).

## File Format

Markdown with YAML frontmatter. Each file contains both NL and FR text of the
law.

```markdown
---
numac: "2014003194"
type: wet
date_promulgation: 2014-04-25
date_publication: 2014-05-07
date_entry_into_force: 2014-05-07
source: Finances - Justice
dossier: "2014-04-25/08"
eli:
  nl: /eli/wet/2014/04/25/2014003194/justel
  fr: /eli/loi/2014/04/25/2014003194/justel
title:
  nl: "25 APRIL 2014. - Wet betreffende het statuut van..."
  fr: "25 AVRIL 2014. - Loi relative au statut et au..."
last_amended_by:
  numac: "2021071108"
  article: 17
  version: "027"
  entry_into_force: 2022-10-06
---

# BOEK I. - TOEPASSINGSGEBIED / LIVRE Ier. - CHAMP D'APPLICATION

## TITEL I. - Toepassingsgebied / TITRE Ier. - Champ d'application

### Artikel 1 / Article 1er

**NL:** Deze wet is van toepassing op de ...

**FR:** La présente loi s'applique aux ...

### Artikel 2 / Article 2

**NL:** Voor de toepassing van deze wet wordt verstaan onder: [^1] 1° ...

**FR:** Pour l'application de la présente loi, on entend par: [^1] 1° ...

[^1]:
    Gewijzigd bij W 2021-07-11/08, art. 17, 027; Inwerkingtreding: 06-10-2022 /
    Modifié par L 2021-07-11/08, art. 17, 027; En vigueur: 06-10-2022
```

## Sync Workflow

1. Read `state.json` → get last sync date
2. Fetch Justel "recently consolidated" page → list of (NUMAC, update_date)
   pairs
3. Filter: only NUMACs updated since last sync date
4. For each NUMAC: fetch NL + FR HTML (rate-limited, 1 req/sec)
5. Parse both → build ASTs → merge → render bilingual Markdown
6. Write .md file to data repo → `git add` → `git commit` (one per law)
7. Update `state.json` with new sync date → `git push`

### State Management

```json
{
  "last_sync": "2026-03-28T18:00:00Z",
  "schema_version": 1
}
```

Minimal state — just the last sync timestamp. The data repo's git history is the
complete record of what's been synced. If `state.json` is lost, it can be
reconstructed from `git log`.

## Commit Message Format

```
Update Wet van 25 april 2014 betreffende het statuut van...

Amended by: W 2021-07-11/08, art. 17 (version 027)
Entry into force: 2022-10-06

NUMAC: 2014003194
ELI (NL): https://www.ejustice.just.fgov.be/eli/wet/2014/04/25/2014003194/justel
ELI (FR): https://www.ejustice.just.fgov.be/eli/loi/2014/04/25/2014003194/justel
Synced: 2026-03-28T18:00:00Z
```

For initial imports (backfill), the subject line uses `Import` instead of
`Update`.

## CLI Interface

```
belgian-law sync                              # Full pipeline: detect → scrape → parse → commit
belgian-law sync --since 2026-03-01           # Sync all changes since a specific date
belgian-law fetch 2014003194                  # Fetch and parse a single law by NUMAC
belgian-law backfill --type wet --year 2024   # Backfill all federal laws from 2024
```

## Edge Cases

| Case                         | Handling                                                                                     |
| ---------------------------- | -------------------------------------------------------------------------------------------- |
| New law (first time seen)    | Create file. Commit msg subject: `Import`.                                                   |
| Law repealed                 | Keep the file. Add `repealed: true` + date to frontmatter.                                   |
| Multiple amendments same day | Justel shows cumulative result. One commit with all changes.                                 |
| Parser failure               | Log error, skip law, continue sync. Don't block the whole run.                               |
| No changes detected          | Parsed content identical to existing file → skip commit.                                     |
| German translations          | v1: skip. Small subset of laws; flag for later.                                              |
| Historical laws (pre-1960s)  | May have only one authentic language. Include with note, leave other language section empty. |

## Libraries

| Library            | Purpose                             |
| ------------------ | ----------------------------------- |
| `beautifulsoup4`   | HTML parsing and section extraction |
| `httpx`            | Async HTTP client for scraping      |
| `gitpython`        | Git operations on data repo         |
| `click` or `typer` | CLI framework                       |
| `pyyaml`           | YAML frontmatter serialization      |

## Out of Scope (v1)

- Staatsblad metadata enrichment (Hybrid approach — future enhancement)
- German language support
- Akoma Ntoso XML export
- Web UI or search interface
- AWS Lambda deployment (CLI-first; deployment is a separate concern)
- ETAAMB RSS integration
- Archived/historical versions of laws (Justel supports these but v1 tracks only
  current consolidated state)

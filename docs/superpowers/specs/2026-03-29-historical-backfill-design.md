# Historical Backfill — Design Spec

Redesign the backfill pipeline to reconstruct the complete legislative history of Belgian law. Every amendment to every law becomes a separate git commit, dated to its entry-into-force date. The result is a git repository where `git log` reads as a chronological timeline of Belgian legislation.

## Approach: Two-Phase Streaming

**Phase 1 — Discover**: Crawl all ELI year listings and law pages to build a manifest of every (law, version, date) tuple. Lightweight: 2 requests per law regardless of version count.

**Phase 2 — Execute**: Walk the manifest in chronological order. For each entry: fetch HTML → parse → commit with backdated date → discard HTML. Track progress for resumability.

No intermediate HTML storage needed. The manifest is the checkpoint.

## Data Sources

Same base as v1 (`https://www.ejustice.just.fgov.be/`), plus archived version endpoints:

| Purpose | Endpoint |
|---------|----------|
| ELI year listing | `eli/{type}/{YYYY}/` |
| Current consolidated page | `cgi_loi/article.pl?language={lang}&lg_txt={l}&numac_search={NUMAC}&cn_search={CN}&caller=eli&view_numac={NUMAC}nx{CN}nx{CN}{lang}` |
| Archived version N | Same URL with `&arch={N:03d}` appended |

**Critical URL detail**: The `view_numac` parameter MUST use the full format `{NUMAC}nx{CN}nx{CN}{lang}` (e.g., `2014003194nx2014042508nx2014042508nl`). The short format returns an empty 12KB shell.

### Type ranges

| Type | Year range | Estimated laws |
|------|-----------|----------------|
| `wet` | 1836-2025 | ~25,000 |
| `besluit` | 1930-2025 | ~200,000 |
| `decreet` | 1972-2025 | ~10,000 |
| `ordonnantie` | 1990-2025 | ~1,700 |
| `grondwet` | 1994 | 2 |

## Phase 1: Discover

```
belgian-law discover --output manifest.jsonl
```

For each type and each year in its range:

1. Fetch the ELI year listing page → extract all NUMACs
2. For each NUMAC, fetch the current consolidated page → extract:
   - CN/dossier number (from "Dossiernummer: 2014-04-25/08" → `2014042508`)
   - Version count (from `"N gearchiveerde versies"` link text)
   - Title, promulgation date, publication date, source
3. If version count > 0: fetch the highest archived version (`arch={max:03d}`) → parse the Wijziging(en) section → extract the complete version-to-date mapping
4. Emit manifest entries

### Version-to-Date Extraction

The Wijziging(en) section on an archived version page contains entries with "Van kracht tot" (in force until) dates. The date mapping works by shifting: the "Van kracht tot" date of version N is the entry-into-force date of version N+1.

| Wijziging entry for version | "Van kracht tot" | Interpretation |
|---|---|---|
| 001 | 04-11-2014 | Version 002 entered into force 04-11-2014 |
| 002 | 01-01-2016 | Version 003 entered into force 01-01-2016 |
| 035 | 16-10-2025 | Version 036 entered into force 16-10-2025 |

- **Version 1**: date = publication date from metadata
- **Latest version (N = total_versions)**: date = "Van kracht tot" of version N-1
- **Laws with 0 versions**: single entry with publication date

Only ONE archived version page needs to be fetched per law (the highest), since it contains the complete Wijziging(en) history with all dates.

### Request budget

Discover phase: 2 requests per law (current page + highest archive) for laws with versions, 1 request for laws without. Plus ~500 requests for year listing pages. Estimated ~300k-400k requests total at 1 req/sec = ~4-5 days.

## Phase 2: Execute

```
belgian-law execute --manifest manifest.jsonl --data-repo ../belgian-law-data
```

Reads manifest line by line (already sorted chronologically). For each entry:

1. Fetch archived version HTML (NL + FR) using `arch={version:03d}` and full `view_numac` format
2. For version 0 or version = total_versions, fetch current consolidated page instead
3. Parse HTML → render bilingual Markdown
4. Write to `{type}/{year}/{MM-DD}/{NUMAC}.md` in the data repo
5. `git commit` with `GIT_AUTHOR_DATE` and `GIT_COMMITTER_DATE` set to the entry's date
6. Append `{NUMAC}:{version}` to `manifest.progress`
7. On restart, load progress file and skip completed entries

### Request budget

Execute phase: 2 requests per manifest entry (NL + FR). If average law has ~5 versions across ~240k laws, that's ~1.2M entries × 2 = ~2.4M requests at 1 req/sec = ~28 days. Many laws have 0-1 versions though, so realistic estimate is ~1M requests = ~12 days.

## Manifest Format

**manifest.jsonl** — one line per (law, version), sorted by date:

```jsonl
{"date": "1804-03-21", "numac": "1804032150", "version": 0, "type": "wet", "cn": "1804032150", "title": "21 MAART 1804. - Burgerlijk Wetboek...", "total_versions": 0, "promulgation_date": "1804-03-21"}
{"date": "2014-05-07", "numac": "2014003194", "version": 1, "type": "wet", "cn": "2014042508", "title": "25 APRIL 2014. - Wet op het statuut...", "total_versions": 36, "promulgation_date": "2014-04-25"}
{"date": "2014-11-04", "numac": "2014003194", "version": 2, "type": "wet", "cn": "2014042508", "title": "25 APRIL 2014. - Wet op het statuut...", "total_versions": 36, "promulgation_date": "2014-04-25"}
```

- `version: 0` = no archived versions, fetch current consolidated page
- `version: 1` = first archived version (original text)
- `version: N` where N = total_versions = latest, fetch current page

**manifest.progress** — one line per completed entry:

```
1804032150:0
2014003194:1
2014003194:2
```

## File Structure (Unchanged)

One file per law: `{type}/{year}/{MM-DD}/{NUMAC}.md`

Bilingual Markdown with YAML frontmatter, same format as v1. Each version overwrites the previous content of the same file — git diff captures the changes.

## Commit Format

```
Update Wet op het statuut van en het toezicht op kredietinstellingen (v2/36)

Amended by: W 2014-04-25/18, art. 5
Entry into force: 2014-11-04

NUMAC: 2014003194
ELI (NL): https://www.ejustice.just.fgov.be/eli/wet/2014/04/25/2014003194/justel
```

- Version 1 (or version 0): subject uses `Import` instead of `Update`
- `(vN/M)` suffix shows version progress
- `GIT_AUTHOR_DATE` and `GIT_COMMITTER_DATE` both set to the entry-into-force date

## Changes to Existing Code

### scraper.py — add methods

- `fetch_archived_version(numac, cn, version, language)` — builds URL with `arch={version:03d}` and full `view_numac={NUMAC}nx{CN}nx{CN}{lang}` format
- `fetch_current_page_raw(numac, cn, language)` — fetch current consolidated page using the full `view_numac` format (needed for CN-based URLs)

### parser.py — add functions

- `extract_version_count(html)` — parse "N gearchiveerde versies" from current page HTML
- `extract_cn(html)` — parse Dossiernummer from metadata, convert `2014-04-25/08` → `2014042508`
- `extract_version_dates(html)` — parse Wijziging(en) section from highest archived version, return `dict[int, date]` mapping version numbers to entry-into-force dates

### committer.py — modify

- `commit_law()` accepts optional `commit_date: date`. When provided, sets `GIT_AUTHOR_DATE` and `GIT_COMMITTER_DATE` environment variables on the git commit.

### cli.py — add commands

- `belgian-law discover --output manifest.jsonl` — runs discover phase
- `belgian-law execute --manifest manifest.jsonl --data-repo ../belgian-law-data` — runs execute phase

Existing `sync`, `fetch`, `backfill` commands remain unchanged for daily operations.

### New file: src/belgian_law/manifest.py

- `ManifestEntry` dataclass with fields: date, numac, version, type, cn, title, total_versions, promulgation_date
- `append_entries(entries, path)` — append JSONL entries to a partial manifest (for resumable discover)
- `finalize_manifest(partial_path, output_path)` — sort partial manifest by date, deduplicate, write final manifest
- `read_manifest(path)` — iterate JSONL lines yielding ManifestEntry
- `load_discovered_numacs(path)` — load set of NUMACs already in partial manifest (for discover resumability)
- `read_progress(path)` — load completed `{numac}:{version}` set (for execute resumability)
- `mark_progress(path, entry)` — append to progress file

## Edge Cases

| Case | Handling |
|------|----------|
| Archived version returns empty shell (12KB) | Detect by absence of `Art.` anchors. Log and skip. |
| Version dates are identical for two versions | Preserve order from Wijziging(en) section (lower version first). |
| Law has 0 archived versions | Single manifest entry with version=0, date=publication date. |
| Very old laws (pre-Justel, e.g., 1804) | May have incomplete archived versions. Fetch what exists, skip failures. |
| Constitution (many versions, base predates Justel) | Early archived versions may have partial text. Commit what's available. |
| Discover crashes mid-way | Writes entries to `manifest.partial.jsonl` as they're discovered. On restart, loads existing partial manifest to skip already-processed NUMACs. Final step sorts and writes `manifest.jsonl`. |
| Execute crashes mid-way | Resume from manifest.progress. Skip already-committed entries. |
| Same date, multiple laws modified | Stable sort: within same date, order by NUMAC then version number. |

## Out of Scope

- Staatsblad patch replay (NLP parsing of amendment instructions)
- German language support
- AWS Lambda deployment
- Daily sync modifications (existing `sync` command handles ongoing updates)

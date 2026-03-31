# Commit Attribution — Design Spec

Attribute git commits to the actual legislative actors: signing ministers in
commit trailers, and full parliamentary vote data in git notes. Two-part design:
minister trailers are added during the main pipeline, vote enrichment runs as a
separate post-processing step.

## Part 1: Minister Trailers (Main Pipeline)

Modify the existing `execute` command to extract signing ministers and
parliamentary references from Justel HTML, adding them as commit trailers.

### Data Source

The Justel consolidated page contains:

- **Handtekening section** (`div#list-title-sw_sign`): signing ministers with
  title and abbreviated name. Format: title line (`De Minister van Economie,`)
  followed by name line (`P.-Y. DERMAGNE`), separated by `<BR>` tags.
- **Parlementaire werkzaamheden** (`div#list-title-sw_t`): parliamentary dossier
  reference (e.g., `56-0302`).
- **Bron field**: source ministry/department name.

### Commit Message Format

```
Import Wet tot wijziging van de verzekeringen (v1/3)

NUMAC: 2025003859
ELI (NL): https://www.ejustice.just.fgov.be/eli/wet/2025/01/20/2025003859/justel
ELI (FR): https://www.ejustice.just.fgov.be/eli/loi/2025/01/20/2025003859/justel
Dossier: 56-0302
Source: Economie, KMO, Middenstand en Energie
Signed-off-by: P.-Y. DERMAGNE <Minister van Economie>
Signed-off-by: P. VAN TIGCHELT <Minister van Justitie>
```

### Code Changes

**parser.py — add functions:**

- `extract_signatories(html: bytes) -> list[tuple[str, str]]` — parse
  `div#list-title-sw_sign`, return list of `(name, role)` tuples. The signature
  block follows the pattern: role line (`De Minister van X,`) then name line
  (`P.-Y. DERMAGNE`), with the King (`FILIP`) always present but excluded from
  the signatory list.
- `extract_parliamentary_ref(html: bytes) -> str | None` — parse
  `div#list-title-sw_t` for dossier reference. Extract text matching pattern
  like `56-0302` or `Stukken : 56-0302`.

**committer.py — modify:**

- `build_versioned_commit_message` accepts optional
  `signatories: list[tuple[str, str]]`, `dossier: str | None`, and `source: str`
  parameters. Appends `Dossier:`, `Source:`, and `Signed-off-by:` trailers.

**cli.py — modify execute:**

- After parsing each law, extract signatories and parliamentary ref from the NL
  HTML. Pass to the commit message builder.

## Part 2: Vote Data Enrichment (`enrich` command)

A new CLI command that runs post-hoc on an existing data repo, matching commits
to parliamentary vote records and attaching structured data as git notes.

```bash
belgian-law enrich --data-repo ../belgian-law-data
```

### Data Sources

| Legislature | Years        | Source                            | Format        |
| ----------- | ------------ | --------------------------------- | ------------- |
| 56          | 2024-present | zijwerkenvooru.be `votes.parquet` | Parquet (CC0) |
| 52-55       | 2007-2024    | parlement.thundr.be API           | JSON          |

### Process

1. **Download vote datasets** — fetch parquet file from zijwerkenvooru.be, fetch
   JSON from thundr.be. Cache locally.
2. **Walk all commits** in the data repo. For each commit, extract the
   `Dossier:` trailer.
3. **Match to vote data** — parse legislature + dossier ID from the trailer,
   look up in the appropriate dataset.
4. **Attach git notes** — `git notes --ref=votes add -m '<json>' <sha>`.
5. **Push notes** — `git push origin refs/notes/votes`.

### Git Note JSON Structure

```json
{
  "dossier": "56-0302",
  "legislature": 56,
  "vote_date": "2025-01-16",
  "result": { "ja": 87, "nee": 45, "onthoudingen": 2 },
  "parties": {
    "N-VA": { "ja": 25, "nee": 0, "onthoudingen": 0 },
    "MR": { "ja": 20, "nee": 0, "onthoudingen": 0 },
    "PS": { "ja": 0, "nee": 18, "onthoudingen": 0 }
  },
  "members": {
    "ja": ["Bracke Siegfried", "De Roover Peter"],
    "nee": ["Kitir Meryame"],
    "onthoudingen": []
  },
  "source": "zijwerkenvooru.be"
}
```

Notes namespace: `refs/notes/votes`. Queried with `git log --notes=votes` or
`git notes --ref=votes show <sha>`.

### Coverage

- Laws passed by parliament (Wetten): will have vote data if the legislature is
  covered (52+, 2007+).
- Royal Decrees (Besluiten): no parliamentary vote — no vote note attached.
  Correct behavior.
- Laws without a parseable `Dossier:` trailer: skipped.
- Laws pre-2007: no vote data available from current sources.

### Matching Logic

The `Dossier:` trailer contains a reference like `56-0302`. This maps to:

- Legislature `56`, dossier `0302`
- For zijwerkenvooru.be parquet: match on dossier number column
- For thundr.be API: query by legislature + dossier ID

Some laws may have multiple votes (amendments voted separately). The enrichment
attaches one note per commit, containing the final passage vote for that
dossier.

### New Dependencies

- `pyarrow` — for reading parquet files from zijwerkenvooru.be

### Code Changes

**New file: `src/belgian_law/enrichment.py`**

- `download_votes_parquet(cache_dir: Path) -> Path` — download from
  zijwerkenvooru.be, cache locally, return path.
- `load_votes_parquet(path: Path) -> dict` — read parquet, index by dossier
  number. Returns `dict[str, VoteRecord]`.
- `fetch_thundr_votes(legislature: int, cache_dir: Path) -> dict` — fetch from
  thundr.be API, cache locally. Returns `dict[str, VoteRecord]`.
- `VoteRecord` dataclass with: dossier, legislature, vote_date, result, parties,
  members.
- `match_commit_to_vote(dossier_ref: str, vote_data: dict) -> VoteRecord | None`
  — parse `56-0302` and look up.

**cli.py — add command:**

- `belgian-law enrich --data-repo <path> --cache-dir <path>` — walks commits,
  extracts dossier trailers, matches to vote data, attaches git notes.

## Edge Cases

| Case                                 | Handling                                                                  |
| ------------------------------------ | ------------------------------------------------------------------------- |
| Law has no signature section         | No `Signed-off-by:` trailers. Source trailer still added.                 |
| Law has no parliamentary ref         | No `Dossier:` trailer. Vote enrichment skips it.                          |
| Royal Decree (no parliamentary vote) | Has signatories (proposing minister) but no vote note.                    |
| Vote data not found for dossier      | Skip — no note attached. Log a warning.                                   |
| Multiple votes for same dossier      | Use the final passage vote.                                               |
| Law pre-2007                         | No vote data source. Minister trailers still added.                       |
| Archived version (not current)       | Signatories extracted from that version's HTML. May differ from current.  |
| Enrichment run multiple times        | `git notes add --force` overwrites existing note for the SHA. Idempotent. |

## Out of Scope

- Senate vote data (no structured source exists)
- Pre-2007 parliamentary votes (would require custom PCRI scraper)
- Party affiliation of ministers (would require external mapping table)
- Individual MP party membership changes over time

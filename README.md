# Belgian Law as Code

Mirror the entire corpus of Belgian legislation into a Git repository, where
every amendment is a commit with full traceability to the original legislative
source.

## Why

Belgian law is published in the Belgisch Staatsblad (a daily gazette of
"patches") and consolidated in Justel (the current state of each law). Both are
hard to search, have no version history, and offer no structured data about who
changed what and when.

This project transforms legislation into a format that developers, journalists,
researchers, and citizens can actually work with:

- **`git log`** is a chronological timeline of Belgian legislation
- **`git log -- path/to/law.md`** shows every amendment to a specific law
- **`git diff`** shows exactly what changed in each amendment
- **`git blame`** shows which act is responsible for each line of current law
- **Commit trailers** identify the signing ministers and source ministry
- **Git notes** contain full parliamentary vote data (per-party breakdown,
  individual MP votes)

## What you can do with this

The data repo this pipeline generates enables programmatic analysis of Belgian
law that would be impossible or extremely tedious with the official sources:

- Which parties create, amend, or repeal which types of laws?
- How do individual MPs vote relative to their stated positions?
- What is the legislative output of a given government or coalition?
- How has a specific law evolved since its creation?
- Which ministers are most active in which policy domains?

A helicopter view over the law — much more visible and navigable than the
Staatsblad format or the Justel interface, which are hard to search for regular
people.

## How it works

A Python CLI (`belgian-law`) scrapes the Justel consolidated legislation
database, parses the legacy HTML into bilingual Markdown (NL + FR), and commits
each version to a separate Git data repository with backdated timestamps.

```
belgian-law discover   # Build a manifest of all laws and their versions
belgian-law execute    # Walk the manifest, fetch, parse, and commit chronologically
belgian-law sync       # Daily incremental sync of recent changes
belgian-law enrich     # Attach parliamentary vote data as git notes
```

### Data repo structure

```
belgian-law-data/
  wet/           # Federal laws (wet/loi)
    2014/
      04-25/
        2014003194.md    # One file per law, bilingual NL+FR
  besluit/       # Royal/ministerial decrees
  decreet/       # Regional decrees
  ordonnantie/   # Brussels ordinances
  grondwet/      # Constitution
```

Each law file is Markdown with YAML frontmatter:

```yaml
---
numac: "2014003194"
type: wet
date_promulgation: 2014-04-25
eli_nl: /eli/wet/2014/04/25/2014003194/justel
eli_fr: /eli/loi/2014/04/25/2014003194/justel
title_nl: "25 APRIL 2014. - Wet op het statuut van..."
title_fr: "25 AVRIL 2014. - Loi relative au statut..."
---

### Artikel 1 / Article 1

**NL:** De wet is van toepassing op...

**FR:** La présente loi s'applique aux...
```

### Commit messages with attribution

```
Import Wet op het statuut van en het toezicht op kredietinstellingen (v1/36)

NUMAC: 2014003194
ELI (NL): https://www.ejustice.just.fgov.be/eli/wet/2014/04/25/2014003194/justel
Dossier: 53-3406
Source: Financien - Justitie
Signed-off-by: K. GEENS <Minister van Financien>
Signed-off-by: Mevr. A. TURTELBOOM <Minister van Justitie>
```

## Law types covered

| Type        | NL                              | FR                       | Since |
| ----------- | ------------------------------- | ------------------------ | ----- |
| Wet         | Wet                             | Loi                      | 1836  |
| Besluit     | Koninklijk/Ministerieel Besluit | Arrete Royal/Ministeriel | 1930  |
| Decreet     | Decreet                         | Decret                   | 1972  |
| Ordonnantie | Ordonnantie                     | Ordonnance               | 1990  |
| Grondwet    | Grondwet                        | Constitution             | 1994  |

## Status

Not published yet. Currently testing the pipeline on 2025 federal laws.
Historical backfill (1836-present, all law types) is designed but not yet run
at scale. The data repo is generated locally.

## Data sources

| Source | What | Coverage |
|--------|------|----------|
| [Justel](https://www.ejustice.just.fgov.be) | Consolidated law text + archived versions | 1836-present |
| [parlement.thundr.be](https://parlement.thundr.be) | Parliamentary vote records (JSON API) | 2007-2024 |
| [zijwerkenvooru.be](https://zijwerkenvooru.be) | Parliamentary vote records (Parquet, CC0) | 2024-present |

## Setup

Requires [mise](https://mise.jdx.dev) for environment management.

```bash
git clone <this-repo> belgian-law
cd belgian-law
mise trust && mise install
uv pip install -e ".[dev]"

# Create the data repo
mkdir ../belgian-law-data && cd ../belgian-law-data
git init && echo "# Belgian Law Data" > README.md && git add . && git commit -m "Initial commit"
cd ../belgian-law

# Discover 2025 federal laws
belgian-law discover --output manifest.jsonl --type wet --start-year 2025 --end-year 2025

# Build the git history (with HTTP caching)
belgian-law execute --manifest manifest.jsonl --data-repo ../belgian-law-data --cache-dir .cache

# Enrich with parliamentary vote data
belgian-law enrich --data-repo ../belgian-law-data --cache-dir .cache
```

## Project structure

```
src/belgian_law/
  cli.py              # CLI commands (click)
  scraper.py          # Rate-limited HTTP client with disk caching
  parser.py           # Justel HTML -> structured law data
  models.py           # Law, Article, Section, Amendment dataclasses
  committer.py        # Git committer with backdated timestamps and trailers
  change_detector.py  # Recently consolidated & year listing parsers
  manifest.py         # JSONL manifest for historical backfill
  enrichment.py       # Parliamentary vote data loading and git notes
```

## License

The law text is sourced from ejustice.just.fgov.be (CC0 per data.gov.be).
Vote data from zijwerkenvooru.be is CC0. Pipeline code: MIT.

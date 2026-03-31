# belgian-law

An automated pipeline that mirrors Belgian legislation into a Git repository,
where every amendment becomes a commit dated to its entry into force. The
result: `git log` reads as a chronological timeline of Belgian law.

## How it works

The pipeline scrapes the official [Justel](https://www.ejustice.just.fgov.be)
consolidated legislation database and transforms bilingual (NL/FR) HTML into
structured Markdown files, committed to a separate
[data repository](https://github.com/stijnfrishert/belgian-law-data).

**Two modes of operation:**

- **Daily sync** — picks up recently consolidated laws and commits them to the
  data repo
- **Historical backfill** — discovers all laws across all types and years,
  builds a chronological manifest, then replays the full legislative history as
  backdated git commits

Each law is rendered as a Markdown file with YAML frontmatter (metadata, ELI
links, amendments) and bilingual article text, stored at
`{type}/{year}/{MM-DD}/{NUMAC}.md`.

## Law types covered

| Type        | NL                              | FR                       | Since |
| ----------- | ------------------------------- | ------------------------ | ----- |
| Wet         | Wet                             | Loi                      | 1836  |
| Besluit     | Koninklijk/Ministerieel Besluit | Arrêté Royal/Ministériel | 1930  |
| Decreet     | Decreet                         | Décret                   | 1972  |
| Ordonnantie | Ordonnantie                     | Ordonnance               | 1990  |
| Grondwet    | Grondwet                        | Constitution             | 1994  |

## Usage

```
belgian-law sync                          # sync recently consolidated laws
belgian-law fetch NUMAC --type wet --date 2024-01-15   # fetch a single law
belgian-law discover --output manifest.jsonl            # build historical manifest
belgian-law execute --manifest manifest.jsonl           # replay history as commits
```

## Setup

Requires Python 3.14. Uses [mise](https://mise.jdx.dev) for environment
management.

```bash
mise trust && mise install
uv pip install -e ".[dev]"
```

## Project structure

```
src/belgian_law/
├── cli.py              # CLI commands (click)
├── scraper.py          # HTTP client for ejustice.just.fgov.be
├── parser.py           # HTML → structured law data
├── models.py           # Law, Article, Section, Amendment
├── committer.py        # Git committer with backdated timestamps
├── change_detector.py  # Recently consolidated & year listing parsers
└── manifest.py         # JSONL manifest for historical backfill
```

## License

MIT

# Belgian Law — Project Instructions

## Vision

This project makes Belgian legislation transparent and accessible by mirroring
it into a Git repository. Git's version control primitives map naturally to
legislation: commits are amendments, diffs show what changed, log shows
history, blame shows who is responsible.

The git history is enriched with legislative metadata: signing ministers as
commit trailers, parliamentary vote data as git notes. This makes it possible
to programmatically answer questions like:
- Which parties create, amend, or repeal which laws?
- How do individual MPs vote relative to their stated positions?
- What is the legislative output of a given government?
- How has a specific law evolved over time?

The goal is a helicopter view over the law that is more navigable than the
Staatsblad (daily gazette format) or Justel (hard to search, no version
history). The data repo is the artifact; this repo is the pipeline that
builds it.

## Project Status

Not published. No live version. Currently testing the pipeline on 2025
federal laws (`wet`). The data repo is generated locally by the user.
Historical backfill (1836-present) is designed but not yet completed.

## VCS

- This repo (`belgian-law/`): use **jj** as normal (follows global CLAUDE.md).
- The data repo (`belgian-law-data/`): use **regular git** CLI directly.
  The data repo is managed programmatically by the pipeline via GitPython.

## Project Structure

- `belgian-law/` — this repo: operational pipeline code (scraper, parser, CLI)
- `belgian-law-data/` — separate Git repo: the actual law content (Markdown +
  structured files). Commits are backdated to legislation dates. Trailers
  identify signing ministers. Git notes contain parliamentary vote data.

## Python

- Python 3.14 via mise
- Use `uv pip` for package installation
- Virtual environment managed by mise.toml

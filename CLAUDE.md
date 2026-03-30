# Belgian Law — Project Instructions

## VCS

- This repo (`belgian-law/`): use **jj** as normal (follows global CLAUDE.md).
- The data repo (`belgian-law-data/`): use **regular git** CLI directly.
  The data repo is managed programmatically by the pipeline via GitPython.

## Project Structure

- `belgian-law/` — this repo: operational pipeline code (scraper, parser, CLI)
- `belgian-law-data/` — separate Git repo: the actual law content (Markdown + structured files)

## Python

- Python 3.14 via mise
- Use `uv pip` for package installation
- Virtual environment managed by mise.toml

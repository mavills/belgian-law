# Belgian Law — Project Instructions

## VCS

- This project uses **regular git**, NOT jj.
- Use `git` commands directly for all version control operations.
- This overrides the global CLAUDE.md instruction about jj.

## Project Structure

- `belgian-law/` — this repo: operational pipeline code (scraper, parser, CLI)
- `belgian-law-data/` — separate Git repo: the actual law content (Markdown + structured files)

## Python

- Python 3.14 via mise
- Use `uv pip` for package installation
- Virtual environment managed by mise.toml

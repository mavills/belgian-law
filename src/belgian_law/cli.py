from __future__ import annotations

import logging
import re
from datetime import date, datetime, timezone
from pathlib import Path

import click

from belgian_law.change_detector import parse_recently_consolidated, parse_year_listing
from belgian_law.committer import LawCommitter, read_state
from belgian_law.models import LawType
from belgian_law.parser import (
    _ALL_MONTHS,
    _detect_law_type_from_title,
    parse_law,
    render_markdown,
)
from belgian_law.scraper import JustelScraper

logger = logging.getLogger(__name__)


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging.")
def cli(verbose: bool) -> None:
    """Belgian Law — mirror Belgian legislation into a Git repository."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(levelname)s: %(message)s")


@cli.command()
@click.option("--since", type=click.DateTime(formats=["%Y-%m-%d"]), default=None,
              help="Sync changes since this date (default: last sync date from state.json).")
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              default=Path("../belgian-law-data"), help="Path to the data repository.")
def sync(since: datetime | None, data_repo: Path) -> None:
    """Sync recently consolidated legislation from Justel."""
    committer = LawCommitter(data_repo)
    state = read_state(data_repo / "state.json")

    if since:
        since_date = since.date()
    elif state["last_sync"]:
        since_date = date.fromisoformat(state["last_sync"][:10])
    else:
        click.echo("No --since date and no previous sync state. Use --since or run backfill first.")
        raise SystemExit(1)

    click.echo(f"Syncing changes since {since_date}...")

    with JustelScraper() as scraper:
        html = scraper.fetch_recently_consolidated()
        entries = parse_recently_consolidated(html)
        new_entries = [e for e in entries if e.update_date >= since_date]
        click.echo(f"Found {len(new_entries)} updated laws.")
        for entry in new_entries:
            try:
                law_type = _detect_type_from_title(entry.title)
                prom_date = _extract_promulgation_date(entry.title)
                html_nl, html_fr = scraper.fetch_consolidated_law(entry.numac, law_type, prom_date)
                law = parse_law(html_nl, html_fr)
                md = render_markdown(law)
                committer.commit_law(law.metadata, md)
            except Exception:
                logger.exception("Failed to process %s: %s", entry.numac, entry.title)
                continue

    committer.update_state(datetime.now(timezone.utc))
    click.echo("Sync complete.")


@cli.command()
@click.argument("numac")
@click.option("--type", "law_type", type=click.Choice([t.nl_slug for t in LawType], case_sensitive=False),
              required=True, help="Law type (e.g., wet, besluit).")
@click.option("--date", "prom_date", required=True, help="Promulgation date (YYYY-MM-DD).")
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              default=Path("../belgian-law-data"), help="Path to the data repository.")
def fetch(numac: str, law_type: str, prom_date: str, data_repo: Path) -> None:
    """Fetch and parse a single law by NUMAC."""
    lt = LawType.from_slug(law_type)
    click.echo(f"Fetching {numac} ({lt.nl_slug})...")
    with JustelScraper() as scraper:
        html_nl, html_fr = scraper.fetch_consolidated_law(numac, lt, prom_date)
    law = parse_law(html_nl, html_fr)
    md = render_markdown(law)
    committer = LawCommitter(data_repo)
    committer.commit_law(law.metadata, md)
    click.echo(f"Done. File: {law.metadata.repo_path}")


@cli.command()
@click.option("--type", "law_type", type=click.Choice([t.nl_slug for t in LawType], case_sensitive=False),
              required=True, help="Law type to backfill.")
@click.option("--year", type=int, required=True, help="Year to backfill.")
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              default=Path("../belgian-law-data"), help="Path to the data repository.")
def backfill(law_type: str, year: int, data_repo: Path) -> None:
    """Backfill all laws of a given type for a year."""
    lt = LawType.from_slug(law_type)
    click.echo(f"Backfilling {lt.nl_slug} for {year}...")
    with JustelScraper() as scraper:
        html = scraper.fetch_year_listing(lt, year)
        entries = parse_year_listing(html)
        click.echo(f"Found {len(entries)} entries.")
        committer = LawCommitter(data_repo)
        for entry in entries:
            try:
                prom_date = _extract_promulgation_date(entry.title)
                html_nl, html_fr = scraper.fetch_consolidated_law(entry.numac, lt, prom_date)
                law = parse_law(html_nl, html_fr)
                md = render_markdown(law)
                committer.commit_law(law.metadata, md)
            except Exception:
                logger.exception("Failed to process %s: %s", entry.numac, entry.title)
                continue
    click.echo("Backfill complete.")


def _detect_type_from_title(title: str) -> LawType:
    try:
        return _detect_law_type_from_title(title)
    except ValueError:
        return LawType.WET


def _extract_promulgation_date(title: str) -> str:
    m = re.match(r"(\d{1,2})\s+(\w+)\s+(\d{4})", title.strip())
    if not m:
        raise ValueError(f"Cannot extract date from title: {title}")
    day = int(m.group(1))
    month_name = m.group(2).lower()
    month = _ALL_MONTHS.get(month_name)
    if month is None:
        raise ValueError(f"Unknown month: {month_name}")
    year = int(m.group(3))
    return f"{year}-{month:02d}-{day:02d}"

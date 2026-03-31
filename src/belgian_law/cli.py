from __future__ import annotations

import logging
import re
from datetime import date, datetime, timezone
from pathlib import Path

import click
import git as gitmodule
from bs4 import BeautifulSoup

from belgian_law.change_detector import parse_recently_consolidated, parse_year_listing
from belgian_law.enrichment import (
    download_votes_parquet,
    fetch_thundr_votes,
    load_votes_parquet,
    match_dossier_ref,
)
from belgian_law.committer import LawCommitter, build_versioned_commit_message, read_state
from belgian_law.manifest import ManifestEntry, append_entries, finalize_manifest, load_discovered_numacs, mark_progress, read_manifest, read_progress
from belgian_law.models import LawMetadata, LawType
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
from belgian_law.scraper import BASE_URL, JustelScraper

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


TYPE_YEAR_RANGES = {
    LawType.WET: (1836, 2025),
    LawType.BESLUIT: (1930, 2025),
    LawType.DECREET: (1972, 2025),
    LawType.ORDONNANTIE: (1990, 2025),
    LawType.GRONDWET: (1994, 1994),
}


@cli.command()
@click.option("--output", type=click.Path(path_type=Path), default=Path("manifest.jsonl"),
              help="Output path for the final sorted manifest.")
@click.option("--type", "law_types", type=click.Choice([t.nl_slug for t in LawType], case_sensitive=False),
              multiple=True, default=None, help="Law types to discover (default: all).")
@click.option("--start-year", type=int, default=None, help="Override start year (default: type's historical start).")
@click.option("--end-year", type=int, default=None, help="Override end year (default: 2025).")
@click.option("--cache-dir", type=click.Path(path_type=Path), default=None, help="Cache HTTP responses to disk.")
def discover(output: Path, law_types: tuple[str, ...], start_year: int | None, end_year: int | None, cache_dir: Path | None) -> None:
    """Discover all laws and their versions, building a sorted manifest."""
    partial_path = output.with_suffix(".partial.jsonl")
    already_discovered = load_discovered_numacs(partial_path)

    if already_discovered:
        click.echo(f"Resuming — {len(already_discovered)} NUMACs already discovered.")

    types_to_process = [LawType.from_slug(t) for t in law_types] if law_types else list(TYPE_YEAR_RANGES.keys())

    with JustelScraper(cache_dir=cache_dir) as scraper:
        for law_type in types_to_process:
            default_start, default_end = TYPE_YEAR_RANGES[law_type]
            yr_start = start_year if start_year is not None else default_start
            yr_end = end_year if end_year is not None else default_end
            click.echo(f"Discovering {law_type.nl_slug} ({yr_start}-{yr_end})...")

            for year in range(yr_start, yr_end + 1):
                try:
                    html = scraper.fetch_year_listing(law_type, year)
                except Exception:
                    logger.exception("Failed to fetch year listing %s/%d", law_type.nl_slug, year)
                    continue

                entries = parse_year_listing(html)
                click.echo(f"  {law_type.nl_slug}/{year}: {len(entries)} laws")

                for entry in entries:
                    if entry.numac in already_discovered:
                        continue

                    try:
                        cn, version_count, pub_date, title = _discover_law_metadata(scraper, entry.numac)
                        version_dates = {}
                        if version_count > 0:
                            arch_html = scraper.fetch_archived_version(entry.numac, cn, version_count, "nl")
                            version_dates = extract_version_dates(arch_html)

                        manifest_entries = _build_manifest_entries(
                            entry.numac, law_type.nl_slug, cn, title, version_count, pub_date, version_dates,
                        )
                        append_entries(manifest_entries, partial_path)
                        already_discovered.add(entry.numac)

                    except Exception:
                        logger.exception("Failed to discover %s", entry.numac)
                        continue

    click.echo("Finalizing manifest...")
    finalize_manifest(partial_path, output)
    final_entries = read_manifest(output)
    click.echo(f"Manifest written: {len(final_entries)} entries → {output}")


@cli.command()
@click.option("--manifest", "manifest_path", type=click.Path(exists=True, path_type=Path),
              required=True, help="Path to the sorted manifest.jsonl.")
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              required=True, help="Path to the data repository.")
@click.option("--cache-dir", type=click.Path(path_type=Path), default=None, help="Cache HTTP responses to disk.")
def execute(manifest_path: Path, data_repo: Path, cache_dir: Path | None) -> None:
    """Execute the historical backfill from a manifest."""
    progress_path = manifest_path.with_suffix(".progress")
    completed = read_progress(progress_path)

    entries = read_manifest(manifest_path)
    remaining = [e for e in entries if e.progress_key not in completed]

    click.echo(f"Manifest: {len(entries)} total, {len(completed)} done, {len(remaining)} remaining.")

    committer = LawCommitter(data_repo)

    with JustelScraper(cache_dir=cache_dir) as scraper:
        for i, entry in enumerate(remaining):
            try:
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

                mark_progress(progress_path, entry)

                if (i + 1) % 100 == 0:
                    click.echo(f"  Progress: {len(completed) + i + 1}/{len(entries)}")

            except Exception:
                logger.exception("Failed to process %s v%d", entry.numac, entry.version)
                continue

    click.echo("Execute complete.")


@cli.command()
@click.option("--data-repo", type=click.Path(exists=True, path_type=Path),
              required=True, help="Path to the data repository.")
@click.option("--cache-dir", type=click.Path(path_type=Path), default=Path(".cache"),
              help="Cache directory for vote data downloads.")
def enrich(data_repo: Path, cache_dir: Path) -> None:
    """Enrich commits with parliamentary vote data as git notes."""
    repo = gitmodule.Repo(data_repo)

    click.echo("Loading vote datasets...")
    vote_data: dict[int, dict] = {}

    try:
        parquet_path = download_votes_parquet(cache_dir)
        parquet_votes = load_votes_parquet(parquet_path)
        vote_data.update(parquet_votes)
        click.echo("  Legislature 56: loaded from zijwerkenvooru.be")
    except Exception:
        logger.warning("Could not load zijwerkenvooru.be parquet (may not be accessible)")

    for leg in range(52, 56):
        try:
            thundr_votes = fetch_thundr_votes(leg, cache_dir)
            vote_data[leg] = thundr_votes
            click.echo(f"  Legislature {leg}: {len(thundr_votes)} vote records from parlement.thundr.be")
        except Exception:
            logger.warning("Failed to load thundr.be data for legislature %d", leg)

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


def _discover_law_metadata(scraper: JustelScraper, numac: str) -> tuple[str, int, str, str]:
    url = f"{BASE_URL}/cgi_loi/article.pl?language=nl&lg_txt=n&numac_search={numac}&caller=eli"
    html_nl = scraper.fetch(url)
    cn = extract_cn(html_nl)
    version_count = extract_version_count(html_nl)
    # Extract title and publication date directly from HTML to avoid law type detection failures on old compound titles
    soup = BeautifulSoup(html_nl, "lxml", from_encoding="iso-8859-1")
    meta_box = soup.find("div", id="list-title-1")
    title_tag = meta_box.find("p", class_="list-item--title") if meta_box else None
    title = title_tag.get_text(strip=True) if title_tag else ""
    pub_date = _extract_promulgation_date(title) if title else date.today().isoformat()
    return cn, version_count, pub_date, title


def _build_manifest_entries(
    numac: str, type_slug: str, cn: str, title: str,
    version_count: int, pub_date: str, version_dates: dict[int, date],
) -> list[ManifestEntry]:
    promulgation_date = pub_date
    entries = []

    if version_count == 0:
        entries.append(ManifestEntry(
            date=date.fromisoformat(pub_date),
            numac=numac, version=0, type=type_slug, cn=cn,
            title=title, total_versions=0, promulgation_date=promulgation_date,
        ))
    else:
        entries.append(ManifestEntry(
            date=date.fromisoformat(pub_date),
            numac=numac, version=1, type=type_slug, cn=cn,
            title=title, total_versions=version_count, promulgation_date=promulgation_date,
        ))
        for v in range(2, version_count + 1):
            v_date = version_dates.get(v, date.fromisoformat(pub_date))
            entries.append(ManifestEntry(
                date=v_date,
                numac=numac, version=v, type=type_slug, cn=cn,
                title=title, total_versions=version_count, promulgation_date=promulgation_date,
            ))

    return entries


def _fetch_version(scraper: JustelScraper, entry: ManifestEntry) -> tuple[bytes, bytes]:
    if entry.version == 0 or entry.version == entry.total_versions:
        html_nl = scraper.fetch_current_page_raw(entry.numac, entry.cn, "nl")
        html_fr = scraper.fetch_current_page_raw(entry.numac, entry.cn, "fr")
    else:
        html_nl = scraper.fetch_archived_version(entry.numac, entry.cn, entry.version, "nl")
        html_fr = scraper.fetch_archived_version(entry.numac, entry.cn, entry.version, "fr")
    return html_nl, html_fr


def _commit_with_message(committer: LawCommitter, meta: LawMetadata, content: str, msg: str, commit_date_val: date) -> bool:
    rel_path = meta.repo_path
    file_path = committer._repo_path / rel_path
    is_new = not file_path.exists()

    if not is_new and file_path.read_text(encoding="utf-8") == content:
        return False

    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")

    committer._repo.index.add([rel_path])
    date_dt = datetime(commit_date_val.year, commit_date_val.month, commit_date_val.day, 12, 0, 0, tzinfo=timezone.utc)
    committer._repo.index.commit(msg, author_date=date_dt, commit_date=date_dt)
    return True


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

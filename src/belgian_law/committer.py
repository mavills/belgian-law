from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path

import git

from belgian_law.models import LawMetadata

logger = logging.getLogger(__name__)

BASE_ELI = "https://www.ejustice.just.fgov.be"


def build_commit_message(meta: LawMetadata, is_new: bool) -> str:
    verb = "Import" if is_new else "Update"
    title = meta.title_nl or meta.title_fr

    lines = [f"{verb} {title}"]
    lines.append("")

    if meta.last_amended_by:
        a = meta.last_amended_by
        lines.append(f"Amended by: {a.law_type_prefix} {a.law_ref}, art. {a.article} (version {a.version})")
        lines.append(f"Entry into force: {a.entry_into_force.isoformat()}")
        lines.append("")

    lines.append(f"NUMAC: {meta.numac}")
    lines.append(f"ELI (NL): {BASE_ELI}{meta.eli_nl}")
    lines.append(f"ELI (FR): {BASE_ELI}{meta.eli_fr}")
    lines.append(f"Synced: {datetime.now(timezone.utc).isoformat()}")

    return "\n".join(lines)


def build_versioned_commit_message(
    meta: LawMetadata,
    version: int,
    total_versions: int,
    signatories: list[tuple[str, str]] | None = None,
    dossier: str | None = None,
    source: str | None = None,
) -> str:
    is_new = version <= 1
    verb = "Import" if is_new else "Update"
    title = meta.title_nl or meta.title_fr

    version_suffix = ""
    if total_versions > 0:
        version_suffix = f" (v{version}/{total_versions})"

    lines = [f"{verb} {title}{version_suffix}"]
    lines.append("")
    lines.append(f"NUMAC: {meta.numac}")
    lines.append(f"ELI (NL): {BASE_ELI}{meta.eli_nl}")
    lines.append(f"ELI (FR): {BASE_ELI}{meta.eli_fr}")
    if dossier:
        lines.append(f"Dossier: {dossier}")
    if source:
        lines.append(f"Source: {source}")
    if signatories:
        for name, role in signatories:
            lines.append(f"Signed-off-by: {name} <{role}>")

    return "\n".join(lines)


def read_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    return {"last_sync": None, "schema_version": 1}


def write_state(path: Path, sync_time: datetime) -> None:
    state = {
        "last_sync": sync_time.isoformat(),
        "schema_version": 1,
    }
    path.write_text(json.dumps(state, indent=2) + "\n")


class LawCommitter:
    def __init__(self, data_repo_path: Path):
        self._repo_path = Path(data_repo_path)
        self._repo = git.Repo(self._repo_path)

    def commit_law(self, meta: LawMetadata, content: str, commit_date: date | None = None) -> bool:
        rel_path = meta.repo_path
        file_path = self._repo_path / rel_path
        is_new = not file_path.exists()

        if not is_new and file_path.read_text(encoding="utf-8") == content:
            logger.info("Skipping %s — content unchanged", meta.numac)
            return False

        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")

        self._repo.index.add([rel_path])
        msg = build_commit_message(meta, is_new=is_new)

        if commit_date:
            commit_dt = datetime(commit_date.year, commit_date.month, commit_date.day, 12, 0, 0, tzinfo=timezone.utc)
            self._repo.index.commit(msg, author_date=commit_dt, commit_date=commit_dt)
        else:
            self._repo.index.commit(msg)

        logger.info("Committed %s (%s)", meta.numac, "new" if is_new else "updated")
        return True

    def update_state(self, sync_time: datetime) -> None:
        state_path = self._repo_path / "state.json"
        write_state(state_path, sync_time)
        self._repo.index.add(["state.json"])
        self._repo.index.commit(f"Update sync state: {sync_time.isoformat()}")

from datetime import date
from pathlib import Path

import git
import pytest

from belgian_law.committer import LawCommitter, build_versioned_commit_message
from belgian_law.manifest import ManifestEntry, append_entries, finalize_manifest, mark_progress, read_manifest, read_progress
from belgian_law.parser import parse_law, render_markdown

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def data_repo(tmp_path):
    repo_path = tmp_path / "belgian-law-data"
    repo_path.mkdir()
    repo = git.Repo.init(repo_path)
    (repo_path / "README.md").write_text("# Belgian Law Data\n")
    repo.index.add(["README.md"])
    repo.index.commit("Initial commit")
    return repo_path


def test_manifest_roundtrip(tmp_path):
    partial = tmp_path / "manifest.partial.jsonl"
    output = tmp_path / "manifest.jsonl"

    entries = [
        ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="Wet v2", total_versions=2, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="Wet v1", total_versions=2, promulgation_date="2014-04-25"),
    ]
    append_entries(entries, partial)
    finalize_manifest(partial, output)
    result = read_manifest(output)
    assert result[0].version == 1
    assert result[1].version == 2
    assert result[0].date < result[1].date


def test_backdated_commit_with_real_fixture(data_repo):
    html_nl = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    html_fr = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()

    law = parse_law(html_nl, html_fr)
    md = render_markdown(law)

    committer = LawCommitter(data_repo)
    committed = committer.commit_law(law.metadata, md, commit_date=date(2014, 5, 7))
    assert committed is True

    repo = git.Repo(data_repo)
    last_commit = repo.head.commit
    assert last_commit.authored_datetime.year == 2014
    assert last_commit.authored_datetime.month == 5
    assert "2014003194" in last_commit.message


def test_progress_tracking_resumability(tmp_path):
    progress_path = tmp_path / "manifest.progress"
    entry1 = ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=2, promulgation_date="2014-04-25")
    entry2 = ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=2, promulgation_date="2014-04-25")

    mark_progress(progress_path, entry1)
    completed = read_progress(progress_path)

    remaining = [e for e in [entry1, entry2] if e.progress_key not in completed]
    assert len(remaining) == 1
    assert remaining[0].version == 2

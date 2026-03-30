import json
from datetime import date, datetime, timezone
from pathlib import Path

import git
import pytest

from belgian_law.committer import (
    LawCommitter,
    build_commit_message,
    read_state,
    write_state,
)
from belgian_law.models import Amendment, LawMetadata, LawType


@pytest.fixture
def data_repo(tmp_path):
    repo_path = tmp_path / "belgian-law-data"
    repo_path.mkdir()
    repo = git.Repo.init(repo_path)
    (repo_path / "README.md").write_text("# Belgian Law Data\n")
    repo.index.add(["README.md"])
    repo.index.commit("Initial commit")
    return repo_path


def test_build_commit_message_update():
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet test",
        title_fr="25 AVRIL 2014. - Loi test",
        last_amended_by=Amendment(
            law_ref="2021-07-11/08",
            law_type_prefix="W",
            article="17",
            version="027",
            entry_into_force=date(2022, 10, 6),
        ),
    )
    msg = build_commit_message(meta, is_new=False)
    assert msg.startswith("Update ")
    assert "2014003194" in msg
    assert "W 2021-07-11/08" in msg
    assert "/eli/wet/" in msg
    assert "/eli/loi/" in msg


def test_build_commit_message_import():
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet test",
        title_fr="25 AVRIL 2014. - Loi test",
    )
    msg = build_commit_message(meta, is_new=True)
    assert msg.startswith("Import ")


def test_write_and_read_state(tmp_path):
    state_path = tmp_path / "state.json"
    now = datetime(2026, 3, 28, 18, 0, 0, tzinfo=timezone.utc)
    write_state(state_path, now)
    state = read_state(state_path)
    assert state["last_sync"] == "2026-03-28T18:00:00+00:00"
    assert state["schema_version"] == 1


def test_read_state_missing(tmp_path):
    state_path = tmp_path / "state.json"
    state = read_state(state_path)
    assert state["last_sync"] is None
    assert state["schema_version"] == 1


def test_committer_writes_file_and_commits(data_repo):
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet test",
        title_fr="25 AVRIL 2014. - Loi test",
    )
    content = "---\nnumac: '2014003194'\n---\n# Test Law\n"

    committer = LawCommitter(data_repo)
    committed = committer.commit_law(meta, content)
    assert committed is True
    assert (data_repo / "wet" / "2014" / "04-25" / "2014003194.md").exists()


def test_committer_skips_identical_content(data_repo):
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet test",
        title_fr="25 AVRIL 2014. - Loi test",
    )
    content = "---\nnumac: '2014003194'\n---\n# Test Law\n"

    committer = LawCommitter(data_repo)
    committer.commit_law(meta, content)
    committed_again = committer.commit_law(meta, content)
    assert committed_again is False

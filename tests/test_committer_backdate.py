from datetime import date, datetime, timezone
from pathlib import Path

import git
import pytest

from belgian_law.committer import LawCommitter, build_versioned_commit_message
from belgian_law.models import LawMetadata, LawType


@pytest.fixture
def data_repo(tmp_path):
    repo_path = tmp_path / "belgian-law-data"
    repo_path.mkdir()
    repo = git.Repo.init(repo_path)
    (repo_path / "README.md").write_text("# Belgian Law Data\n")
    repo.index.add(["README.md"])
    repo.index.commit("Initial commit")
    return repo_path


def test_build_versioned_commit_message_import():
    meta = LawMetadata(
        numac="2014003194", law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25), date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7), source="Test", dossier="2014-04-25/08",
        title_nl="Wet test", title_fr="Loi test",
    )
    msg = build_versioned_commit_message(meta, version=1, total_versions=36)
    assert msg.startswith("Import ")
    assert "(v1/36)" in msg


def test_build_versioned_commit_message_update():
    meta = LawMetadata(
        numac="2014003194", law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25), date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7), source="Test", dossier="2014-04-25/08",
        title_nl="Wet test", title_fr="Loi test",
    )
    msg = build_versioned_commit_message(meta, version=5, total_versions=36)
    assert msg.startswith("Update ")
    assert "(v5/36)" in msg


def test_build_versioned_commit_message_unversioned():
    meta = LawMetadata(
        numac="1804032150", law_type=LawType.WET,
        date_promulgation=date(1804, 3, 21), date_publication=date(1804, 3, 21),
        date_entry_into_force=date(1804, 3, 21), source="Test", dossier="1804-03-21/00",
        title_nl="Burgerlijk Wetboek", title_fr="Code civil",
    )
    msg = build_versioned_commit_message(meta, version=0, total_versions=0)
    assert msg.startswith("Import ")
    assert "(v" not in msg


def test_commit_law_with_backdate(data_repo):
    meta = LawMetadata(
        numac="2014003194", law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25), date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7), source="Test", dossier="2014-04-25/08",
        title_nl="Wet test", title_fr="Loi test",
    )
    content = "---\nnumac: '2014003194'\n---\n# Test\n"
    committer = LawCommitter(data_repo)
    committed = committer.commit_law(meta, content, commit_date=date(2014, 5, 7))
    assert committed is True

    repo = git.Repo(data_repo)
    last_commit = repo.head.commit
    author_date = last_commit.authored_datetime
    assert author_date.year == 2014
    assert author_date.month == 5
    assert author_date.day == 7

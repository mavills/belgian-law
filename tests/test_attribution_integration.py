from datetime import date
from pathlib import Path

import git
import pytest

from belgian_law.committer import build_versioned_commit_message
from belgian_law.models import LawMetadata, LawType
from belgian_law.parser import extract_parliamentary_ref, extract_signatories, parse_law, render_markdown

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


def test_full_pipeline_with_attribution(data_repo):
    html_nl = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    html_fr = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()

    law = parse_law(html_nl, html_fr)
    md = render_markdown(law)

    signatories = extract_signatories(html_nl)
    parl_ref = extract_parliamentary_ref(html_nl)

    msg = build_versioned_commit_message(
        law.metadata, version=1, total_versions=36,
        signatories=signatories,
        dossier=parl_ref,
        source=law.metadata.source,
    )

    rel_path = law.metadata.repo_path
    file_path = data_repo / rel_path
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(md, encoding="utf-8")

    repo = git.Repo(data_repo)
    repo.index.add([rel_path])
    repo.index.commit(msg)

    last_commit = repo.head.commit
    assert "Signed-off-by:" in last_commit.message
    assert "GEENS" in last_commit.message or "TURTELBOOM" in last_commit.message
    assert "Dossier:" in last_commit.message
    assert "Source:" in last_commit.message

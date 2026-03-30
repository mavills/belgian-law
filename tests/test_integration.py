from datetime import date
from pathlib import Path

import git
import pytest

from belgian_law.committer import LawCommitter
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


def test_full_pipeline_with_real_fixtures(data_repo):
    html_nl = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    html_fr = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()

    law = parse_law(html_nl, html_fr)
    assert law.metadata.numac == "2014003194"
    assert law.metadata.law_type.nl_slug == "wet"
    assert law.metadata.title_nl
    assert law.metadata.title_fr

    md = render_markdown(law)
    assert "---" in md
    assert "2014003194" in md
    assert "/eli/wet/" in md
    assert "/eli/loi/" in md
    assert "**NL:**" in md
    assert "**FR:**" in md

    committer = LawCommitter(data_repo)
    committed = committer.commit_law(law.metadata, md)
    assert committed is True

    expected_path = data_repo / "wet" / "2014" / "04-25" / "2014003194.md"
    assert expected_path.exists()

    repo = git.Repo(data_repo)
    commits = list(repo.iter_commits())
    assert len(commits) == 2
    assert "2014003194" in commits[0].message

    committed_again = committer.commit_law(law.metadata, md)
    assert committed_again is False
    assert len(list(repo.iter_commits())) == 2

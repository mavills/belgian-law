from click.testing import CliRunner

from belgian_law.cli import cli


def test_cli_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "sync" in result.output
    assert "fetch" in result.output
    assert "backfill" in result.output


def test_sync_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["sync", "--help"])
    assert result.exit_code == 0
    assert "--since" in result.output
    assert "--data-repo" in result.output


def test_fetch_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["fetch", "--help"])
    assert result.exit_code == 0
    assert "NUMAC" in result.output.upper() or "numac" in result.output


def test_backfill_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["backfill", "--help"])
    assert result.exit_code == 0
    assert "--type" in result.output
    assert "--year" in result.output


def test_discover_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["discover", "--help"])
    assert result.exit_code == 0
    assert "--output" in result.output


def test_execute_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["execute", "--help"])
    assert result.exit_code == 0
    assert "--manifest" in result.output
    assert "--data-repo" in result.output


def test_enrich_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["enrich", "--help"])
    assert result.exit_code == 0
    assert "--data-repo" in result.output
    assert "--cache-dir" in result.output

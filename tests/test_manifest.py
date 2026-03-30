import json
from datetime import date
from pathlib import Path

from belgian_law.manifest import (
    ManifestEntry,
    append_entries,
    finalize_manifest,
    load_discovered_numacs,
    mark_progress,
    read_manifest,
    read_progress,
)


def test_manifest_entry_to_json():
    entry = ManifestEntry(
        date=date(2014, 5, 7),
        numac="2014003194",
        version=1,
        type="wet",
        cn="2014042508",
        title="25 APRIL 2014. - Wet test",
        total_versions=36,
        promulgation_date="2014-04-25",
    )
    line = entry.to_json()
    parsed = json.loads(line)
    assert parsed["numac"] == "2014003194"
    assert parsed["version"] == 1
    assert parsed["date"] == "2014-05-07"


def test_manifest_entry_from_json():
    line = '{"date": "2014-05-07", "numac": "2014003194", "version": 1, "type": "wet", "cn": "2014042508", "title": "test", "total_versions": 36, "promulgation_date": "2014-04-25"}'
    entry = ManifestEntry.from_json(line)
    assert entry.numac == "2014003194"
    assert entry.date == date(2014, 5, 7)
    assert entry.version == 1


def test_append_and_read_entries(tmp_path):
    path = tmp_path / "manifest.partial.jsonl"
    entries = [
        ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
    ]
    append_entries(entries, path)
    result = list(read_manifest(path))
    assert len(result) == 2
    assert result[0].version == 2


def test_finalize_manifest_sorts_by_date(tmp_path):
    partial = tmp_path / "manifest.partial.jsonl"
    output = tmp_path / "manifest.jsonl"
    entries = [
        ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(1804, 3, 21), numac="1804032150", version=0, type="wet", cn="1804032150", title="old", total_versions=0, promulgation_date="1804-03-21"),
    ]
    append_entries(entries, partial)
    finalize_manifest(partial, output)
    result = list(read_manifest(output))
    assert result[0].date == date(1804, 3, 21)
    assert result[1].date == date(2014, 5, 7)
    assert result[2].date == date(2014, 11, 4)


def test_finalize_manifest_stable_sort_same_date(tmp_path):
    partial = tmp_path / "manifest.partial.jsonl"
    output = tmp_path / "manifest.jsonl"
    entries = [
        ManifestEntry(date=date(2014, 5, 7), numac="2014009999", version=1, type="wet", cn="2014050799", title="b", total_versions=1, promulgation_date="2014-05-07"),
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="a", total_versions=36, promulgation_date="2014-04-25"),
    ]
    append_entries(entries, partial)
    finalize_manifest(partial, output)
    result = list(read_manifest(output))
    assert result[0].numac == "2014003194"
    assert result[1].numac == "2014009999"


def test_load_discovered_numacs(tmp_path):
    path = tmp_path / "manifest.partial.jsonl"
    entries = [
        ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25"),
        ManifestEntry(date=date(1804, 3, 21), numac="1804032150", version=0, type="wet", cn="1804032150", title="old", total_versions=0, promulgation_date="1804-03-21"),
    ]
    append_entries(entries, path)
    numacs = load_discovered_numacs(path)
    assert numacs == {"2014003194", "1804032150"}


def test_progress_tracking(tmp_path):
    path = tmp_path / "manifest.progress"
    entry1 = ManifestEntry(date=date(2014, 5, 7), numac="2014003194", version=1, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25")
    entry2 = ManifestEntry(date=date(2014, 11, 4), numac="2014003194", version=2, type="wet", cn="2014042508", title="test", total_versions=36, promulgation_date="2014-04-25")

    assert read_progress(path) == set()
    mark_progress(path, entry1)
    assert read_progress(path) == {"2014003194:1"}
    mark_progress(path, entry2)
    assert read_progress(path) == {"2014003194:1", "2014003194:2"}

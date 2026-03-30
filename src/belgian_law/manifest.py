from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass
class ManifestEntry:
    date: date
    numac: str
    version: int
    type: str
    cn: str
    title: str
    total_versions: int
    promulgation_date: str

    def to_json(self) -> str:
        return json.dumps({
            "date": self.date.isoformat(),
            "numac": self.numac,
            "version": self.version,
            "type": self.type,
            "cn": self.cn,
            "title": self.title,
            "total_versions": self.total_versions,
            "promulgation_date": self.promulgation_date,
        })

    @classmethod
    def from_json(cls, line: str) -> ManifestEntry:
        data = json.loads(line)
        return cls(
            date=date.fromisoformat(data["date"]),
            numac=data["numac"],
            version=data["version"],
            type=data["type"],
            cn=data["cn"],
            title=data["title"],
            total_versions=data["total_versions"],
            promulgation_date=data["promulgation_date"],
        )

    @property
    def progress_key(self) -> str:
        return f"{self.numac}:{self.version}"


def append_entries(entries: list[ManifestEntry], path: Path) -> None:
    with open(path, "a", encoding="utf-8") as f:
        for entry in entries:
            f.write(entry.to_json() + "\n")


def finalize_manifest(partial_path: Path, output_path: Path) -> None:
    entries = list(read_manifest(partial_path))
    seen = set()
    deduped = []
    for entry in entries:
        key = entry.progress_key
        if key not in seen:
            seen.add(key)
            deduped.append(entry)
    deduped.sort(key=lambda e: (e.date, e.numac, e.version))
    with open(output_path, "w", encoding="utf-8") as f:
        for entry in deduped:
            f.write(entry.to_json() + "\n")


def read_manifest(path: Path) -> list[ManifestEntry]:
    entries = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(ManifestEntry.from_json(line))
    return entries


def load_discovered_numacs(path: Path) -> set[str]:
    if not path.exists():
        return set()
    numacs = set()
    for entry in read_manifest(path):
        numacs.add(entry.numac)
    return numacs


def read_progress(path: Path) -> set[str]:
    if not path.exists():
        return set()
    keys = set()
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                keys.add(line)
    return keys


def mark_progress(path: Path, entry: ManifestEntry) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.write(entry.progress_key + "\n")

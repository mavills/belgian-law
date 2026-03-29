from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class LawType(Enum):
    WET = ("wet", "loi")
    BESLUIT = ("besluit", "arrete")
    DECREET = ("decreet", "decret")
    ORDONNANTIE = ("ordonnantie", "ordonnance")
    GRONDWET = ("grondwet", "constitution")

    def __init__(self, nl_slug: str, fr_slug: str):
        self.nl_slug = nl_slug
        self.fr_slug = fr_slug

    @classmethod
    def from_slug(cls, slug: str) -> LawType:
        for member in cls:
            if slug in (member.nl_slug, member.fr_slug):
                return member
        raise ValueError(f"Unknown law type slug: {slug}")


@dataclass
class Amendment:
    law_ref: str
    law_type_prefix: str
    article: str
    version: str
    entry_into_force: date

    _PATTERN = re.compile(
        r"<(?:Ingevoegd bij |Inséré par |Remplacé par |Vervangen bij )?"
        r"([A-Z]+)\s+"
        r"(\d{4}-\d{2}-\d{2}/\d+),\s*"
        r"art\.\s*(\d+\S*),\s*"
        r"(\d{3});\s*"
        r"(?:Inwerkingtreding|En vigueur)\s*:\s*"
        r"(\d{2}-\d{2}-\d{4})>"
    )

    @classmethod
    def from_title_attr(cls, title: str) -> Amendment:
        m = cls._PATTERN.search(title)
        if not m:
            raise ValueError(f"Cannot parse amendment from title: {title}")
        day, month, year = m.group(5).split("-")
        return cls(
            law_type_prefix=m.group(1),
            law_ref=m.group(2),
            article=m.group(3),
            version=m.group(4),
            entry_into_force=date(int(year), int(month), int(day)),
        )


@dataclass
class Article:
    number: str
    text_nl: str
    text_fr: str
    amendments: list[Amendment] = field(default_factory=list)


@dataclass
class Section:
    heading_nl: str
    heading_fr: str
    level: int
    children: list[Section] = field(default_factory=list)
    articles: list[Article] = field(default_factory=list)


@dataclass
class LawMetadata:
    numac: str
    law_type: LawType
    date_promulgation: date
    date_publication: date
    date_entry_into_force: date
    source: str
    dossier: str
    title_nl: str
    title_fr: str
    last_amended_by: Amendment | None = None

    @property
    def eli_nl(self) -> str:
        d = self.date_promulgation
        return f"/eli/{self.law_type.nl_slug}/{d.year}/{d.month:02d}/{d.day:02d}/{self.numac}/justel"

    @property
    def eli_fr(self) -> str:
        d = self.date_promulgation
        return f"/eli/{self.law_type.fr_slug}/{d.year}/{d.month:02d}/{d.day:02d}/{self.numac}/justel"

    @property
    def repo_path(self) -> str:
        d = self.date_promulgation
        return f"{self.law_type.nl_slug}/{d.year}/{d.month:02d}-{d.day:02d}/{self.numac}.md"


@dataclass
class Law:
    metadata: LawMetadata
    sections: list[Section] = field(default_factory=list)
    articles: list[Article] = field(default_factory=list)

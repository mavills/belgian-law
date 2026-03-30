from datetime import date
from pathlib import Path

from belgian_law.models import LawType
from belgian_law.parser import extract_metadata

FIXTURES = Path(__file__).parent / "fixtures"


def test_extract_metadata_nl():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    meta = extract_metadata(html, language="nl")
    assert meta.numac == "2014003194"
    assert meta.law_type == LawType.WET
    assert meta.date_promulgation == date(2014, 4, 25)
    assert meta.source == "Financiën - Justitie"
    assert meta.dossier == "2014-04-25/08"
    assert "Wet" in meta.title_nl or "wet" in meta.title_nl


def test_extract_metadata_fr():
    html = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()
    meta = extract_metadata(html, language="fr")
    assert meta.numac == "2014003194"
    assert meta.law_type == LawType.WET
    assert "Loi" in meta.title_fr or "loi" in meta.title_fr

from datetime import date
from pathlib import Path

from belgian_law.models import LawType
from belgian_law.parser import extract_metadata, extract_text_blob, tokenize_text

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


def test_extract_text_blob_nl():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    blob = extract_text_blob(html)
    assert len(blob) > 1000
    assert "Art." in blob or "Artikel" in blob


def test_tokenize_identifies_headings():
    blob = (
        "<A NAME='LNK0001' HREF='#LNKR0001'>BOEK I.</A> - TOEPASSINGSGEBIED<BR>"
        "<A NAME='LNK0002' HREF='#LNKR0002'>TITEL I.</A> - Toepassingsgebied<BR>"
    )
    tokens = tokenize_text(blob)
    headings = [t for t in tokens if t["type"] == "heading"]
    assert len(headings) == 2
    assert "BOEK I." in headings[0]["text"]


def test_tokenize_identifies_articles():
    blob = (
        "<A NAME='Art.1'></A>Artikel <A HREF='#Art.2'> 1</A>. De wet is van toepassing.<BR>"
        "<A NAME='Art.2' HREF='#Art.1'>Art.</A> <A HREF='#Art.3'> 2</A>. Definities.<BR>"
    )
    tokens = tokenize_text(blob)
    articles = [t for t in tokens if t["type"] == "article"]
    assert len(articles) == 2
    assert articles[0]["number"] == "1"
    assert articles[1]["number"] == "2"


def test_tokenize_identifies_amendments():
    blob = (
        "[<sup><font color=red><a href=#t title='<W 2021-07-11/08, art. 17, 027; "
        "Inwerkingtreding : 06-10-2022>'><span style='color:red;'>5</span></a></font></sup>"
        " gewijzigde tekst"
        "]<sup><font color=red><a href=#t title='<W 2021-07-11/08, art. 17, 027; "
        "Inwerkingtreding : 06-10-2022>'><span style='color:red;'>5</span></a></font></sup><BR>"
    )
    tokens = tokenize_text(blob)
    assert any(t.get("amendments") for t in tokens)


def test_tokenize_real_fixture():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    blob = extract_text_blob(html)
    tokens = tokenize_text(blob)
    articles = [t for t in tokens if t["type"] == "article"]
    headings = [t for t in tokens if t["type"] == "heading"]
    assert len(articles) > 10
    assert len(headings) > 3

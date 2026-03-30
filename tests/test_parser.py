from datetime import date
from pathlib import Path

from belgian_law.models import Article, Law, LawMetadata, LawType
from belgian_law.parser import build_ast, extract_metadata, extract_text_blob, parse_law, render_markdown, tokenize_text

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


def test_build_ast_from_tokens():
    tokens = [
        {"type": "heading", "text": "BOEK I. - TOEPASSINGSGEBIED", "anchor_id": "0001", "amendments": []},
        {"type": "heading", "text": "TITEL I. - Toepassingsgebied", "anchor_id": "0002", "amendments": []},
        {"type": "article", "number": "1", "text": "De wet is van toepassing.", "amendments": []},
        {"type": "article", "number": "2", "text": "Definities.", "amendments": []},
        {"type": "heading", "text": "TITEL II. - Vergunning", "anchor_id": "0003", "amendments": []},
        {"type": "article", "number": "3", "text": "Vergunningsplicht.", "amendments": []},
    ]
    sections = build_ast(tokens)
    assert len(sections) == 1
    assert "BOEK I" in sections[0].heading_nl
    assert len(sections[0].children) == 2
    assert len(sections[0].children[0].articles) == 2


def test_render_markdown_simple():
    law = Law(
        metadata=LawMetadata(
            numac="2014003194",
            law_type=LawType.WET,
            date_promulgation=date(2014, 4, 25),
            date_publication=date(2014, 5, 7),
            date_entry_into_force=date(2014, 5, 7),
            source="Financiën - Justitie",
            dossier="2014-04-25/08",
            title_nl="25 APRIL 2014. - Wet test",
            title_fr="25 AVRIL 2014. - Loi test",
        ),
        sections=[],
        articles=[
            Article(number="1", text_nl="Tekst NL.", text_fr="Texte FR.", amendments=[]),
        ],
    )
    md = render_markdown(law)
    assert "---" in md
    assert "2014003194" in md
    assert "### Artikel 1 / Article 1" in md
    assert "**NL:**" in md
    assert "Tekst NL." in md
    assert "**FR:**" in md
    assert "Texte FR." in md


def test_parse_law_real_fixture():
    html_nl = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    html_fr = FIXTURES.joinpath("consolidated_law_fr.html").read_bytes()
    law = parse_law(html_nl, html_fr)
    assert law.metadata.numac == "2014003194"
    md = render_markdown(law)
    assert "---" in md
    assert "2014003194" in md
    assert "Artikel" in md or "Art." in md

from datetime import date

from belgian_law.models import (
    Amendment,
    Article,
    Law,
    LawMetadata,
    LawType,
    Section,
)


def test_law_type_nl_slug():
    assert LawType.WET.nl_slug == "wet"
    assert LawType.BESLUIT.nl_slug == "besluit"
    assert LawType.DECREET.nl_slug == "decreet"
    assert LawType.ORDONNANTIE.nl_slug == "ordonnantie"
    assert LawType.GRONDWET.nl_slug == "grondwet"


def test_law_type_fr_slug():
    assert LawType.WET.fr_slug == "loi"
    assert LawType.BESLUIT.fr_slug == "arrete"
    assert LawType.DECREET.fr_slug == "decret"
    assert LawType.ORDONNANTIE.fr_slug == "ordonnance"
    assert LawType.GRONDWET.fr_slug == "constitution"


def test_law_type_from_nl_slug():
    assert LawType.from_slug("wet") == LawType.WET
    assert LawType.from_slug("besluit") == LawType.BESLUIT


def test_law_type_from_fr_slug():
    assert LawType.from_slug("loi") == LawType.WET
    assert LawType.from_slug("arrete") == LawType.BESLUIT


def test_law_metadata_eli_urls():
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet betreffende het statuut van...",
        title_fr="25 AVRIL 2014. - Loi relative au statut et au...",
    )
    assert meta.eli_nl == "/eli/wet/2014/04/25/2014003194/justel"
    assert meta.eli_fr == "/eli/loi/2014/04/25/2014003194/justel"


def test_law_metadata_repo_path():
    meta = LawMetadata(
        numac="2014003194",
        law_type=LawType.WET,
        date_promulgation=date(2014, 4, 25),
        date_publication=date(2014, 5, 7),
        date_entry_into_force=date(2014, 5, 7),
        source="Financiën - Justitie",
        dossier="2014-04-25/08",
        title_nl="25 APRIL 2014. - Wet betreffende het statuut van...",
        title_fr="25 AVRIL 2014. - Loi relative au statut et au...",
    )
    assert meta.repo_path == "wet/2014/04-25/2014003194.md"


def test_amendment_from_title_attr():
    title = "<W 2021-07-11/08, art. 17, 027; Inwerkingtreding : 06-10-2022>"
    amendment = Amendment.from_title_attr(title)
    assert amendment.law_ref == "2021-07-11/08"
    assert amendment.law_type_prefix == "W"
    assert amendment.article == "17"
    assert amendment.version == "027"
    assert amendment.entry_into_force == date(2022, 10, 6)


def test_amendment_from_title_attr_fr():
    title = "<L 2021-07-11/08, art. 17, 027; En vigueur : 06-10-2022>"
    amendment = Amendment.from_title_attr(title)
    assert amendment.law_ref == "2021-07-11/08"
    assert amendment.law_type_prefix == "L"
    assert amendment.article == "17"
    assert amendment.version == "027"
    assert amendment.entry_into_force == date(2022, 10, 6)


def test_amendment_from_inserted():
    title = "<Ingevoegd bij W 2021-07-11/08, art. 22, 027; Inwerkingtreding : 06-10-2022>"
    amendment = Amendment.from_title_attr(title)
    assert amendment.law_ref == "2021-07-11/08"
    assert amendment.article == "22"


def test_article_construction():
    art = Article(
        number="14/1",
        text_nl="De Nationale Bank van België is bevoegd...",
        text_fr="La Banque nationale de Belgique est compétente...",
        amendments=[],
    )
    assert art.number == "14/1"


def test_section_with_children():
    section = Section(
        heading_nl="BOEK I. - TOEPASSINGSGEBIED",
        heading_fr="LIVRE Ier. - CHAMP D'APPLICATION",
        level=1,
        children=[],
        articles=[],
    )
    assert section.level == 1

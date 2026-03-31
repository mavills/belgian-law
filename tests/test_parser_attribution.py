from pathlib import Path

from belgian_law.parser import extract_parliamentary_ref, extract_signatories

FIXTURES = Path(__file__).parent / "fixtures"


def test_extract_signatories_from_real_fixture():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    signatories = extract_signatories(html)
    assert len(signatories) >= 1
    names = [name for name, role in signatories]
    roles = [role for name, role in signatories]
    assert any("GEENS" in n for n in names)
    assert any("Financi" in r for r in roles)


def test_extract_signatories_excludes_king():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    signatories = extract_signatories(html)
    names = [name for name, _ in signatories]
    assert "FILIP" not in names
    assert "ALBERT" not in names


def test_extract_signatories_no_section():
    html = b"<html><body><p>No signature section</p></body></html>"
    signatories = extract_signatories(html)
    assert signatories == []


def test_extract_signatories_from_synthetic():
    html = b"""<html><body>
    <div id="list-title-sw_sign" class="box">
    <h2>Handtekening</h2>
    <p class="plain-text">
    Gegeven te Brussel, 20 januari 2025.<BR>
    FILIP<BR>
    Van Koningswege :<BR>
    De Minister van Economie,<BR>
    P.-Y. DERMAGNE<BR>
    Met 's Lands zegel gezegeld :<BR>
    De Minister van Justitie,<BR>
    P. VAN TIGCHELT
    </p></div></body></html>"""
    signatories = extract_signatories(html)
    assert len(signatories) == 2
    assert signatories[0] == ("P.-Y. DERMAGNE", "Minister van Economie")
    assert signatories[1] == ("P. VAN TIGCHELT", "Minister van Justitie")


def test_extract_parliamentary_ref_from_real_fixture():
    html = FIXTURES.joinpath("consolidated_law_nl.html").read_bytes()
    ref = extract_parliamentary_ref(html)
    assert ref is not None
    assert "53-3406" in ref


def test_extract_parliamentary_ref_no_section():
    html = b"<html><body><p>No parliamentary section</p></body></html>"
    ref = extract_parliamentary_ref(html)
    assert ref is None


def test_extract_parliamentary_ref_from_synthetic():
    html = b"""<html><body>
    <div id="list-title-sw_t" class="box">
    <h2>Parlementaire werkzaamheden</h2>
    <p class="plain-text">
    Kamer van volksvertegenwoordigers (www.dekamer.be) Stukken : 56-0302 Integraal Verslag : 16 januari 2025
    </p></div></body></html>"""
    ref = extract_parliamentary_ref(html)
    assert ref == "56-0302"

from datetime import date

from belgian_law.committer import build_versioned_commit_message
from belgian_law.models import LawMetadata, LawType


def _make_meta() -> LawMetadata:
    return LawMetadata(
        numac="2025003859", law_type=LawType.WET,
        date_promulgation=date(2025, 1, 20), date_publication=date(2025, 5, 30),
        date_entry_into_force=date(2026, 6, 1), source="Economie, KMO, Middenstand en Energie",
        dossier="2025-01-20/06",
        title_nl="20 JANUARI 2025. - Wet test", title_fr="20 JANVIER 2025. - Loi test",
    )


def test_versioned_message_with_signatories():
    meta = _make_meta()
    msg = build_versioned_commit_message(
        meta, version=1, total_versions=3,
        signatories=[("P.-Y. DERMAGNE", "Minister van Economie"), ("P. VAN TIGCHELT", "Minister van Justitie")],
        dossier="56-0302",
        source="Economie, KMO, Middenstand en Energie",
    )
    assert "Signed-off-by: P.-Y. DERMAGNE <Minister van Economie>" in msg
    assert "Signed-off-by: P. VAN TIGCHELT <Minister van Justitie>" in msg
    assert "Dossier: 56-0302" in msg
    assert "Source: Economie, KMO, Middenstand en Energie" in msg


def test_versioned_message_no_signatories():
    meta = _make_meta()
    msg = build_versioned_commit_message(
        meta, version=1, total_versions=0,
    )
    assert "Signed-off-by" not in msg
    assert "Dossier" not in msg


def test_versioned_message_with_dossier_no_signatories():
    meta = _make_meta()
    msg = build_versioned_commit_message(
        meta, version=2, total_versions=5,
        dossier="56-0302",
        source="Economie",
    )
    assert "Dossier: 56-0302" in msg
    assert "Source: Economie" in msg
    assert "Signed-off-by" not in msg

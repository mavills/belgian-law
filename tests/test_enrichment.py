import json
from datetime import date

from belgian_law.enrichment import VoteRecord, parse_dossier_ref, match_dossier_ref


def test_parse_dossier_ref():
    legislature, dossier_id = parse_dossier_ref("56-0302")
    assert legislature == 56
    assert dossier_id == "0302"


def test_parse_dossier_ref_53():
    legislature, dossier_id = parse_dossier_ref("53-3406")
    assert legislature == 53
    assert dossier_id == "3406"


def test_parse_dossier_ref_invalid():
    result = parse_dossier_ref("invalid")
    assert result is None


def test_vote_record_to_json():
    record = VoteRecord(
        dossier="56-0302",
        legislature=56,
        vote_date=date(2025, 1, 16),
        result={"ja": 87, "nee": 45, "onthoudingen": 2},
        parties={"N-VA": {"ja": 25, "nee": 0, "onthoudingen": 0}},
        members={"ja": ["Bracke Siegfried"], "nee": ["Kitir Meryame"], "onthoudingen": []},
        source="test",
    )
    j = record.to_json()
    parsed = json.loads(j)
    assert parsed["dossier"] == "56-0302"
    assert parsed["result"]["ja"] == 87


def test_match_dossier_ref_found():
    vote_data = {
        56: {"0302": VoteRecord(
            dossier="56-0302", legislature=56, vote_date=date(2025, 1, 16),
            result={"ja": 87, "nee": 45, "onthoudingen": 2},
            parties={}, members={"ja": [], "nee": [], "onthoudingen": []},
            source="test",
        )}
    }
    result = match_dossier_ref("56-0302", vote_data)
    assert result is not None
    assert result.dossier == "56-0302"


def test_match_dossier_ref_not_found():
    result = match_dossier_ref("56-9999", {56: {}})
    assert result is None


def test_match_dossier_ref_legislature_not_loaded():
    result = match_dossier_ref("50-0001", {56: {}})
    assert result is None

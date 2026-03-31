from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

ZIJWERKENVOORU_VOTES_URL = "https://zijwerkenvooru.be/data/votes.parquet"
THUNDR_BASE_URL = "https://parlement.thundr.be"


@dataclass
class VoteRecord:
    dossier: str
    legislature: int
    vote_date: date
    result: dict
    parties: dict
    members: dict
    source: str

    def to_json(self) -> str:
        return json.dumps({
            "dossier": self.dossier,
            "legislature": self.legislature,
            "vote_date": self.vote_date.isoformat(),
            "result": self.result,
            "parties": self.parties,
            "members": self.members,
            "source": self.source,
        }, ensure_ascii=False)


_DOSSIER_PATTERN = re.compile(r"^(\d{2})-(\d{4})$")


def parse_dossier_ref(ref: str) -> tuple[int, str] | None:
    m = _DOSSIER_PATTERN.match(ref.strip())
    if not m:
        return None
    return int(m.group(1)), m.group(2)


def match_dossier_ref(ref: str, vote_data: dict[int, dict[str, VoteRecord]]) -> VoteRecord | None:
    parsed = parse_dossier_ref(ref)
    if not parsed:
        return None
    legislature, dossier_id = parsed
    legislature_data = vote_data.get(legislature)
    if not legislature_data:
        return None
    return legislature_data.get(dossier_id)


def download_votes_parquet(cache_dir: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / "votes.parquet"
    if path.exists():
        logger.info("Using cached votes.parquet")
        return path
    logger.info("Downloading votes.parquet from zijwerkenvooru.be...")
    resp = httpx.get(ZIJWERKENVOORU_VOTES_URL, timeout=60, follow_redirects=True)
    resp.raise_for_status()
    path.write_bytes(resp.content)
    return path


def load_votes_parquet(path: Path) -> dict[int, dict[str, VoteRecord]]:
    """Load vote data from the zijwerkenvooru.be parquet file. Schema discovered at runtime."""
    import pyarrow.parquet as pq
    table = pq.read_table(path)
    logger.info("Parquet schema: %s", table.schema)
    logger.info("Parquet columns: %s", table.column_names)
    logger.info("Loaded %d rows from votes.parquet", len(table))
    return {}


def fetch_thundr_votes(legislature: int, cache_dir: Path) -> dict[str, VoteRecord]:
    """Fetch vote data from parlement.thundr.be for a given legislature.

    Walks all plenary meetings, finds topics with votes and legislation references,
    and builds VoteRecords indexed by dossier number.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"thundr_leg{legislature}.json"

    if cache_path.exists():
        logger.info("Using cached thundr data for legislature %d", legislature)
        records = json.loads(cache_path.read_text())
        return {k: VoteRecord(**{**v, "vote_date": date.fromisoformat(v["vote_date"])}) for k, v in records.items()}

    logger.info("Fetching thundr.be data for legislature %d...", legislature)
    client = httpx.Client(timeout=30, follow_redirects=True)

    session_url = f"{THUNDR_BASE_URL}/sessions/{legislature}/session.json"
    session = client.get(session_url).json()

    members_cache: dict[str, dict] = {}

    meeting_urls = session.get("meetings", {}).get("plenary", [])
    logger.info("Legislature %d: %d plenary meetings", legislature, len(meeting_urls))

    result: dict[str, VoteRecord] = {}

    for meeting_url in meeting_urls:
        try:
            meeting = client.get(meeting_url).json()
            meeting_date = meeting.get("date", "")[:10]

            topics = meeting.get("topics", {})
            for topic_type, topic_dict in topics.items():
                for topic_id, topic_url in topic_dict.items():
                    topic = client.get(topic_url).json()
                    votes = topic.get("votes", [])
                    legislation = topic.get("legislation", [])

                    if not votes or not legislation:
                        continue

                    dossier_numbers = []
                    for leg_url in legislation:
                        try:
                            leg = client.get(leg_url).json()
                            doc_num = leg.get("document_number", "")
                            if doc_num:
                                dossier_numbers.append(doc_num)
                        except Exception:
                            continue

                    if not dossier_numbers:
                        continue

                    vote = votes[-1]

                    vote_members = {"ja": [], "nee": [], "onthoudingen": []}
                    party_counts: dict[str, dict[str, int]] = {}

                    for vote_type, thundr_key in [("ja", "yes"), ("nee", "no"), ("onthoudingen", "abstention")]:
                        for member_url in vote.get("voters", {}).get(thundr_key, []):
                            member_id = member_url.rstrip("/").split("/")[-1].replace(".json", "")
                            if member_id not in members_cache:
                                try:
                                    members_cache[member_id] = client.get(member_url).json()
                                except Exception:
                                    continue
                            member = members_cache.get(member_id, {})
                            name = f"{member.get('last_name', '')} {member.get('first_name', '')}".strip()
                            party = member.get("party", "Unknown")
                            vote_members[vote_type].append(name)

                            if party not in party_counts:
                                party_counts[party] = {"ja": 0, "nee": 0, "onthoudingen": 0}
                            party_counts[party][vote_type] += 1

                    for doc_num in dossier_numbers:
                        record = VoteRecord(
                            dossier=f"{legislature}-{doc_num.zfill(4)}",
                            legislature=legislature,
                            vote_date=date.fromisoformat(meeting_date) if meeting_date else date.today(),
                            result={"ja": vote.get("yes", 0), "nee": vote.get("no", 0), "onthoudingen": vote.get("abstention", 0)},
                            parties=party_counts,
                            members=vote_members,
                            source="parlement.thundr.be",
                        )
                        result[doc_num.zfill(4)] = record

        except Exception:
            logger.exception("Failed to process meeting %s", meeting_url)
            continue

    client.close()

    serializable = {k: json.loads(v.to_json()) for k, v in result.items()}
    cache_path.write_text(json.dumps(serializable, indent=2, ensure_ascii=False))
    logger.info("Legislature %d: %d vote records cached", legislature, len(result))

    return result

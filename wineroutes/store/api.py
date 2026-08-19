"""Single write path. Scrapers emit candidates; this decides insert/update/reject."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Optional

from wineroutes.normalize.names import canonicalize_org, normalize_name
from wineroutes.ops.regions import canonical_region_label
from wineroutes.validate.producer import clean_producer_name, validate_producer_name

CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}

# Importer books must not invent a state distributor unless the source
# explicitly names one (evidence_kind=state_book or portfolio_upload).
IMPORTER_ONLY_KINDS = {"importer_book", "inferred"}


@dataclass
class Candidate:
    producer_name: str
    country: Optional[str] = None
    region: Optional[str] = None
    importer_name: Optional[str] = None
    state: Optional[str] = None
    distributor_name: Optional[str] = None
    confidence: str = "medium"
    source_url: Optional[str] = None
    source_name: str = "unknown"
    notes: Optional[str] = None
    evidence_kind: str = "importer_book"
    needs_review: int = 0
    allow_single_word: bool = False
    importer_website: Optional[str] = None


@dataclass
class WriteResult:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    rejected: int = 0
    rejected_names: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    producer_ids: list = field(default_factory=list)


class NameIndex:
    """In-memory producer lookup so we do not scan the table per insert."""

    def __init__(self, conn):
        self.by_norm: dict[str, str] = {}
        for p in conn.execute("SELECT producer_id, producer_name, producer_name_alt FROM producers"):
            self.by_norm[normalize_name(p["producer_name"])] = p["producer_id"]
            for alt in (p["producer_name_alt"] or "").split(","):
                if alt.strip():
                    self.by_norm[normalize_name(alt)] = p["producer_id"]
        try:
            for a in conn.execute(
                "SELECT alias_norm, canonical_id FROM entity_aliases "
                "WHERE entity_type='producer' AND canonical_id IS NOT NULL"
            ):
                self.by_norm[a["alias_norm"]] = a["canonical_id"]
        except Exception:
            pass

    def find(self, name: str) -> Optional[str]:
        return self.by_norm.get(normalize_name(name))

    def add(self, name: str, producer_id: str) -> None:
        self.by_norm[normalize_name(name)] = producer_id


def _ensure_importer(conn, name: str, website: Optional[str] = None) -> str:
    canon = canonicalize_org(name, "importer")
    row = conn.execute(
        "SELECT importer_id FROM importers WHERE LOWER(importer_name) = ?",
        (normalize_name(canon),),
    ).fetchone()
    if row:
        return row["importer_id"]
    iid = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO importers (importer_id, importer_name, importer_website) VALUES (?,?,?)",
        (iid, canon, website),
    )
    return iid


def _ensure_distributor(conn, name: str, state: str) -> None:
    """Make sure the org exists in the distributors registry (name only)."""
    if not name or not state:
        return
    row = conn.execute(
        "SELECT distributor_id FROM distributors WHERE LOWER(distributor_name)=? AND state=?",
        (normalize_name(name), state),
    ).fetchone()
    if row:
        return
    conn.execute(
        "INSERT INTO distributors (distributor_id, distributor_name, state) VALUES (?,?,?)",
        (str(uuid.uuid4()), name, state),
    )


def _upsert_producer(conn, index: NameIndex, cand: Candidate) -> Optional[str]:
    cleaned = clean_producer_name(cand.producer_name)
    if not validate_producer_name(cleaned, allow_single_word=cand.allow_single_word):
        return None
    region, country = canonical_region_label(cand.region, cand.country)
    existing = index.find(cleaned)
    if existing:
        if country or region:
            conn.execute(
                """UPDATE producers SET
                    producer_country = COALESCE(producer_country, ?),
                    producer_region = COALESCE(producer_region, ?),
                    updated_at = datetime('now')
                   WHERE producer_id = ?""",
                (country, region, existing),
            )
        return existing
    pid = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) "
        "VALUES (?,?,?,?)",
        (pid, cleaned, country, region),
    )
    index.add(cleaned, pid)
    return pid


def _apply_distribution(conn, pid: str, cand: Candidate, importer_id: Optional[str]) -> str:
    state = (cand.state or "FL").upper()
    dist_name = cand.distributor_name
    if cand.evidence_kind in IMPORTER_ONLY_KINDS:
        dist_name = None
    elif dist_name:
        dist_name = canonicalize_org(dist_name, "distributor", state=state)
        _ensure_distributor(conn, dist_name, state)

    existing = conn.execute(
        "SELECT * FROM distributions WHERE producer_id=? AND state=?",
        (pid, state),
    ).fetchone()
    today = date.today().isoformat()

    if existing:
        new_rank = CONFIDENCE_RANK.get(cand.confidence, 0)
        old_rank = CONFIDENCE_RANK.get(existing["confidence"], 0)
        if new_rank > old_rank:
            conn.execute(
                """UPDATE distributions SET
                    importer_id=COALESCE(?, importer_id),
                    distributor_name=?,
                    confidence=?, source_url=?, source_name=?,
                    last_verified=?, notes=?, needs_review=?,
                    updated_at=datetime('now')
                   WHERE dist_id=?""",
                (
                    importer_id, dist_name, cand.confidence,
                    cand.source_url, cand.source_name, today,
                    cand.notes, cand.needs_review, existing["dist_id"],
                ),
            )
            return "updated"
        # Fill nulls without clobbering a stronger assignment
        conn.execute(
            """UPDATE distributions SET
                importer_id=COALESCE(importer_id, ?),
                distributor_name=COALESCE(distributor_name, ?),
                updated_at=datetime('now')
               WHERE dist_id=?""",
            (importer_id, dist_name, existing["dist_id"]),
        )
        return "skipped"

    did = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO distributions
           (dist_id, producer_id, importer_id, state, distributor_name,
            confidence, source_url, source_name, last_verified, needs_review, notes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            did, pid, importer_id, state, dist_name,
            cand.confidence, cand.source_url, cand.source_name,
            today, cand.needs_review, cand.notes,
        ),
    )
    return "added"


def write_candidates(conn, candidates: Iterable[Candidate], *, source_id: str) -> WriteResult:
    """Insert/update/reject a batch inside one transaction."""
    result = WriteResult()
    index = NameIndex(conn)
    try:
        for cand in candidates:
            if cand.source_name == "unknown":
                cand.source_name = source_id
            pid = _upsert_producer(conn, index, cand)
            if not pid:
                result.rejected += 1
                result.rejected_names.append(cand.producer_name)
                continue
            result.producer_ids.append(pid)
            importer_id = None
            if cand.importer_name:
                importer_id = _ensure_importer(conn, cand.importer_name, cand.importer_website)
            if cand.state or cand.distributor_name or importer_id:
                action = _apply_distribution(conn, pid, cand, importer_id)
                if action == "added":
                    result.added += 1
                elif action == "updated":
                    result.updated += 1
                else:
                    result.skipped += 1
            else:
                result.skipped += 1
        conn.commit()
    except Exception as exc:
        conn.rollback()
        result.errors.append(str(exc))
        raise
    return result

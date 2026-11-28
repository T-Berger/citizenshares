"""Publish a wallet-free timeline of verified local-chain agreement decisions."""

import hashlib
import json
import re
import secrets
import sqlite3
from datetime import UTC, datetime

from werkzeug.security import check_password_hash, generate_password_hash

from . import local_chain
from .offer_repository import OfferRepository, Record, encode_record

SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_agreements (
    project_id TEXT PRIMARY KEY, initial_version INTEGER NOT NULL, terms_hash TEXT NOT NULL,
    seed TEXT NOT NULL, issuer_key TEXT NOT NULL, reviewer_key TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS practice_decisions (
    id INTEGER PRIMARY KEY, project_id TEXT NOT NULL REFERENCES practice_agreements(project_id),
    reference TEXT NOT NULL, version INTEGER NOT NULL, kind TEXT NOT NULL,
    subject TEXT NOT NULL, entry TEXT NOT NULL, UNIQUE(project_id, reference)
);
"""
ISSUER = {"submit", "amend", "dispute"}
REVIEWER = {"accept", "return", "resolve"}
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")


def terms_digest(terms: Record) -> str:
    """Fingerprint the version as served by the canonical, sorted JSON representation."""
    return "0x" + hashlib.sha256(encode_record(terms).encode()).hexdigest()


def configure(db: sqlite3.Connection, terms: Record, issuer_key: str, reviewer_key: str) -> None:
    if min(len(issuer_key), len(reviewer_key)) < 16 or issuer_key == reviewer_key:
        raise ValueError("Use distinct issuer and reviewer keys of at least 16 characters.")
    if db.execute(
        "SELECT 1 FROM practice_agreements WHERE project_id=?", (terms["project_id"],)
    ).fetchone():
        raise ValueError("The issuer and reviewer are already appointed for this project.")
    db.execute(
        "INSERT INTO practice_agreements VALUES (?,?,?,?,?,?)",
        (
            terms["project_id"],
            terms["version"],
            terms_digest(terms),
            secrets.token_hex(32),
            generate_password_hash(issuer_key),
            generate_password_hash(reviewer_key),
        ),
    )


def timeline(db: sqlite3.Connection, project: str) -> list[Record]:
    return [
        json.loads(row[0])
        for row in db.execute(
            "SELECT entry FROM practice_decisions WHERE project_id=? ORDER BY id", (project,)
        )
    ]


def approved_decision(
    db: sqlite3.Connection, project: str, version: int, decision_ref: str
) -> bool:
    result = db.execute(
        """
        SELECT kind FROM practice_decisions WHERE project_id=? AND version=? AND reference=?
        """,
        (project, version, decision_ref),
    ).fetchone()
    if not result or result[0] != "accept":
        return False
    dispute = db.execute(
        """
        SELECT kind FROM practice_decisions WHERE project_id=? AND subject=?
        AND kind IN ('dispute','resolve') ORDER BY id DESC LIMIT 1
        """,
        (project, decision_ref),
    ).fetchone()
    return not dispute or dispute[0] == "resolve"


def publish(
    db: sqlite3.Connection,
    repository: OfferRepository,
    project: str,
    version: int,
    key: str,
    kind: str,
    reference: str,
    note: str,
    subject: str = "",
    evidence: str = "",
) -> Record:
    agreement = db.execute(
        "SELECT * FROM practice_agreements WHERE project_id=?", (project,)
    ).fetchone()
    if not agreement or kind not in ISSUER | REVIEWER:
        raise ValueError("Choose a configured practice agreement and a supported action.")
    role = "Issuer" if kind in ISSUER else "Reviewer"
    if not key or not check_password_hash(agreement[role.lower() + "_key"], key):
        raise ValueError("This action requires the appointed " + role.lower() + ".")
    if not REF.fullmatch(reference) or not note.strip() or len(note) > 400:
        raise ValueError("Provide a unique public reference and a short publishable explanation.")
    if kind in {"dispute", "resolve"}:
        target = db.execute(
            "SELECT version,kind FROM practice_decisions WHERE project_id=? AND reference=?",
            (project, subject),
        ).fetchone()
        if not target or target[0] != version or target[1] not in {"accept", "return"}:
            raise ValueError("Identify a published review decision for this terms version.")
    elif subject:
        raise ValueError("A decision reference applies to a dispute or its resolution.")
    if (kind == "submit" and not re.fullmatch(r"[0-9a-f]{64}", evidence)) or (
        kind != "submit" and evidence
    ):
        raise ValueError("Supply a lowercase SHA-256 fingerprint only when submitting evidence.")
    terms = repository.offer(project, str(version))
    if terms is None:
        raise ValueError("Choose the published terms version that was reviewed.")
    fields = dict(
        reference=reference,
        version=version,
        role=role,
        kind=kind,
        subject=subject,
        evidence=evidence,
        reason=note.strip(),
        terms_hash=terms_digest(terms),
    )
    entries = timeline(db, project)
    previous = next((e for e in entries if e["reference"] == reference), None)
    if previous:
        if any(previous[k] != v for k, v in fields.items()):
            raise ValueError("This public reference already identifies another decision.")
        return previous
    if kind in {"accept", "return"}:
        submitted = next(
            (
                item
                for item in reversed(entries)
                if item["kind"] == "submit" and item["version"] == version
            ),
            None,
        )
        if submitted is None:
            raise ValueError("Submit evidence for this agreement version before reviewing it.")
        fields["submission"] = submitted["reference"]
        fields["reviewed_fingerprint"] = submitted["evidence"]
    if kind == "amend":
        fields["predecessor"] = next(
            (item["version"] for item in reversed(entries) if item["kind"] == "amend"),
            agreement["initial_version"],
        )
    payload = {
        "project": project,
        "version": agreement["initial_version"],
        "terms": agreement["terms_hash"],
        "seed": agreement["seed"],
        "entries": [*entries, fields],
    }
    tx = local_chain.execute("agreement-chain.mjs", payload)
    entry = {
        **fields,
        "transaction": tx["hash"],
        "block": tx["block"],
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    db.execute(
        "INSERT INTO practice_decisions (project_id,reference,version,kind,subject,entry) "
        "VALUES (?,?,?,?,?,?)",
        (project, reference, version, kind, subject, json.dumps(entry)),
    )
    return entry

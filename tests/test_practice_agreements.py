import hashlib
from pathlib import Path

import pytest
from werkzeug.test import Client

from citizienshares import practice_agreements
from citizienshares.accounts import account_database
from citizienshares.map_server import create_app, offer_repository


def test_review_history_is_public_and_versioned_with_distinct_roles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    repo = offer_repository()
    terms = repo.offer("mill-roof", "1")
    assert terms is not None
    issuer = "fictional issuer test-role"
    reviewer = "fictional independent reviewer"
    evidence = hashlib.sha256(b"Fictional inspection report").hexdigest()
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        practice_agreements.configure(db, terms, issuer, reviewer)

        def record(
            key: str, kind: str, ref: str, note: str, subject: str = "", version: int = 1
        ) -> dict[str, object]:
            return practice_agreements.publish(
                db,
                repo,
                "mill-roof",
                version,
                key,
                kind,
                ref,
                note,
                subject,
                evidence if kind == "submit" else "",
            )

        record(issuer, "submit", "inspection", "Roof inspection supplied.")
        with pytest.raises(ValueError, match="appointed reviewer"):
            record(issuer, "accept", "self-review", "Accept the inspection.")
        record(reviewer, "return", "review1", "Supply the meter reading.")
        record(issuer, "submit", "revised", "Meter reading supplied.")
        accepted = record(reviewer, "accept", "review2", "Commissioning accepted.")
        assert record(reviewer, "accept", "review2", "Commissioning accepted.") == accepted
        assert practice_agreements.approved_decision(db, "mill-roof", 1, "review2")
        record(issuer, "dispute", "question", "Verify the meter calibration.", "review2")
        assert not practice_agreements.approved_decision(db, "mill-roof", 1, "review2")
        record(reviewer, "resolve", "resolved", "Calibration verified.", "review2")
        record(issuer, "amend", "terms2", "Apply the next published edition.", version=2)
    client = Client(create_app())
    assert client.get("/projects/mill-roof/agreement").status_code == 200
    records = client.get("/api/v1/projects/mill-roof/agreement").get_json()["decisions"]
    assert [r["kind"] for r in records] == [
        "submit",
        "return",
        "submit",
        "accept",
        "dispute",
        "resolve",
        "amend",
    ]
    assert records[0]["terms_hash"] == practice_agreements.terms_digest(terms)
    assert records[3]["submission"] == "revised" and records[3]["reviewed_fingerprint"] == evidence
    assert records[6]["predecessor"] == 1
    assert len({r["transaction"] for r in records}) == 7
    assert all("seed" not in r and "issuer_key" not in r for r in records)

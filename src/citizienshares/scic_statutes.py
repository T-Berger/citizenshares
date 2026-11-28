"""Versioned statutes, designated reviews and references to externally signed copies."""

import hashlib
import sqlite3

from .coop_records import CANDIDATES, fields, timestamp
from .participation import Result

SCHEMA = """
CREATE TABLE IF NOT EXISTS scic_statutes (
    project TEXT NOT NULL REFERENCES coop_projects(id), version INTEGER NOT NULL,
    title TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL,
    author INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL,
    reviewer INTEGER REFERENCES users(id), decision TEXT CHECK(decision IN ('approved','returned')),
    review_note TEXT, reviewed_at TEXT, signature_ref TEXT, recorded_at TEXT,
    recorder INTEGER REFERENCES users(id), PRIMARY KEY(project, version)
);
"""

SUMMARY = """
SELECT s.version,s.title,s.digest,a.username AS author,s.created_at,r.username AS reviewer,
       s.decision,s.review_note,s.reviewed_at,s.signature_ref,s.recorded_at,w.username AS recorder
FROM scic_statutes s JOIN users a ON a.id=s.author LEFT JOIN users r ON r.id=s.reviewer
LEFT JOIN users w ON w.id=s.recorder WHERE s.project=?
"""


def _publish(
    db: sqlite3.Connection, project: str, user: int, data: dict[str, object], now: int
) -> Result:
    base_version = data.get("base_version")
    if type(base_version) is not int or not 0 <= base_version < 999_999_999:
        raise ValueError("Use the most recent statute version as the starting point.")
    content = fields(
        {key: value for key, value in data.items() if key != "base_version"},
        {"title": (1, 160), "body": (1, 32_000), "reviewer": (0, 32)},
    )
    reviewer_id = None
    if content["reviewer"]:
        reviewer = db.execute(
            CANDIDATES + " AND u.username=?", (project, project, content["reviewer"])
        ).fetchone()
        if reviewer is None or reviewer["id"] == user:
            raise ValueError("Choose a different current project participant to review this draft.")
        reviewer_id = reviewer["id"]
    version = base_version + 1
    row = db.execute(
        "SELECT title,body,reviewer FROM scic_statutes WHERE project=? AND version=?",
        (project, version),
    ).fetchone()
    if row is not None:
        if tuple(row) == (content["title"], content["body"], reviewer_id):
            return {"version": version}, 200
        return {"error": "A newer version was saved. Review it before adding your draft."}, 409
    latest = db.execute(
        "SELECT COALESCE(MAX(version),0) FROM scic_statutes WHERE project=?", (project,)
    ).fetchone()[0]
    if latest != base_version:
        return {"error": "Refresh the version history before adding this draft."}, 409
    digest = hashlib.sha256(content["body"].encode()).hexdigest()
    db.execute(
        """INSERT INTO scic_statutes
           (project,version,title,body,digest,author,created_at,reviewer)
           VALUES (?,?,?,?,?,?,?,?)""",
        (
            project,
            version,
            content["title"],
            content["body"],
            digest,
            user,
            timestamp(now),
            reviewer_id,
        ),
    )
    return {"version": version}, 201


def _decision(
    db: sqlite3.Connection,
    project: str,
    row: sqlite3.Row,
    user: int,
    data: dict[str, object],
    now: int,
) -> Result:
    if row["reviewer"] != user:
        return {"error": "Only the designated reviewer can record the decision."}, 403
    update = fields(data, {"decision": (1, 8), "note": (1, 300)})
    decision, note = update["decision"], update["note"]
    if decision not in {"approved", "returned"}:
        raise ValueError("Choose approval or return for revision.")
    if row["decision"] == decision and row["review_note"] == note:
        return {"version": row["version"]}, 200
    if row["decision"] or row["signature_ref"] or row["superseded"]:
        return {"error": "This edition is closed for review. Open the current draft."}, 409
    db.execute(
        """UPDATE scic_statutes SET decision=?,review_note=?,reviewed_at=?
           WHERE project=? AND version=?""",
        (decision, note, timestamp(now), project, row["version"]),
    )
    return {"version": row["version"]}, 200


def handle(
    db: sqlite3.Connection,
    project: sqlite3.Row,
    user: sqlite3.Row,
    edition: str | None,
    action: str | None,
    method: str,
    data: dict[str, object],
    now: int,
) -> Result:
    key = project["id"]
    manager = project["role"] == "manager"
    if method in {"GET", "HEAD"}:
        if edition is None:
            versions = [dict(r) for r in db.execute(SUMMARY + " ORDER BY s.version DESC", (key,))]
            result: dict[str, object] = {"versions": versions}
            if manager:
                result["reviewers"] = [
                    r["username"]
                    for r in db.execute(
                        CANDIDATES + " AND u.id!=? ORDER BY u.username", (key, key, user["id"])
                    )
                ]
            return result, 200
        row = db.execute(
            "SELECT body FROM scic_statutes WHERE project=? AND version=?", (key, int(edition))
        ).fetchone()
        if row is None:
            return {"error": "Statute edition not found."}, 404
        return {"body": row["body"], "version": int(edition)}, 200

    if action != "review" and not manager:
        return {"error": "Only the project manager can record statutes or a signed copy."}, 403
    if edition is None:
        return _publish(db, key, user["id"], data, now)
    row = db.execute(
        """SELECT s.*, EXISTS(SELECT 1 FROM scic_statutes newer
               WHERE newer.project=s.project AND newer.version>s.version) AS superseded
           FROM scic_statutes s WHERE project=? AND version=?""",
        (key, int(edition)),
    ).fetchone()
    if row is None:
        return {"error": "Statute edition not found."}, 404
    if action == "review":
        return _decision(db, key, row, user["id"], data, now)
    reference = fields(data, {"reference": (1, 300)})["reference"]
    if reference == row["signature_ref"]:
        return {"version": row["version"]}, 200
    if (
        row["signature_ref"]
        or row["superseded"]
        or (row["reviewer"] and row["decision"] != "approved")
    ):
        return {"error": "Use the current edition and complete any assigned review first."}, 409
    db.execute(
        """UPDATE scic_statutes SET signature_ref=?,recorder=?,recorded_at=?
           WHERE project=? AND version=?""",
        (reference, user["id"], timestamp(now), key, row["version"]),
    )
    return {"version": row["version"]}, 200

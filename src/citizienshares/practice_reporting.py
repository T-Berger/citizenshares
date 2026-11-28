"""Private fictional holder statements and public, aggregate project reporting."""

import json
import sqlite3
from datetime import UTC, date, datetime
from urllib.parse import quote

from . import practice_agreements, practice_register
from .offer_repository import OfferRepository, Record, positive_integer
from .practice_payments import IDENTIFIER

VISIBILITY_SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_public_investors (
    project_id TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY (project_id, user_id)
);
"""

CONTACT = {"desk": "Village Funding Desk simulator", "email": "complaints@village-funding.example"}
NOTICE_FIELDS = {
    "operating": {
        "published_on",
        "period_start",
        "period_end",
        "forecast_kwh",
        "actual_kwh",
        "decision_ref",
    },
    "distribution": {"declared_on", "per_share_minor"},
    "meeting": {"notice_date", "meeting_date", "record_date", "instructions"},
}


def _date(value: object) -> date:
    if not isinstance(value, str):
        raise ValueError("Use a calendar date in YYYY-MM-DD format.")
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Use a calendar date in YYYY-MM-DD format.")
    return parsed


def publish(
    db: sqlite3.Connection,
    terms: Record,
    key: str,
    kind: str,
    reference: str,
    details: Record,
    now: int,
) -> Record:
    """Record one dated issuer notice supplied to the designated practice registrar."""
    practice_register.authorize(db, terms, key)
    if (
        kind not in NOTICE_FIELDS
        or set(details) != NOTICE_FIELDS[kind]
        or not IDENTIFIER.fullmatch(reference)
    ):
        raise ValueError("Provide the fields and reference for this type of issuer record.")
    published = dict(details)
    if kind == "meeting":
        published.update(share_class=terms["share_class"], voting=terms["voting"])
    payload = json.dumps(published, sort_keys=True, allow_nan=False)
    identity = (terms["project_id"], terms["offer_id"], kind, reference)
    existing = db.execute(
        """SELECT version, notice FROM practice_shareholder_notices
           WHERE project_id=? AND offer_id=? AND kind=? AND reference=?""",
        identity,
    ).fetchone()
    if existing is not None:
        if tuple(existing) != (terms["version"], payload):
            raise ValueError(
                "The notice reference already identifies a different published record."
            )
        return {"kind": kind, "reference": reference}
    today = datetime.fromtimestamp(now, UTC).date()
    if kind == "operating":
        if not (
            _date(details["period_start"])
            <= _date(details["period_end"])
            <= _date(details["published_on"])
            <= today
        ):
            raise ValueError("Specify a completed reporting period and a dated publication.")
        for field in ("actual_kwh", "forecast_kwh"):
            if type(details[field]) is not int or not 0 <= details[field] < 2**53:
                raise ValueError("Enter actual and forecast generation as whole, nonnegative kWh.")
        decision = details["decision_ref"]
        if not isinstance(decision, str) or not practice_agreements.approved_decision(
            db, terms["project_id"], terms["version"], decision
        ):
            raise ValueError("The report needs an accepted commissioning decision for these terms.")
    elif kind == "distribution":
        if _date(details["declared_on"]) > today or not positive_integer(
            details["per_share_minor"]
        ):
            raise ValueError(
                "Enter a dated issuer declaration and a positive EUR amount per share."
            )
    elif not (
        _date(details["notice_date"]) <= today
        and _date(details["notice_date"]) <= _date(details["meeting_date"])
        and _date(details["record_date"]) <= _date(details["meeting_date"])
        and isinstance(details["instructions"], str)
        and 0 < len(details["instructions"].strip()) <= 2000
    ):
        raise ValueError(
            "Enter the notice, meeting and record dates and the issuer's voting instructions."
        )
    db.execute(
        """INSERT INTO practice_shareholder_notices
           (project_id, offer_id, kind, reference, version, notice) VALUES (?,?,?,?,?,?)""",
        (*identity, terms["version"], payload),
    )
    return {"kind": kind, "reference": reference}


def _notices(db: sqlite3.Connection, project_id: str) -> list[Record]:
    notices: list[Record] = []
    for row in db.execute(
        """SELECT offer_id, version, kind, reference, notice FROM practice_shareholder_notices
           WHERE project_id=? ORDER BY rowid DESC""",
        (project_id,),
    ):
        item = json.loads(row["notice"])
        item.update(
            offer_id=row["offer_id"],
            version=row["version"],
            kind=row["kind"],
            reference=row["reference"],
        )
        if row["kind"] == "operating":
            item["evidence_url"] = (
                f"/projects/{quote(project_id, safe='')}/agreement"
                f"#decision-{quote(item['decision_ref'], safe='')}"
            )
        notices.append(item)
    return notices


def issued_for_receipt(db: sqlite3.Connection, reference: str) -> int | None:
    instruction = "issue:" + reference
    units: int | None = db.execute(
        """SELECT SUM(CASE kind WHEN 'issue' THEN units ELSE -units END)
           FROM practice_register_entries WHERE instruction=? OR corrects=?""",
        (instruction, instruction),
    ).fetchone()[0]
    return units


def holdings(db: sqlite3.Connection, user_id: int) -> Record:
    positions = []
    rows = db.execute(
        """SELECT m.project_id, m.offer_id, m.version, SUM(m.units) units,
                  c.class_name, c.issuer, t.voting, t.project_name
           FROM practice_register_movements m
           JOIN practice_share_classes c USING(project_id,offer_id)
           JOIN practice_statement_terms t USING(project_id,offer_id,version)
           WHERE m.user_id=? GROUP BY m.project_id, m.offer_id, m.version
           ORDER BY t.project_name, m.version""",
        (user_id,),
    ).fetchall()
    for row in rows:
        project, offer, version = row["project_id"], row["offer_id"], row["version"]
        evidence = db.execute(
            """SELECT units, checked_at FROM practice_issuer_balances
               WHERE project_id=? AND offer_id=? AND user_id=?""",
            (project, offer, user_id),
        ).fetchone()
        total = practice_register.balance(db, {"project_id": project, "offer_id": offer}, user_id)
        matched = evidence is not None and evidence["units"] == total
        # The class and accepted edition follow a transfer; escrow and estimates never enter here.
        first_issue = db.execute(
            """SELECT MIN(entered_at) FROM practice_register_entries
               WHERE project_id=? AND offer_id=? AND version=? AND kind='issue'""",
            (project, offer, version),
        ).fetchone()[0]
        allotments = [
            dict(entry)
            for entry in db.execute(
                """SELECT a.reference, a.units, e.entered_at issued_at
               FROM practice_register_entries e JOIN practice_allotments a
               ON e.instruction = 'issue:' || a.reference
               WHERE e.destination=? AND e.project_id=? AND e.offer_id=? AND e.version=?
               ORDER BY e.id""",
                (user_id, project, offer, version),
            )
        ]
        movements = [
            dict(entry)
            for entry in db.execute(
                """SELECT instruction, kind, corrects, entered_at,
                      CASE WHEN destination=? THEN units ELSE -units END AS change_units
               FROM practice_register_entries WHERE project_id=?
               AND offer_id=? AND version=? AND kind!='issue' AND (destination=? OR source=?)
               ORDER BY id""",
                (user_id, project, offer, version, user_id, user_id),
            )
        ]
        notices = [item for item in _notices(db, project) if item["offer_id"] == offer]
        archived_url = f"/projects/{quote(project, safe='')}/offer?version={version}"
        positions.append(
            {
                "project_id": project,
                "project_name": row["project_name"],
                "offer_id": offer,
                "version": version,
                "issuer": row["issuer"],
                "share_class": row["class_name"],
                "status": "confirmed" if matched else "awaiting_reconciliation",
                "units": row["units"] if matched else None,
                "issued_at": first_issue,
                "archived_terms_url": archived_url,
                "allotments": allotments if matched else [],
                "movements": movements if matched else [],
                "voting": row["voting"],
                "notices": notices,
                "complaints": {**CONTACT, "reference": f"H-{user_id}-{project}-{version}"},
            }
        )
    return {"holdings": positions}


def investor_visibility(db: sqlite3.Connection, user_id: int) -> Record:
    rows = db.execute(
        """WITH latest AS (
               SELECT MAX(id) AS id FROM practice_receipts WHERE user_id=? GROUP BY project_id
           )
           SELECT r.project_id, r.project_name, v.user_id IS NOT NULL AS public
           FROM latest JOIN practice_receipts r USING (id)
           LEFT JOIN practice_public_investors v USING (project_id, user_id)
           ORDER BY r.project_name COLLATE NOCASE, r.project_id""",
        (user_id,),
    )
    return {"projects": [dict(row) | {"public": bool(row["public"])} for row in rows]}


def set_investor_visibility(
    db: sqlite3.Connection, user_id: int, project_id: str, data: dict[str, object]
) -> tuple[Record, int]:
    public = data.get("public")
    if set(data) != {"public"} or not isinstance(public, bool):
        return {"error": "Choose whether to share your username for this project."}, 400
    if public:
        receipt = db.execute(
            "SELECT 1 FROM practice_receipts WHERE project_id=? AND user_id=? LIMIT 1",
            (project_id, user_id),
        ).fetchone()
        if receipt is None:
            return {"error": "Confirm a practice subscription to this project first."}, 409
        db.execute(
            "INSERT OR IGNORE INTO practice_public_investors(project_id, user_id) VALUES (?,?)",
            (project_id, user_id),
        )
    else:
        db.execute(
            "DELETE FROM practice_public_investors WHERE project_id=? AND user_id=?",
            (project_id, user_id),
        )
    return {"project_id": project_id, "public": public}, 200


def _offer_progress(db: sqlite3.Connection, terms: Record, archived: list[Record]) -> Record:
    eligible = """FROM practice_receipts r LEFT JOIN practice_withdrawals w USING (reference)
                  WHERE r.project_id=? AND r.offer_id=? AND r.version=? AND w.reference IS NULL
                    AND substr(r.confirmed_at, 1, 10) BETWEEN ? AND ?"""
    edition = (
        terms["project_id"],
        terms["offer_id"],
        terms["version"],
        terms["published_on"],
        terms["closes_on"],
    )
    committed = db.execute(f"SELECT COALESCE(SUM(r.amount_minor), 0) {eligible}", edition)
    committed_minor = committed.fetchone()[0]
    current = next((row for row in archived if row["version"] == terms["version"]), None)
    today = datetime.now(UTC).date().isoformat()
    if current:
        status = current["decision"]
    elif today < terms["published_on"]:
        status = "upcoming"
    elif today > terms["closes_on"]:
        status = "awaiting_closing"
    else:
        status = "open"
    investors = []
    if status in {"open", "awaiting_closing", "successful"}:
        args: tuple[object, ...]
        if status == "successful":
            members = """SELECT r.user_id FROM practice_allotments a
                         JOIN practice_receipts r USING (reference)
                         WHERE a.project_id=? AND r.offer_id=? AND a.version=? AND a.units>0"""
            args = edition[:3]
        else:
            members, args = f"SELECT r.user_id {eligible}", edition
        investors = [
            {"username": row[0]}
            for row in db.execute(
                f"""SELECT u.username FROM practice_public_investors v
                    JOIN users u ON u.id=v.user_id
                    WHERE v.project_id=? AND v.user_id IN ({members})
                    ORDER BY u.username COLLATE NOCASE""",
                (terms["project_id"], *args),
            )
        ]
    return {
        "offer_id": terms["offer_id"],
        "version": terms["version"],
        "unit_price_minor": terms["unit_price_minor"],
        "target_minor": terms["target_minor"],
        "committed_minor": committed_minor,
        "proceeds_minor": current["proceeds_minor"] if current else None,
        "status": status,
        "public_investors": investors,
    }


def public_reporting(
    db: sqlite3.Connection, repository: OfferRepository, project_id: str
) -> tuple[Record, int]:
    if not repository.has_project(project_id):
        return {"error": "Project not found."}, 404
    archived = [
        json.loads(row[0])
        for row in db.execute(
            "SELECT summary FROM practice_closings WHERE project_id=? ORDER BY version",
            (project_id,),
        )
    ]
    committed, withdrawn = db.execute(
        """SELECT COALESCE(SUM(r.amount_minor), 0),
                  COALESCE(SUM(CASE WHEN w.reference IS NOT NULL THEN r.amount_minor END), 0)
           FROM practice_receipts r LEFT JOIN practice_withdrawals w USING (reference)
           WHERE r.project_id=?""",
        (project_id,),
    ).fetchone()
    units = db.execute(
        "SELECT COALESCE(SUM(units),0) FROM practice_register_movements WHERE project_id=?",
        (project_id,),
    ).fetchone()[0]
    terms = repository.offer(project_id)
    return {
        "project_id": project_id,
        "currency": "EUR",
        "has_offer": terms is not None,
        "current_offer": _offer_progress(db, terms, archived) if terms else None,
        "committed_minor": committed,
        "withdrawn_minor": withdrawn,
        "proceeds_minor": sum(x["proceeds_minor"] for x in archived),
        "issued_units": units,
        "notices": _notices(db, project_id),
        "complaints": CONTACT,
    }, 200

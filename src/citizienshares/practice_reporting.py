"""Private fictional holder statements and public, aggregate project reporting."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path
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


def public_investor_rows(
    db: sqlite3.Connection, offers: list[Record], *, user_id: int | None = None
) -> list[sqlite3.Row]:
    """Return the state and eligible public participants for each supplied offer edition.

    An edition without a matching public participant has one row with a null username.
    """
    if not offers:
        return []
    fields = ("project_id", "offer_id", "version", "published_on", "closes_on")
    editions = [{key: offer[key] for key in fields} for offer in offers]
    resident_filter = "AND v.user_id = :resident" if user_id is not None else ""
    return db.execute(
        f"""WITH terms AS (
                SELECT json_extract(value, '$.project_id') AS project_id,
                       json_extract(value, '$.offer_id') AS offer_id,
                       json_extract(value, '$.version') AS version,
                       json_extract(value, '$.published_on') AS published_on,
                       json_extract(value, '$.closes_on') AS closes_on FROM json_each(:editions)
            ), editions AS (
                SELECT t.*, CASE WHEN c.summary IS NOT NULL
                                 THEN json_extract(c.summary, '$.decision')
                                 WHEN t.published_on > :today THEN 'upcoming'
                                 WHEN t.closes_on < :today THEN 'awaiting_closing'
                                 ELSE 'open' END AS status
                FROM terms t LEFT JOIN practice_closings c USING (project_id, version)
            ), participants AS (
                SELECT e.project_id, u.username
                FROM editions e JOIN practice_public_investors v USING (project_id)
                JOIN users u ON u.id = v.user_id {resident_filter}
                WHERE (
                    (e.status IN ('open', 'awaiting_closing') AND EXISTS (
                        SELECT 1 FROM practice_receipts r
                        LEFT JOIN practice_withdrawals w USING (reference)
                        WHERE r.user_id = v.user_id AND r.project_id = e.project_id
                          AND r.offer_id = e.offer_id AND r.version = e.version
                          AND w.reference IS NULL AND substr(r.confirmed_at, 1, 10)
                              BETWEEN e.published_on AND e.closes_on
                    )) OR (e.status = 'successful' AND EXISTS (
                        SELECT 1 FROM practice_allotments a
                        JOIN practice_receipts r USING (reference)
                        WHERE r.user_id = v.user_id AND a.project_id = e.project_id
                          AND r.offer_id = e.offer_id AND a.version = e.version AND a.units > 0
                    ))
                )
            )
            SELECT e.project_id, e.status, p.username FROM editions e
            LEFT JOIN participants p USING (project_id)
            ORDER BY e.project_id, p.username COLLATE NOCASE""",
        {
            "editions": json.dumps(editions),
            "today": datetime.now(UTC).date().isoformat(),
            "resident": user_id,
        },
    ).fetchall()


def _offer_progress(db: sqlite3.Connection, terms: Record) -> Record:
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
    current = db.execute(
        "SELECT json_extract(summary, '$.proceeds_minor') FROM practice_closings "
        "WHERE project_id=? AND version=?",
        (terms["project_id"], terms["version"]),
    ).fetchone()
    participants = public_investor_rows(db, [terms])
    return {
        "offer_id": terms["offer_id"],
        "version": terms["version"],
        "unit_price_minor": terms["unit_price_minor"],
        "target_minor": terms["target_minor"],
        "committed_minor": committed_minor,
        "proceeds_minor": current[0] if current else None,
        "status": participants[0]["status"],
        "public_investors": [
            {"username": row["username"]} for row in participants if row["username"] is not None
        ],
    }


# Each archived version has one immutable close, including zero proceeds on a failed close.
CLOSING_TOTALS = """
    SELECT project_id, COUNT(*) AS closing_count,
           SUM(json_extract(summary, '$.proceeds_minor')) AS proceeds_minor
    FROM main.practice_closings
    GROUP BY project_id
"""


def directory_proceeds(path: Path, repository: OfferRepository) -> dict[str, dict[str, int]]:
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        # Version 5 introduced practice closings. Browsing leaves older ledgers untouched.
        if db.execute("PRAGMA main.user_version").fetchone()[0] < 5:
            return {}
        db.execute("ATTACH DATABASE ? AS catalog", (repository.database.as_uri() + "?mode=ro",))
        rows = db.execute(
            f"""SELECT t.project_id, t.closing_count, t.proceeds_minor FROM ({CLOSING_TOTALS}) t
                JOIN catalog.current_offers USING (project_id)"""
        )
        return {
            project_id: {"closing_count": count, "proceeds_minor": proceeds}
            for project_id, count, proceeds in rows
        }


def public_reporting(
    db: sqlite3.Connection, repository: OfferRepository, project_id: str
) -> tuple[Record, int]:
    if not repository.has_project(project_id):
        return {"error": "Project not found."}, 404
    close = db.execute(
        f"SELECT proceeds_minor FROM ({CLOSING_TOTALS}) WHERE project_id=?", (project_id,)
    ).fetchone()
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
        "current_offer": _offer_progress(db, terms) if terms else None,
        "committed_minor": committed,
        "withdrawn_minor": withdrawn,
        "proceeds_minor": close[0] if close else 0,
        "issued_units": units,
        "notices": _notices(db, project_id),
        "complaints": CONTACT,
    }, 200

"""Close fictional offers against archived terms and track simulated provider returns."""

import json
import sqlite3
from datetime import UTC, datetime

from . import practice_payments
from .offer_repository import OfferRepository, Record, positive_integer

SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_closings (
    project_id TEXT NOT NULL, version INTEGER NOT NULL, summary TEXT NOT NULL,
    PRIMARY KEY (project_id, version)
);
CREATE TABLE IF NOT EXISTS practice_allotments (
    reference TEXT PRIMARY KEY NOT NULL REFERENCES practice_receipts(reference),
    project_id TEXT NOT NULL, version INTEGER NOT NULL, units INTEGER NOT NULL,
    amount_minor INTEGER NOT NULL,
    FOREIGN KEY (project_id, version) REFERENCES practice_closings(project_id, version)
);
CREATE INDEX IF NOT EXISTS practice_allotments_by_offer ON practice_allotments(project_id, version);
CREATE TABLE IF NOT EXISTS practice_return_obligations (
    reference TEXT PRIMARY KEY NOT NULL REFERENCES practice_receipts(reference),
    required_minor INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS practice_return_confirmations (
    event_id TEXT PRIMARY KEY NOT NULL, reference TEXT NOT NULL
        REFERENCES practice_return_obligations(reference),
    amount_minor INTEGER NOT NULL, confirmed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS practice_returns_reference ON practice_return_confirmations(reference);
"""
type Result = tuple[Record, int]


def is_closed(db: sqlite3.Connection, project_id: str, version: int) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM practice_closings WHERE project_id = ? AND version = ?",
            (project_id, version),
        ).fetchone()
        is not None
    )


def snapshot(db: sqlite3.Connection, project_id: str, version: int) -> Result:
    row = db.execute(
        "SELECT summary FROM practice_closings WHERE project_id = ? AND version = ?",
        (project_id, version),
    ).fetchone()
    if row is None:
        return {"error": "This practice offer version has no closing decision."}, 404
    return {"closing": json.loads(row[0])}, 200


def allotments(db: sqlite3.Connection, project_id: str, version: int) -> Result:
    result, status = snapshot(db, project_id, version)
    if status != 200:
        return result, status
    summary = result["closing"]
    assert isinstance(summary, dict)
    if summary["decision"] != "successful":
        return {"error": "The unsuccessful practice close has no allotment export."}, 409
    rows = db.execute(
        """SELECT reference, a.units, a.amount_minor FROM practice_allotments a
           JOIN practice_receipts r USING (reference)
           WHERE a.project_id = ? AND a.version = ? ORDER BY r.id""",
        (project_id, version),
    )
    return {
        "project_id": project_id,
        "offer_id": summary["offer_id"],
        "version": version,
        "currency": "EUR",
        "allotments": [dict(row) for row in rows],
    }, 200


def return_state(db: sqlite3.Connection, reference: str) -> dict[str, int]:
    row = db.execute(
        """SELECT required_minor, COALESCE(SUM(c.amount_minor), 0)
           FROM practice_return_obligations o LEFT JOIN practice_return_confirmations c
           USING (reference) WHERE o.reference = ? GROUP BY o.reference""",
        (reference,),
    ).fetchone()
    required, confirmed = row if row is not None else (0, 0)
    return {
        "required_minor": required,
        "confirmed_minor": confirmed,
        "pending_minor": required - confirmed,
    }


def sync_return(db: sqlite3.Connection, reference: str) -> None:
    """Refresh an obligation inside the same transaction as a withdrawal, payment or close."""
    row = db.execute(
        """SELECT r.amount_minor, w.withdrawn_at, c.version AS closed_version,
                  COALESCE(a.amount_minor, 0) AS retained_minor
           FROM practice_receipts r LEFT JOIN practice_withdrawals w USING (reference)
           LEFT JOIN practice_closings c ON c.project_id = r.project_id AND c.version = r.version
           LEFT JOIN practice_allotments a ON a.reference = r.reference WHERE r.reference = ?""",
        (reference,),
    ).fetchone()
    if row is None or (row["closed_version"] is None and row["withdrawn_at"] is None):
        return
    cleared = practice_payments.reconciliation(db, reference, row["amount_minor"])["cleared_minor"]
    state = return_state(db, reference)
    # A later reversal can cancel an outstanding return, but never erase a confirmed one.
    required = max(cleared - row["retained_minor"], state["confirmed_minor"])
    if required != state["required_minor"]:
        db.execute(
            """INSERT INTO practice_return_obligations VALUES (?, ?) ON CONFLICT(reference)
               DO UPDATE SET required_minor = excluded.required_minor""",
            (reference, required),
        )


def confirm_return(db: sqlite3.Connection, data: dict[str, object], now: int) -> Result:
    event, reference, amount = data.get("event_id"), data.get("reference"), data.get("amount_minor")
    if (
        set(data) != {"event_id", "reference", "amount_minor"}
        or not isinstance(event, str)
        or not practice_payments.IDENTIFIER.fullmatch(event)
        or not isinstance(reference, str)
        or not practice_payments.IDENTIFIER.fullmatch(reference)
        or type(amount) is not int
        or not positive_integer(amount)
    ):
        return {
            "error": "Provide a fictional return event ID, receipt and positive EUR cents."
        }, 400
    previous = db.execute(
        "SELECT * FROM practice_return_confirmations WHERE event_id = ?", (event,)
    ).fetchone()
    if previous is not None:
        if (previous["reference"], previous["amount_minor"]) != (reference, amount):
            return {
                "error": "This return event ID already confirms a different practice return."
            }, 409
        return {"return": dict(previous)}, 200
    if not db.execute(
        "SELECT 1 FROM practice_receipts WHERE reference = ?", (reference,)
    ).fetchone():
        return {"error": "Practice receipt not found."}, 404
    sync_return(db, reference)
    if amount != return_state(db, reference)["pending_minor"]:
        return {"error": "Confirm the exact amount still due for this practice return."}, 409
    confirmation = {
        "event_id": event,
        "reference": reference,
        "amount_minor": amount,
        "confirmed_at": datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    db.execute(
        """INSERT INTO practice_return_confirmations
           (event_id, reference, amount_minor, confirmed_at)
           VALUES (:event_id, :reference, :amount_minor, :confirmed_at)""",
        confirmation,
    )
    return {"return": confirmation}, 201


def reserved_units(db: sqlite3.Connection, terms: Record) -> int:
    """A final export reserves its units even while its registrar instruction is in flight."""
    total = 0
    for summary, units in db.execute(
        """SELECT c.summary, SUM(a.units) FROM practice_closings c
           JOIN practice_allotments a USING (project_id, version)
           WHERE c.project_id=? GROUP BY c.version""",
        (terms["project_id"],),
    ):
        edition = json.loads(summary)
        if edition["offer_id"] != terms["offer_id"]:
            continue
        # Earlier snapshots only recorded the stable offer ID. One offer has one issuer/class.
        if (
            edition.get("issuer", terms["issuer"]),
            edition.get("share_class", terms["share_class"]),
        ) != (terms["issuer"], terms["share_class"]):
            raise ValueError("The issuer or share class differs from this offer’s earlier export.")
        total += units
    return total


def _available_capital(db: sqlite3.Connection, terms: Record) -> int:
    price: int = terms["unit_price_minor"]
    ceiling: int = terms["target_minor"] // price
    registered = db.execute(
        "SELECT cap, issuer, class_name FROM practice_share_classes "
        "WHERE project_id=? AND offer_id=?",
        (terms["project_id"], terms["offer_id"]),
    ).fetchone()
    if registered:
        if (registered["issuer"], registered["class_name"]) != (
            terms["issuer"],
            terms["share_class"],
        ):
            raise ValueError(
                "The archived offer does not match the registered issuer and share class."
            )
        ceiling = min(ceiling, registered["cap"])
    return max(0, ceiling - reserved_units(db, terms)) * price


def _eligible_orders(
    db: sqlite3.Connection,
    rows: list[sqlite3.Row],
    terms: Record,
    instant: datetime,
    remaining: int,
) -> list[sqlite3.Row] | None:
    orders = []
    for row in rows:
        if row["withdrawn_at"] is not None or not (
            terms["published_on"] <= row["confirmed_at"][:10] <= terms["closes_on"]
        ):
            continue
        if datetime.fromisoformat(row["withdrawal_deadline"]) > instant:
            return None
        amount = row["amount_minor"]
        if (
            row["offer_id"] != terms["offer_id"]
            or row["currency"] != terms["currency"]
            or row["unit_price_minor"] != terms["unit_price_minor"]
            or row["units"] < terms["minimum_units"]
            or amount != row["units"] * terms["unit_price_minor"]
            or amount > remaining
        ):
            continue
        if practice_payments.reconciliation(db, row["reference"], amount)["status"] == "matched":
            orders.append(row)
            remaining -= amount
    return orders


def close_offer(
    db: sqlite3.Connection, repository: OfferRepository, data: dict[str, object], now: int
) -> Result:
    project_id, version, decision = (
        data.get("project_id"),
        data.get("version"),
        data.get("decision"),
    )
    if (
        set(data) != {"project_id", "version", "decision"}
        or not isinstance(project_id, str)
        or type(version) is not int
        or not positive_integer(version)
        or decision not in ("successful", "unsuccessful")
    ):
        return {"error": "Provide a project, archived version and simulated closing decision."}, 400
    saved, status = snapshot(db, project_id, version)
    if status == 200:
        summary = saved["closing"]
        assert isinstance(summary, dict)
        if summary["decision"] != decision:
            return {"error": "This practice offer version already has a different decision."}, 409
        return saved, 200
    terms = repository.offer(project_id, str(version))
    if terms is None:
        return {"error": "The archived practice offer version could not be found."}, 404
    instant = datetime.fromtimestamp(now, UTC)
    if instant.date().isoformat() <= terms["closes_on"]:
        return {"error": "The archived offer's UTC closing day has not ended."}, 409
    rows = db.execute(
        """SELECT r.*, w.withdrawn_at FROM practice_receipts r
           LEFT JOIN practice_withdrawals w USING (reference)
           WHERE project_id = ? AND version = ? ORDER BY r.id""",
        (project_id, version),
    ).fetchall()
    # The simulator gives whole orders priority in confirmation order, up to the published target.
    try:
        remaining = _available_capital(db, terms)
    except ValueError as conflict:
        if decision == "successful":
            return {"error": str(conflict)}, 409
        remaining = 0
    eligible = _eligible_orders(db, rows, terms, instant, remaining)
    if eligible is None:
        return {"error": "An applicable practice withdrawal period is still open."}, 409
    eligible_minor = sum(row["amount_minor"] for row in eligible)
    reached_minimum = eligible_minor >= terms["minimum_raise_minor"]
    if reached_minimum != (decision == "successful"):
        return {"error": "The simulated decision conflicts with the archived minimum raise."}, 409

    summary = {
        "project_id": project_id,
        "offer_id": terms["offer_id"],
        "issuer": terms["issuer"],
        "share_class": terms["share_class"],
        "version": version,
        "decision": decision,
        "closed_at": instant.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "currency": terms["currency"],
        "unit_price_minor": terms["unit_price_minor"],
        "minimum_raise_minor": terms["minimum_raise_minor"],
        "target_minor": terms["target_minor"],
        "committed_minor": sum(row["amount_minor"] for row in rows),
        "withdrawn_minor": sum(row["amount_minor"] for row in rows if row["withdrawn_at"]),
        "eligible_minor": eligible_minor,
        "proceeds_minor": eligible_minor if reached_minimum else 0,
        "issued_units": 0,
    }
    db.execute(
        "INSERT INTO practice_closings VALUES (?, ?, ?)", (project_id, version, json.dumps(summary))
    )
    if reached_minimum:
        db.executemany(
            "INSERT INTO practice_allotments VALUES (?, ?, ?, ?, ?)",
            [
                (row["reference"], project_id, version, row["units"], row["amount_minor"])
                for row in eligible
            ],
        )
    for row in rows:
        sync_return(db, row["reference"])
    return {"closing": summary}, 201

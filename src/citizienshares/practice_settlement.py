"""Private resident settlement summaries and simulated provider operations."""

import json
import sqlite3
import time

from . import practice_closing, practice_payments, practice_reporting
from .offer_repository import OfferRepository, Record


def history(db: sqlite3.Connection, user_id: int) -> dict[str, object]:
    subscriptions = []
    for row in db.execute(
        "SELECT reference, project_id, version, amount_minor, withdrawn_at FROM practice_receipts "
        "LEFT JOIN practice_withdrawals USING (reference) "
        "WHERE user_id = ? ORDER BY id DESC",
        (user_id,),
    ):
        reference, project, version, expected, withdrawn_at = row
        payment = practice_payments.reconciliation(db, reference, expected)
        result, status = practice_closing.snapshot(db, project, version)
        closing_status = "open"
        if status == 200:
            closing_status = (
                "successful" if result["closing"]["decision"] == "successful" else "failed"
            )
        handoff = "excluded" if withdrawn_at else "pending"
        if closing_status != "open":
            exported = db.execute(
                "SELECT 1 FROM practice_allotments WHERE reference=?", (reference,)
            ).fetchone()
            handoff = "exported" if exported else "excluded"
        returned = practice_closing.return_state(db, reference)
        subscriptions.append(
            {
                "reference": reference,
                "payment_status": payment["status"],
                "cleared_minor": payment["cleared_minor"],
                "closing_status": closing_status,
                "allotted_units": practice_reporting.issued_for_receipt(db, reference),
                "handoff_status": handoff,
                "return_status": "due"
                if returned["pending_minor"]
                else ("confirmed" if returned["confirmed_minor"] else "none"),
                "return_minor": returned["pending_minor"] or returned["confirmed_minor"],
            }
        )
    return {"subscriptions": subscriptions}


def apply_payment(db: sqlite3.Connection, data: Record) -> Record:
    fields = {"reference", "payment_id", "event_id", "kind", "amount_minor", "currency"}
    if set(data) != fields or not all(isinstance(data[k], str) for k in fields - {"amount_minor"}):
        raise ValueError(
            "Supply a receipt reference, payment ID, event ID, kind, amount in cents and currency."
        )
    reference = data["reference"]
    receipt = db.execute(
        "SELECT project_id, version FROM practice_receipts WHERE reference = ?", (reference,)
    ).fetchone()
    if receipt and practice_closing.is_closed(db, *receipt):
        replay = db.execute(
            "SELECT 1 FROM practice_payment_events WHERE event_id = ?", (data["event_id"],)
        ).fetchone()
        if replay is None:
            raise ValueError("This practice edition is closed. Its payment statement is final.")
    event = practice_payments.record_payment(
        db,
        event_id=data["event_id"],
        payment_id=data["payment_id"],
        reference=reference,
        amount_minor=data["amount_minor"],
        currency=data["currency"],
        kind=data["kind"],
    )
    if receipt:
        practice_closing.sync_return(db, reference)
    return event


def operate(
    db: sqlite3.Connection, repository: OfferRepository, action: str, data: Record
) -> tuple[Record, int]:
    """The trusted provider desk and CLI use the same transaction and archive checks."""
    now = int(time.time())
    if action == "payment":
        return {"event": apply_payment(db, data)}, 200
    if action == "close":
        return practice_closing.close_offer(db, repository, data, now)
    if action == "return":
        return practice_closing.confirm_return(db, data, now)
    if action in {"snapshot", "allotments"}:
        if not isinstance(data.get("project_id"), str) or type(data.get("version")) is not int:
            raise ValueError("Provide a project ID and integer terms version.")
        lookup = practice_closing.snapshot if action == "snapshot" else practice_closing.allotments
        return lookup(db, data["project_id"], data["version"])
    if action == "report":
        report = practice_payments.report(db)
        for row in report["subscriptions"]:
            row["return"] = practice_closing.return_state(db, str(row["reference"]))
        events = [
            dict(item)
            for item in db.execute(
                """SELECT event_id, e.payment_id, reference, amount_minor, kind
               FROM practice_payment_events e JOIN practice_payments p USING (payment_id)
               ORDER BY e.rowid DESC"""
            )
        ]
        closings = [
            json.loads(record[0])
            for record in db.execute(
                "SELECT summary FROM practice_closings ORDER BY project_id, version"
            )
        ]
        return {**report, "events": events, "closings": closings}, 200
    raise ValueError("Unknown practice operation.")

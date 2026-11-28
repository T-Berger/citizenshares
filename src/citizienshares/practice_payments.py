"""Reconcile fictional provider events against private practice receipts."""

import re
import sqlite3
from typing import TypedDict

from .offer_repository import positive_integer

SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_payments (
    payment_id TEXT NOT NULL PRIMARY KEY,
    reference TEXT NOT NULL,
    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0)
);
CREATE INDEX IF NOT EXISTS practice_payments_reference ON practice_payments(reference);
CREATE TABLE IF NOT EXISTS practice_payment_events (
    event_id TEXT NOT NULL PRIMARY KEY,
    payment_id TEXT NOT NULL REFERENCES practice_payments(payment_id),
    kind TEXT NOT NULL CHECK (kind IN ('cleared', 'reversed'))
);
CREATE INDEX IF NOT EXISTS practice_payment_events_by_kind
    ON practice_payment_events(payment_id, kind);
"""

IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")


class Reconciliation(TypedDict):
    status: str
    currency: str
    cleared_minor: int
    reversed_minor: int


def record_payment(
    db: sqlite3.Connection,
    *,
    event_id: str,
    payment_id: str,
    reference: str,
    amount_minor: int,
    currency: str,
    kind: str,
) -> dict[str, object]:
    """Append a provider notification under the caller's BEGIN IMMEDIATE transaction."""
    for label, value in (
        ("event ID", event_id),
        ("payment ID", payment_id),
        ("reference", reference),
    ):
        if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
            raise ValueError(f"Enter a valid fictional {label} (up to 128 characters).")
    if currency != "EUR":
        raise ValueError("Practice payments must use EUR.")
    if not positive_integer(amount_minor):
        raise ValueError("Enter a positive whole amount in euro cents within the supported range.")
    if kind not in ("cleared", "reversed"):
        raise ValueError("Choose a cleared or reversed practice payment event.")

    event = db.execute(
        "SELECT payment_id, kind FROM practice_payment_events WHERE event_id = ?", (event_id,)
    ).fetchone()
    if event is not None and tuple(event) != (payment_id, kind):
        raise ValueError(
            "This event ID has already been used for a different payment or event kind."
        )
    payment = db.execute(
        "SELECT reference, amount_minor FROM practice_payments WHERE payment_id = ?", (payment_id,)
    ).fetchone()
    if payment is not None and tuple(payment) != (reference, amount_minor):
        raise ValueError("This payment ID already identifies a different reference or amount.")
    if payment is None:
        if kind == "cleared":
            total = reconciliation(db, reference, None)["cleared_minor"] + amount_minor
            if not positive_integer(total):
                raise ValueError(
                    "The cleared total for this reference exceeds the supported amount."
                )
        db.execute(
            "INSERT INTO practice_payments (payment_id, reference, amount_minor) VALUES (?, ?, ?)",
            (payment_id, reference, amount_minor),
        )
    if event is None:
        db.execute(
            "INSERT INTO practice_payment_events (event_id, payment_id, kind) VALUES (?, ?, ?)",
            (event_id, payment_id, kind),
        )
    return {
        "event_id": event_id,
        "payment_id": payment_id,
        "reference": reference,
        "amount_minor": amount_minor,
        "currency": currency,
        "kind": kind,
    }


def reconciliation(
    db: sqlite3.Connection, reference: str, expected_minor: int | None
) -> Reconciliation:
    # A payment contributes once. A reversal remains effective if clearance arrives later.
    payments = db.execute(
        """SELECT amount_minor, EXISTS (
               SELECT 1 FROM practice_payment_events e
               WHERE e.payment_id = p.payment_id AND e.kind = 'reversed'
           ) FROM practice_payments p WHERE reference = ?""",
        (reference,),
    )
    cleared = reversed_amount = 0
    for amount_minor, reversed_payment in payments:
        if reversed_payment:
            reversed_amount += amount_minor
        else:
            cleared += amount_minor
    if expected_minor is None:
        status = "unmatched"
    elif reversed_amount:
        status = "reversed"
    elif cleared == 0:
        status = "missing"
    elif cleared < expected_minor:
        status = "short"
    elif cleared > expected_minor:
        status = "overpaid"
    else:
        status = "matched"
    return {
        "status": status,
        "currency": "EUR",
        "cleared_minor": cleared,
        "reversed_minor": reversed_amount,
    }


def report(db: sqlite3.Connection) -> dict[str, list[dict[str, object]]]:
    """Organizer-only snapshot of receipt matches and payments with an unknown reference."""
    subscriptions = []
    for reference, project_id, offer_id, version, expected, withdrawn_at, deadline in db.execute(
        """SELECT reference, project_id, offer_id, version, amount_minor, withdrawn_at,
                  withdrawal_deadline
           FROM practice_receipts LEFT JOIN practice_withdrawals USING (reference)
           ORDER BY id"""
    ):
        subscriptions.append(
            {
                "reference": reference,
                "project_id": project_id,
                "offer_id": offer_id,
                "version": version,
                "expected_minor": expected,
                "withdrawn_at": withdrawn_at,
                "withdrawal_deadline": deadline,
                **reconciliation(db, reference, expected),
            }
        )
    unmatched = []
    for (reference,) in db.execute(
        """SELECT DISTINCT p.reference FROM practice_payments p
           WHERE NOT EXISTS (SELECT 1 FROM practice_receipts r WHERE r.reference = p.reference)
           ORDER BY p.reference"""
    ):
        unmatched.append(
            {"reference": reference, "expected_minor": None, **reconciliation(db, reference, None)}
        )
    return {"subscriptions": subscriptions, "unmatched": unmatched}

"""Private receipts for confirmed fictional investments in an archived offer."""

import re
import sqlite3
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from . import practice_closing
from .offer_repository import OfferRepository, positive_integer

SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_receipts (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    confirmation_key TEXT NOT NULL,
    reference TEXT NOT NULL UNIQUE,
    project_id TEXT NOT NULL, project_name TEXT NOT NULL,
    offer_id TEXT NOT NULL, version INTEGER NOT NULL, units INTEGER NOT NULL,
    unit_price_minor INTEGER NOT NULL, amount_minor INTEGER NOT NULL, currency TEXT NOT NULL,
    confirmed_at TEXT NOT NULL, withdrawal_deadline TEXT NOT NULL,
    UNIQUE (user_id, confirmation_key)
);
CREATE INDEX IF NOT EXISTS practice_receipts_history ON practice_receipts(user_id, id DESC);
"""

WITHDRAWAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_withdrawals (
    reference TEXT NOT NULL PRIMARY KEY REFERENCES practice_receipts(reference),
    withdrawn_at TEXT NOT NULL
);
"""

RECEIPT_FIELDS = (
    "reference, project_id, project_name, offer_id, version, units, "
    "unit_price_minor, amount_minor, currency, confirmed_at, withdrawal_deadline"
)
RECEIPT_SELECT = (
    f"SELECT {RECEIPT_FIELDS}, withdrawn_at FROM practice_receipts "
    "LEFT JOIN practice_withdrawals USING (reference)"
)
SIMULATED_WITHDRAWAL_PERIOD = timedelta(days=4)


def history(db: sqlite3.Connection, user_id: int) -> dict[str, object]:
    rows = db.execute(
        f"{RECEIPT_SELECT} WHERE user_id = ? ORDER BY id DESC",
        (user_id,),
    )
    return {"receipts": [dict(row) for row in rows]}


def confirm(
    db: sqlite3.Connection,
    user_id: int,
    data: dict[str, object],
    repository: OfferRepository,
    now: int,
) -> tuple[dict[str, object], int]:
    project_id, offer_id = data.get("project_id"), data.get("offer_id")
    version, units = data.get("version"), data.get("units")
    key = data.get("confirmation_key")
    if (
        set(data) != {"project_id", "offer_id", "version", "units", "confirmation_key"}
        or not isinstance(project_id, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]+", project_id)
        or not isinstance(offer_id, str)
        or not offer_id.strip()
        or type(version) is not int
        or not positive_integer(version)
        or type(units) is not int
        or not positive_integer(units)
        or not isinstance(key, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", key)
    ):
        return {
            "error": "Provide a project, offer, version, whole share quantity and retry key."
        }, 400

    # The account handler holds BEGIN IMMEDIATE through lookup and insert, also across workers.
    existing = db.execute(
        f"{RECEIPT_SELECT} WHERE user_id = ? AND confirmation_key = ?",
        (user_id, key),
    ).fetchone()
    if existing is not None:
        if any(
            existing[field] != data[field]
            for field in ("project_id", "offer_id", "version", "units")
        ):
            return {
                "error": "This confirmation was already used for different terms or units."
            }, 409
        return {"receipt": dict(existing)}, 200

    offer = repository.offer(project_id, str(version))
    if offer is None or offer["offer_id"] != offer_id:
        return {"error": "The archived offer could not be found."}, 404
    if practice_closing.is_closed(db, project_id, version):
        return {"error": "This practice offer has already closed."}, 409
    price = offer["unit_price_minor"]
    minimum, maximum = offer["minimum_units"], offer["target_minor"] // price
    if not minimum <= units <= maximum:
        return {"error": f"Choose between {minimum} and {maximum} shares for this offer."}, 400

    accepted = datetime.fromtimestamp(now, UTC)
    receipt = {
        "reference": f"CS-{uuid4().hex}",
        "project_id": project_id,
        "project_name": offer["project_name"],
        "offer_id": offer_id,
        "version": version,
        "units": units,
        "unit_price_minor": price,
        "amount_minor": units * price,
        "currency": offer["currency"],
        "confirmed_at": accepted.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "withdrawal_deadline": (accepted + SIMULATED_WITHDRAWAL_PERIOD).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
    }
    db.execute(
        f"""INSERT INTO practice_receipts (user_id, confirmation_key, {RECEIPT_FIELDS})
            VALUES (:user_id, :confirmation_key, :reference, :project_id, :project_name,
                    :offer_id, :version, :units, :unit_price_minor, :amount_minor, :currency,
                    :confirmed_at, :withdrawal_deadline)""",
        {**receipt, "user_id": user_id, "confirmation_key": key},
    )
    return {"receipt": {**receipt, "withdrawn_at": None}}, 201


def withdraw(
    db: sqlite3.Connection, user_id: int, reference: str, now: int
) -> tuple[dict[str, object], int]:
    row = db.execute(
        f"{RECEIPT_SELECT} WHERE user_id = ? AND reference = ?", (user_id, reference)
    ).fetchone()
    if row is None:
        return {"error": "Practice receipt not found."}, 404
    receipt = dict(row)
    if receipt["withdrawn_at"] is not None:
        return {"receipt": receipt}, 200
    withdrawn = datetime.fromtimestamp(now, UTC)
    if withdrawn >= datetime.fromisoformat(receipt["withdrawal_deadline"]):
        return {"error": "The withdrawal deadline for this practice investment has passed."}, 409

    receipt["withdrawn_at"] = withdrawn.strftime("%Y-%m-%dT%H:%M:%SZ")
    db.execute(
        "INSERT INTO practice_withdrawals (reference, withdrawn_at) VALUES (?, ?)",
        (reference, receipt["withdrawn_at"]),
    )
    practice_closing.sync_return(db, reference)
    return {"receipt": receipt}, 200

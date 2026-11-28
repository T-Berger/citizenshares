"""A local charity desk with fictional provider records and separate EUR statements."""

import json
import os
import re
import sqlite3
from collections.abc import Set
from uuid import uuid4

from .offer_repository import Record, positive_integer

GIFT_MINOR = 500
FEE_MINOR = 10
DEFAULT_ACTIVE_PROJECTS = frozenset({"mill-roof"})
KEY = re.compile(r"[A-Za-z0-9_-]{32,128}")
ADJUSTMENT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")

# Preserve the original appeal and its recipient profile when upgrading existing gift ledgers.
APPEAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS charity_appeals (
    project_id TEXT PRIMARY KEY,
    active INTEGER NOT NULL CHECK (active IN (0, 1)),
    terms TEXT NOT NULL
);
INSERT OR IGNORE INTO charity_appeals VALUES ('mill-roof', 1, json_object(
    'title', 'Feldheim energy assistance fund',
    'project', 'Mill roof solar',
    'recipient', 'Feldheim Neighbour Aid Association',
    'country', 'Germany',
    'profile', 'test-feldheim-neighbour-aid',
    'purpose', 'Help Feldheim households cover winter energy bills.',
    'target_minor', 100000,
    'contact', 'energy-fund@example.invalid',
    'shortfall', 'The association would distribute the available funds to eligible households.',
    'refund_terms', 'Contact the association with your gift reference to request a refund.'
));
"""

SCHEMA = (
    """
CREATE TABLE IF NOT EXISTS charity_profiles (
    profile TEXT PRIMARY KEY,
    national_review TEXT NOT NULL, registration TEXT NOT NULL, provider_acceptance TEXT NOT NULL,
    payments_enabled INTEGER NOT NULL, settlements_enabled INTEGER NOT NULL
);
INSERT OR IGNORE INTO charity_profiles VALUES (
    'test-feldheim-neighbour-aid', 'Fixture DE fundraising review',
    'Fixture association registration', 'Fixture acceptance for household energy assistance',
    1, 1
);
CREATE TABLE IF NOT EXISTS charity_provider_payments (
    payment_id TEXT PRIMARY KEY, profile TEXT NOT NULL REFERENCES charity_profiles(profile),
    amount_minor INTEGER NOT NULL, currency TEXT NOT NULL, mode TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open','paid','abandoned'))
);
CREATE TABLE IF NOT EXISTS charity_gifts (
    reference TEXT PRIMARY KEY, checkout_key TEXT NOT NULL UNIQUE, project_id TEXT NOT NULL,
    profile TEXT NOT NULL REFERENCES charity_profiles(profile), amount_minor INTEGER NOT NULL,
    currency TEXT NOT NULL,
    payment_id TEXT NOT NULL UNIQUE REFERENCES charity_provider_payments(payment_id)
);
CREATE INDEX IF NOT EXISTS charity_gifts_by_appeal ON charity_gifts(project_id);
CREATE TABLE IF NOT EXISTS charity_receipts (
    reference TEXT PRIMARY KEY REFERENCES charity_gifts(reference), confirmed_at TEXT NOT NULL,
    fee_minor INTEGER NOT NULL CHECK (fee_minor >= 0)
);
CREATE TABLE IF NOT EXISTS charity_adjustments (
    adjustment_id TEXT PRIMARY KEY, reference TEXT NOT NULL REFERENCES charity_receipts(reference),
    kind TEXT NOT NULL CHECK (kind IN ('refund','chargeback')), amount_minor INTEGER NOT NULL,
    requested_at TEXT NOT NULL, confirmed_at TEXT
);
CREATE INDEX IF NOT EXISTS charity_adjustments_by_gift ON charity_adjustments(reference);
"""
    + APPEAL_SCHEMA
)
UTC_NOW = "strftime('%Y-%m-%dT%H:%M:%SZ','now')"


class UnverifiedPayment(ValueError):
    """The local provider record is missing or disagrees with the stored gift."""


def active_project_ids(db: sqlite3.Connection) -> set[str]:
    return {row[0] for row in db.execute("SELECT project_id FROM charity_appeals WHERE active=1")}


def appeals_paused() -> bool:
    return os.environ.get("CITIZENSHARES_DISABLE_SAMPLE_APPEALS") == "1"


def appeal_link(project_id: str, active_ids: Set[str]) -> dict[str, str] | None:
    if project_id in active_ids and not appeals_paused():
        return {
            "label": "Donate",
            "href": f"/projects/{project_id}/appeal",
        }
    return None


def appeal_terms(db: sqlite3.Connection, project_id: str) -> Record:
    row = db.execute(
        "SELECT terms FROM charity_appeals WHERE project_id=?", (project_id,)
    ).fetchone()
    if row is None:
        raise ValueError("This project has no charity appeal.")
    terms: Record = json.loads(row[0])
    return terms


def set_appeal_active(db: sqlite3.Connection, project: Record, active: bool) -> None:
    """Toggle a practice appeal in the organizer's transaction, retaining its original terms."""
    if type(active) is not bool:
        raise ValueError("Choose whether to activate the practice appeal.")
    if project.get("source") == "public_reference":
        raise ValueError("Public references cannot activate a practice appeal.")
    project_id = project["id"]
    updated = db.execute(
        "UPDATE charity_appeals SET active=? WHERE project_id=?", (active, project_id)
    )
    if updated.rowcount or not active:
        return
    name = project["name"]
    profile = f"test-project-{project_id}"
    terms = {
        "title": f"{name} community fund",
        "project": name,
        "recipient": f"{name} Community Support Association (fictional)",
        "country": project.get("country", ""),
        "profile": profile,
        "purpose": f"Help residents take part in community activities connected with {name}.",
        "target_minor": 100_000,
        "contact": f"{project_id}@example.invalid",
        "shortfall": "The association would use the available funds for the same activities.",
        "refund_terms": "Contact the association with your gift reference to request a refund.",
    }
    db.execute(
        """INSERT INTO charity_profiles VALUES (?, 'Fixture fundraising review',
           'Fixture association registration', 'Fixture community support acceptance', 1, 1)""",
        (profile,),
    )
    db.execute("INSERT INTO charity_appeals VALUES (?, 1, ?)", (project_id, json.dumps(terms)))


def readiness(db: sqlite3.Connection, project_id: str) -> Record:
    appeal = appeal_terms(db, project_id)
    row = db.execute(
        "SELECT * FROM charity_profiles WHERE profile = ?", (appeal["profile"],)
    ).fetchone()
    result: Record = (
        dict(row)
        if row is not None
        else {
            "profile": appeal["profile"],
            "national_review": "",
            "registration": "",
            "provider_acceptance": "",
            "payments_enabled": False,
            "settlements_enabled": False,
        }
    )
    evidence = ("national_review", "registration", "provider_acceptance")
    result["practice_checkout_enabled"] = (
        is_published(db, project_id)
        and all(isinstance(result[field], str) and result[field].strip() for field in evidence)
        and result["payments_enabled"] == 1
        and result["settlements_enabled"] == 1
    )
    return {
        **result,
        "mode": "test",
        "live_checkout_enabled": False,
        "recipient": appeal["recipient"],
        "country": appeal["country"],
        "activity": appeal["purpose"],
    }


def set_readiness(db: sqlite3.Connection, project_id: str, changes: Record) -> Record:
    """Store the organizer's sample references and simulated Connect capabilities."""
    current = readiness(db, project_id)
    for key, value in changes.items():
        if key in ("payments_enabled", "settlements_enabled") and type(value) is bool:
            continue
        if (
            key not in ("national_review", "registration", "provider_acceptance")
            or not isinstance(value, str)
            or len(value) > 200
            or (value and not value.isprintable())
            or value != value.strip()
        ):
            raise ValueError("Provide a sample review reference or a boolean capability.")
    current.update(changes)
    db.execute(
        """INSERT INTO charity_profiles VALUES (
               :profile,:national_review,:registration,:provider_acceptance,
               :payments_enabled,:settlements_enabled)
           ON CONFLICT(profile) DO UPDATE SET national_review=excluded.national_review,
               registration=excluded.registration, provider_acceptance=excluded.provider_acceptance,
               payments_enabled=excluded.payments_enabled,
               settlements_enabled=excluded.settlements_enabled""",
        current,
    )
    return readiness(db, project_id)


def _enabled(db: sqlite3.Connection, project_id: str) -> None:
    if not readiness(db, project_id)["practice_checkout_enabled"]:
        raise ValueError("The charity's practice checkout is currently unavailable.")


def is_published(db: sqlite3.Connection, project_id: str) -> bool:
    return (
        not appeals_paused()
        and db.execute(
            "SELECT 1 FROM charity_appeals WHERE project_id=? AND active=1", (project_id,)
        ).fetchone()
        is not None
    )


def _valid_key(key: str) -> None:
    if not isinstance(key, str) or not KEY.fullmatch(key):
        raise ValueError("Use a random checkout key of 32–128 URL-safe characters.")


def _gift(db: sqlite3.Connection, project_id: str, key: str) -> sqlite3.Row:
    _valid_key(key)
    row: sqlite3.Row | None = db.execute(
        "SELECT * FROM charity_gifts WHERE project_id=? AND checkout_key=?", (project_id, key)
    ).fetchone()
    if row is None:
        raise ValueError("Practice gift not found.")
    return row


def _verified_payment(db: sqlite3.Connection, gift: sqlite3.Row) -> sqlite3.Row:
    row: sqlite3.Row | None = db.execute(
        "SELECT * FROM charity_provider_payments WHERE payment_id=? AND profile=?",
        (gift["payment_id"], appeal_terms(db, gift["project_id"])["profile"]),
    ).fetchone()
    if (
        row is None
        or gift["currency"] != "EUR"
        or (row["mode"], row["profile"], row["amount_minor"], row["currency"])
        != ("test", gift["profile"], gift["amount_minor"], "EUR")
    ):
        raise UnverifiedPayment(
            "The provider record could not be verified against the charity’s test profile and gift."
        )
    return row


def gift_receipt(db: sqlite3.Connection, project_id: str, key: str) -> Record:
    gift = _gift(db, project_id, key)
    payment_status = _verified_payment(db, gift)["status"]
    receipt = db.execute(
        "SELECT confirmed_at, fee_minor FROM charity_receipts WHERE reference=?",
        (gift["reference"],),
    ).fetchone()
    confirmed_at, fee_minor = receipt if receipt is not None else (None, 0)
    adjustments = [
        dict(row)
        for row in db.execute(
            """SELECT adjustment_id, kind, amount_minor, requested_at, confirmed_at
           FROM charity_adjustments WHERE reference=? ORDER BY rowid""",
            (gift["reference"],),
        )
    ]
    return {
        "reference": gift["reference"],
        "project_id": project_id,
        "payment_id": gift["payment_id"],
        "recipient": appeal_terms(db, project_id)["recipient"],
        "amount_minor": gift["amount_minor"],
        "currency": gift["currency"],
        "status": "paid"
        if confirmed_at
        else ("awaiting_confirmation" if payment_status == "paid" else payment_status),
        "confirmed_at": confirmed_at,
        "fee_minor": fee_minor or 0,
        "adjustments": adjustments,
    }


def checkout(db: sqlite3.Connection, project_id: str, key: str) -> Record:
    """Create the saved gift and simulated provider checkout atomically under BEGIN IMMEDIATE."""
    appeal = appeal_terms(db, project_id)
    _valid_key(key)
    existing = db.execute(
        "SELECT project_id FROM charity_gifts WHERE checkout_key=?", (key,)
    ).fetchone()
    if existing is not None:
        if existing[0] != project_id:
            raise ValueError("This checkout key already belongs to another appeal.")
        return gift_receipt(db, project_id, key)
    _enabled(db, project_id)
    reference, payment_id = "GIFT-" + uuid4().hex, "test-gift-" + uuid4().hex
    db.execute(
        "INSERT INTO charity_provider_payments VALUES (?, ?, ?, 'EUR', 'test', 'open')",
        (payment_id, appeal["profile"], GIFT_MINOR),
    )
    db.execute(
        "INSERT INTO charity_gifts VALUES (?, ?, ?, ?, ?, 'EUR', ?)",
        (reference, key, project_id, appeal["profile"], GIFT_MINOR, payment_id),
    )
    return gift_receipt(db, project_id, key)


def confirm_payment(db: sqlite3.Connection, reference: str) -> Record:
    """Fetch the fictional provider record under the recipient's profile before crediting a gift."""
    gift = db.execute("SELECT * FROM charity_gifts WHERE reference=?", (reference,)).fetchone()
    if gift is None:
        raise ValueError("Practice gift not found.")
    provider = _verified_payment(db, gift)
    if provider["status"] == "paid":
        db.execute(
            f"INSERT OR IGNORE INTO charity_receipts VALUES (?, {UTC_NOW}, ?)",
            (reference, FEE_MINOR),
        )
    return gift_receipt(db, gift["project_id"], gift["checkout_key"])


def simulate_checkout(db: sqlite3.Connection, project_id: str, key: str, status: str) -> Record:
    if status not in ("paid", "abandoned"):
        raise ValueError("Choose paid or abandoned for the simulated checkout.")
    gift = _gift(db, project_id, key)
    current = _verified_payment(db, gift)["status"]
    if current != status:
        if current != "open":
            raise ValueError("This practice checkout has already finished.")
        if status == "paid":
            _enabled(db, project_id)
        db.execute(
            "UPDATE charity_provider_payments SET status=? WHERE payment_id=?",
            (status, gift["payment_id"]),
        )
    return confirm_payment(db, gift["reference"])


def adjust(
    db: sqlite3.Connection,
    reference: str,
    adjustment_id: str,
    kind: str,
    amount_minor: int,
    state: str,
) -> Record:
    """Apply a simulated provider refund or chargeback exactly once per adjustment ID."""
    if not isinstance(adjustment_id, str) or not ADJUSTMENT_ID.fullmatch(adjustment_id):
        raise ValueError("Enter a fictional provider adjustment ID.")
    if (
        kind not in ("refund", "chargeback")
        or state not in ("pending", "confirmed")
        or not positive_integer(amount_minor)
    ):
        raise ValueError(
            "Use a refund or chargeback, positive euro cents and pending or confirmed state."
        )
    gift = db.execute(
        """SELECT g.* FROM charity_gifts g JOIN charity_receipts USING (reference)
           WHERE reference=?""",
        (reference,),
    ).fetchone()
    if gift is None:
        raise ValueError("A confirmed practice gift is required for an adjustment.")
    existing = db.execute(
        "SELECT reference, kind, amount_minor FROM charity_adjustments WHERE adjustment_id=?",
        (adjustment_id,),
    ).fetchone()
    if existing is not None and tuple(existing) != (reference, kind, amount_minor):
        raise ValueError("This adjustment ID already identifies a different gift, type or amount.")
    if existing is None:
        reserved = db.execute(
            "SELECT COALESCE(SUM(amount_minor),0) FROM charity_adjustments WHERE reference=?",
            (reference,),
        ).fetchone()[0]
        if amount_minor + reserved > gift["amount_minor"]:
            raise ValueError("This adjustment would exceed the gift's remaining amount.")
        db.execute(
            f"INSERT INTO charity_adjustments VALUES (?, ?, ?, ?, {UTC_NOW}, NULL)",
            (adjustment_id, reference, kind, amount_minor),
        )
    if state == "confirmed":
        db.execute(
            f"UPDATE charity_adjustments SET confirmed_at={UTC_NOW} "
            "WHERE adjustment_id=? AND confirmed_at IS NULL",
            (adjustment_id,),
        )
    return gift_receipt(db, gift["project_id"], gift["checkout_key"])


def statement(db: sqlite3.Connection, project_id: str) -> Record:
    appeal_terms(db, project_id)
    gift_count, gross, fees = db.execute(
        """SELECT COUNT(*), COALESCE(SUM(g.amount_minor),0), COALESCE(SUM(r.fee_minor),0)
           FROM charity_gifts g JOIN charity_receipts r USING (reference) WHERE project_id=?""",
        (project_id,),
    ).fetchone()
    data = {
        "gift_count": gift_count,
        "gross_minor": gross,
        "fees_minor": fees,
        "refund_count": 0,
        "refund_minor": 0,
        "chargeback_count": 0,
        "chargeback_minor": 0,
        "pending_refund_minor": 0,
        "pending_chargeback_minor": 0,
    }
    for kind, confirmed, count, amount in db.execute(
        """SELECT kind, confirmed_at IS NOT NULL AS confirmed, COUNT(*), SUM(a.amount_minor)
           FROM charity_adjustments a JOIN charity_gifts g USING (reference) WHERE project_id=?
           GROUP BY kind, confirmed""",
        (project_id,),
    ):
        if confirmed:
            data[kind + "_count"] = count
            data[kind + "_minor"] = amount
        else:
            data["pending_" + kind + "_minor"] = amount
    retained = gross - data["refund_minor"] - data["chargeback_minor"]
    return {**data, "currency": "EUR", "retained_minor": retained, "net_minor": retained - fees}

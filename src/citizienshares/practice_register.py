"""An access-controlled, local registrar book for fictional holdings and issuer records."""

import sqlite3
from datetime import UTC, datetime

from werkzeug.security import check_password_hash, generate_password_hash

from . import practice_register_chain
from .offer_repository import OfferRepository, Record, positive_integer
from .practice_closing import reserved_units
from .practice_payments import IDENTIFIER

SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_share_classes (
    project_id TEXT NOT NULL, offer_id TEXT NOT NULL, class_name TEXT NOT NULL,
    issuer TEXT NOT NULL,
    cap INTEGER NOT NULL CHECK(cap > 0), registrar_hash TEXT NOT NULL,
    PRIMARY KEY(project_id, offer_id)
);
CREATE TABLE IF NOT EXISTS practice_statement_terms (
    project_id TEXT NOT NULL, offer_id TEXT NOT NULL, version INTEGER NOT NULL,
    project_name TEXT NOT NULL, voting TEXT NOT NULL, PRIMARY KEY(project_id, offer_id, version),
    FOREIGN KEY(project_id, offer_id) REFERENCES practice_share_classes(project_id, offer_id)
);
CREATE TABLE IF NOT EXISTS practice_register_entries (
    id INTEGER PRIMARY KEY, instruction TEXT NOT NULL UNIQUE, project_id TEXT NOT NULL,
    offer_id TEXT NOT NULL, version INTEGER NOT NULL, kind TEXT NOT NULL,
    source INTEGER REFERENCES users(id), destination INTEGER REFERENCES users(id),
    units INTEGER NOT NULL CHECK(units > 0), entered_at TEXT NOT NULL,
    corrects TEXT UNIQUE REFERENCES practice_register_entries(instruction),
    FOREIGN KEY(project_id, offer_id) REFERENCES practice_share_classes(project_id, offer_id)
);
CREATE VIEW IF NOT EXISTS practice_register_movements AS
    SELECT id, project_id, offer_id, version, destination AS user_id, units
    FROM practice_register_entries WHERE destination IS NOT NULL
    UNION ALL
    SELECT id, project_id, offer_id, version, source AS user_id, -units
    FROM practice_register_entries WHERE source IS NOT NULL;
CREATE TABLE IF NOT EXISTS practice_issuer_balances (
    project_id TEXT NOT NULL, offer_id TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id),
    units INTEGER NOT NULL CHECK(units >= 0), checked_at TEXT NOT NULL,
    PRIMARY KEY(project_id, offer_id, user_id),
    FOREIGN KEY(project_id, offer_id) REFERENCES practice_share_classes(project_id, offer_id)
);
CREATE TABLE IF NOT EXISTS practice_shareholder_notices (
    project_id TEXT NOT NULL, offer_id TEXT NOT NULL, version INTEGER NOT NULL,
    kind TEXT NOT NULL, reference TEXT NOT NULL, notice TEXT NOT NULL,
    PRIMARY KEY(project_id, offer_id, kind, reference),
    FOREIGN KEY(project_id, offer_id) REFERENCES practice_share_classes(project_id, offer_id)
);
"""


def utc_stamp(now: int) -> str:
    return datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_key(key: str) -> None:
    if not isinstance(key, str) or not 16 <= len(key) <= 512:
        raise PermissionError(
            "Supply the designated local registrar credential (16–512 characters)."
        )


def class_terms(repository: OfferRepository, project_id: str, version: int) -> Record:
    terms = repository.offer(project_id, str(version))
    if terms is None:
        raise ValueError("The archived offer could not be found.")
    return terms


def configure(db: sqlite3.Connection, terms: Record, cap: int, key: str) -> dict[str, object]:
    if not positive_integer(cap):
        raise ValueError("Set a positive maximum number of shares.")
    project, offer = terms["project_id"], terms["offer_id"]
    _validate_key(key)
    existing = db.execute(
        "SELECT * FROM practice_share_classes WHERE project_id=? AND offer_id=?", (project, offer)
    ).fetchone()
    if existing is None:
        if cap < reserved_units(db, terms):
            raise ValueError("The cap must cover this offer’s previously exported shares.")
        db.execute(
            "INSERT INTO practice_share_classes VALUES (?, ?, ?, ?, ?, ?)",
            (
                project,
                offer,
                terms["share_class"],
                terms["issuer"],
                cap,
                generate_password_hash(key),
            ),
        )
    else:
        authorize(db, terms, key)
        if existing["cap"] != cap:
            raise ValueError("This fictional share class already has a different issue cap.")
    return {
        "project_id": project,
        "offer_id": offer,
        "share_class": terms["share_class"],
        "cap": cap,
    }


def authorize(db: sqlite3.Connection, terms: Record, key: str) -> sqlite3.Row:
    row: sqlite3.Row | None = db.execute(
        "SELECT * FROM practice_share_classes WHERE project_id=? AND offer_id=?",
        (terms["project_id"], terms["offer_id"]),
    ).fetchone()
    if row is None:
        raise ValueError("Configure this fictional share class before recording instructions.")
    _validate_key(key)
    if not check_password_hash(row["registrar_hash"], key):
        raise PermissionError("Only the designated local registrar can record this instruction.")
    if (row["class_name"], row["issuer"]) != (terms["share_class"], terms["issuer"]):
        raise ValueError("The archived issuer or class differs from the configured share class.")
    return row


def holder(db: sqlite3.Connection, username: str) -> int:
    row = db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
    if row is None:
        raise ValueError("The fictional resident account could not be found.")
    return int(row[0])


def balance(
    db: sqlite3.Connection, terms: Record, user_id: int, *, by_version: bool = False
) -> int:
    sql = (
        "SELECT COALESCE(SUM(units),0) FROM practice_register_movements "
        "WHERE project_id=? AND offer_id=? AND user_id=?"
    )
    args = [terms["project_id"], terms["offer_id"], user_id]
    if by_version:
        sql += " AND version=?"
        args.append(terms["version"])
    return int(db.execute(sql, args).fetchone()[0])


def outstanding(db: sqlite3.Connection, terms: Record) -> int:
    return int(
        db.execute(
            """SELECT COALESCE(SUM(units),0) FROM practice_register_movements
           WHERE project_id=? AND offer_id=?""",
            (terms["project_id"], terms["offer_id"]),
        ).fetchone()[0]
    )


def _append(
    db: sqlite3.Connection,
    terms: Record,
    reference: str,
    kind: str,
    source: int | None,
    destination: int | None,
    units: int,
    now: int,
    *,
    corrects: str | None = None,
) -> bool:
    movement = (
        terms["project_id"],
        terms["offer_id"],
        terms["version"],
        kind,
        source,
        destination,
        units,
        corrects,
    )
    existing = db.execute(
        """SELECT project_id, offer_id, version, kind, source, destination, units, corrects
           FROM practice_register_entries WHERE instruction=?""",
        (reference,),
    ).fetchone()
    if existing is not None:
        if tuple(existing) != movement:
            raise ValueError("This instruction reference already identifies a different movement.")
        return False
    if (
        corrects is not None
        and db.execute(
            "SELECT 1 FROM practice_register_entries WHERE corrects=?", (corrects,)
        ).fetchone()
    ):
        raise ValueError("The original instruction has already been corrected.")
    if source is not None and balance(db, terms, source, by_version=True) < units:
        raise ValueError("The source holder has too few shares from this offer version.")
    db.execute(
        """INSERT INTO practice_register_entries (instruction,project_id,offer_id,version,kind,
           source,destination,units,corrects,entered_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (reference, *movement, utc_stamp(now)),
    )
    # Issuer comparisons describe the book at a particular point. A later offsetting
    # movement must receive a fresh comparison even when it restores the same balance.
    db.execute(
        """DELETE FROM practice_issuer_balances
           WHERE project_id=? AND offer_id=? AND user_id IN (?, ?)""",
        (terms["project_id"], terms["offer_id"], source, destination),
    )
    return True


def issue(db: sqlite3.Connection, terms: Record, key: str, now: int) -> Record:
    register = authorize(db, terms, key)
    rows = db.execute(
        """SELECT a.reference, a.units, r.user_id FROM practice_allotments a
           JOIN practice_receipts r USING(reference) WHERE a.project_id=? AND a.version=?
           ORDER BY r.id""",
        (terms["project_id"], terms["version"]),
    ).fetchall()
    if not rows:
        raise ValueError("A successful practice close with an allotment export is required.")
    # A stable, reserved instruction follows each accepted receipt across every export replay.
    new_units = sum(
        row["units"]
        for row in rows
        if not db.execute(
            "SELECT 1 FROM practice_register_entries WHERE instruction=?",
            ("issue:" + row["reference"],),
        ).fetchone()
    )
    if outstanding(db, terms) + new_units > register["cap"]:
        raise ValueError("The export would exceed the registrar's configured issue cap.")
    db.execute(
        "INSERT OR IGNORE INTO practice_statement_terms VALUES (?,?,?,?,?)",
        (
            terms["project_id"],
            terms["offer_id"],
            terms["version"],
            terms["project_name"],
            terms["voting"],
        ),
    )
    for row in rows:
        _append(
            db, terms, "issue:" + row["reference"], "issue", None, row["user_id"], row["units"], now
        )
    practice_register_chain.verify(db, terms)
    return {"issued_now": new_units, "outstanding_units": outstanding(db, terms)}


def transfer(
    db: sqlite3.Connection,
    terms: Record,
    key: str,
    reference: str,
    source: str,
    destination: str,
    units: int,
    now: int,
) -> Record:
    authorize(db, terms, key)
    if not IDENTIFIER.fullmatch(reference) or not positive_integer(units):
        raise ValueError("Provide an instruction reference and a positive number of shares.")
    sender, recipient = holder(db, source), holder(db, destination)
    if sender == recipient:
        raise ValueError("Select two different fictional holders.")
    instruction = "transfer:" + reference
    _append(db, terms, instruction, "transfer", sender, recipient, units, now)
    practice_register_chain.verify(db, terms)
    return {"instruction": instruction, "units": units}


def correct(
    db: sqlite3.Connection, terms: Record, key: str, reference: str, original: str, now: int
) -> Record:
    authorize(db, terms, key)
    if not IDENTIFIER.fullmatch(reference):
        raise ValueError("Provide a valid fictional correction reference.")
    row = db.execute(
        """SELECT source, destination, units, kind FROM practice_register_entries
           WHERE project_id=? AND offer_id=? AND version=? AND instruction=?""",
        (terms["project_id"], terms["offer_id"], terms["version"], original),
    ).fetchone()
    if row is None or row["kind"] == "correction":
        raise ValueError("Choose an original issue or transfer instruction in this offer version.")
    instruction = "correct:" + reference
    _append(
        db,
        terms,
        instruction,
        "correction",
        row["destination"],
        row["source"],
        row["units"],
        now,
        corrects=original,
    )
    practice_register_chain.verify(db, terms)
    return {"instruction": instruction, "corrects": original, "units": row["units"]}


def reconcile(
    db: sqlite3.Connection, terms: Record, key: str, username: str, issuer_units: int, now: int
) -> Record:
    authorize(db, terms, key)
    if type(issuer_units) is not int or not 0 <= issuer_units < 2**53:
        raise ValueError("The issuer's statement must specify zero or more whole shares.")
    user = holder(db, username)
    ledger_units = balance(db, terms, user)
    db.execute(
        """INSERT INTO practice_issuer_balances VALUES (?,?,?,?,?)
           ON CONFLICT(project_id, offer_id, user_id)
           DO UPDATE SET units=excluded.units, checked_at=excluded.checked_at""",
        (terms["project_id"], terms["offer_id"], user, issuer_units, utc_stamp(now)),
    )
    return {
        "holder": username,
        "issuer_units": issuer_units,
        "ledger_units": ledger_units,
        "matched": issuer_units == ledger_units,
    }

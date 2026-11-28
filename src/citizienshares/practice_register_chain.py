"""Verify private registrar entries against signed transactions on a local chain."""

import secrets
import sqlite3

from . import local_chain
from .offer_repository import Record

SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_register_chains (
    project_id TEXT NOT NULL, offer_id TEXT NOT NULL, seed TEXT NOT NULL,
    PRIMARY KEY(project_id,offer_id),
    FOREIGN KEY(project_id,offer_id) REFERENCES practice_share_classes(project_id,offer_id)
);
CREATE TABLE IF NOT EXISTS practice_register_blocks (
    entry_id INTEGER PRIMARY KEY REFERENCES practice_register_entries(id),
    tx_hash TEXT NOT NULL UNIQUE, block INTEGER NOT NULL
);
"""


def verify(db: sqlite3.Connection, terms: Record) -> None:
    identity = (terms["project_id"], terms["offer_id"])
    db.execute(
        "INSERT OR IGNORE INTO practice_register_chains VALUES (?,?,?)",
        (*identity, secrets.token_hex(32)),
    )
    seed, cap = db.execute(
        "SELECT seed,cap FROM practice_register_chains JOIN practice_share_classes "
        "USING(project_id,offer_id) WHERE project_id=? AND offer_id=?",
        identity,
    ).fetchone()
    entries = [
        dict(row)
        for row in db.execute(
            "SELECT id,instruction,kind,source,destination,units,corrects,tx_hash FROM "
            "practice_register_entries e LEFT JOIN practice_register_blocks b ON e.id=b.entry_id "
            "WHERE project_id=? AND offer_id=? ORDER BY id",
            identity,
        )
    ]
    balances = {
        str(row[0]): row[1]
        for row in db.execute(
            "SELECT user_id,SUM(units) FROM practice_register_movements WHERE project_id=? "
            "AND offer_id=? GROUP BY user_id",
            identity,
        )
    }
    result = local_chain.execute(
        "register-chain.mjs",
        {"seed": seed, "cap": cap, "entries": entries, "holders": list(balances)},
    )
    if result["balances"] != balances or result["issued"] != sum(balances.values()):
        raise ValueError("The share contract and private registrar balances do not reconcile.")
    db.executemany(
        "INSERT INTO practice_register_blocks VALUES (?,?,?)",
        [(r["id"], r["hash"], r["block"]) for r in result["receipts"]],
    )

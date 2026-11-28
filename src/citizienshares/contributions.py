"""Nonfinancial contribution requests, resident pledges and organizer receipts."""

import re
import sqlite3
from uuid import UUID

from .participation import Result, valid_text

ROUTE = re.compile(
    r"projects/([A-Za-z0-9_-]+)/contributions(?:/([0-9a-f-]{36})/"
    r"(?:pledge|received/([A-Za-z0-9][A-Za-z0-9_-]{2,31})))?"
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS contribution_requests (
    id INTEGER PRIMARY KEY,
    project TEXT NOT NULL,
    public_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('time','equipment','materials')),
    title TEXT NOT NULL,
    unit TEXT NOT NULL,
    target INTEGER NOT NULL CHECK(target BETWEEN 1 AND 100000000),
    UNIQUE(project, public_id)
);
CREATE TABLE IF NOT EXISTS contribution_pledges (
    request_id INTEGER NOT NULL REFERENCES contribution_requests(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    pledged INTEGER NOT NULL CHECK(pledged >= 0),
    received INTEGER NOT NULL DEFAULT 0 CHECK(received BETWEEN 0 AND pledged),
    revision INTEGER NOT NULL CHECK(revision > 0),
    PRIMARY KEY(request_id, user_id)
);
"""


def _hundredths(value: object) -> int | None:
    if not isinstance(value, str) or not re.fullmatch(
        r"(?:[0-9]{1,7}(?:\.[0-9]{1,2})?|\.[0-9]{1,2})", value
    ):
        return None
    whole, _, fraction = value.partition(".")
    quantity = int(whole or "0") * 100 + int(fraction.ljust(2, "0"))
    return quantity if quantity <= 100_000_000 else None


def _amount(hundredths: int) -> str:
    whole, remainder = divmod(hundredths, 100)
    return f"{whole}.{remainder:02}".rstrip("0").rstrip(".")


def _listing(
    db: sqlite3.Connection, project: str, user: sqlite3.Row | None, organizer: bool
) -> Result:
    own: dict[int, dict[str, object]] = {}
    contributors: dict[int, list[dict[str, object]]] = {}
    if user is not None:
        rows = db.execute(
            """SELECT p.*, u.username FROM contribution_requests r
               JOIN contribution_pledges p ON p.request_id = r.id
               JOIN users u ON u.id = p.user_id
               WHERE r.project = ? AND (p.user_id = ? OR (? AND p.pledged > 0))
               ORDER BY u.username""",
            (project, user["id"], organizer),
        )
        for row in rows:
            pledge: dict[str, object] = {
                "pledged": _amount(row["pledged"]),
                "received": _amount(row["received"]),
                "revision": row["revision"],
            }
            if row["user_id"] == user["id"]:
                own[row["request_id"]] = pledge
            if organizer and row["pledged"] > 0:
                contributors.setdefault(row["request_id"], []).append(
                    pledge | {"username": row["username"]}
                )

    requests = []
    totals = db.execute(
        """SELECT r.*, COALESCE(SUM(p.pledged), 0) AS pledged,
                  COALESCE(SUM(p.received), 0) AS received
           FROM contribution_requests r LEFT JOIN contribution_pledges p ON p.request_id = r.id
           WHERE r.project = ? GROUP BY r.id ORDER BY r.id DESC""",
        (project,),
    )
    for row in totals:
        item: dict[str, object] = {
            "id": row["public_id"],
            "kind": row["kind"],
            "title": row["title"],
            "unit": row["unit"],
            "target": _amount(row["target"]),
            "pledged": _amount(row["pledged"]),
            "received": _amount(row["received"]),
            "pending": _amount(row["pledged"] - row["received"]),
            "uncovered": _amount(row["target"] - row["pledged"]),
        }
        if user is not None:
            item["my_pledge"] = own.get(row["id"], {"pledged": "0", "received": "0", "revision": 0})
        if organizer:
            item["pledges"] = contributors.get(row["id"], [])
        requests.append(item)
    return {
        "requests": requests,
        "viewer": user["username"] if user else None,
        "can_manage": organizer,
    }, 200


def _create(db: sqlite3.Connection, project: str, data: dict[str, object]) -> Result | None:
    if data.keys() != {"request_id", "kind", "title", "unit", "target"}:
        return {"error": "Supply the request reference, kind, title, unit and target."}, 400
    try:
        request_id = data["request_id"]
        if not isinstance(request_id, str) or (identifier := UUID(request_id)).version != 4:
            raise ValueError
    except ValueError:
        return {"error": "Use a version 4 UUID for the request reference."}, 400
    title, unit, kind = data["title"], data["unit"], data["kind"]
    target = _hundredths(data["target"])
    if kind not in ("time", "equipment", "materials"):
        return {"error": "Choose time, equipment or materials."}, 400
    if not valid_text(title, 1, 120) or not valid_text(unit, 1, 40):
        return {"error": "Enter a title (1–120 characters) and unit (1–40 characters)."}, 400
    if not target:
        return {"error": "Choose a target from 0.01 to 1,000,000 using up to two decimals."}, 400
    fields = (kind, title.strip(), unit.strip(), target)
    existing = db.execute(
        "SELECT kind, title, unit, target FROM contribution_requests "
        "WHERE project=? AND public_id=?",
        (project, str(identifier)),
    ).fetchone()
    if existing is None:
        db.execute(
            """INSERT INTO contribution_requests (project, public_id, kind, title, unit, target)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (project, str(identifier), *fields),
        )
    elif tuple(existing) != fields:
        return {"error": "This reference already belongs to a different contribution request."}, 409
    return None


def _record(
    db: sqlite3.Connection,
    request: sqlite3.Row,
    resident_id: int,
    recipient: str | None,
    data: dict[str, object],
) -> Result | None:
    quantity, revision = _hundredths(data.get("quantity")), data.get("revision")
    if data.keys() != {"quantity", "revision"} or type(revision) is not int or revision < 0:
        return {"error": "Send the total quantity and current revision."}, 400
    if quantity is None:
        return {"error": "Enter a quantity from 0 to 1,000,000 using up to two decimals."}, 400
    if recipient is None:
        pledge = db.execute(
            "SELECT * FROM contribution_pledges WHERE request_id=? AND user_id=?",
            (request["id"], resident_id),
        ).fetchone()
    else:
        pledge = db.execute(
            """SELECT p.* FROM contribution_pledges p JOIN users u ON u.id=p.user_id
               WHERE p.request_id=? AND u.username=?""",
            (request["id"], recipient),
        ).fetchone()
        if pledge is None:
            return {"error": "Pledge not found on this contribution request."}, 404

    pledged, received, current_revision = (
        (pledge["pledged"], pledge["received"], pledge["revision"]) if pledge else (0, 0, 0)
    )
    current = pledged if recipient is None else received
    if revision <= current_revision and quantity == current:
        return None
    if revision != current_revision:
        return {"error": "This pledge changed. Reload the current totals and try again."}, 409
    if recipient is not None:
        if not received <= quantity <= pledged:
            return {
                "error": "The received total must stay between the previous receipt and the pledge."
            }, 409
        db.execute(
            """UPDATE contribution_pledges SET received=?, revision=revision+1
               WHERE request_id=? AND user_id=?""",
            (quantity, request["id"], pledge["user_id"]),
        )
        return None

    if quantity < received:
        return {"error": "The pledge must cover the amount already received."}, 409
    total = db.execute(
        "SELECT COALESCE(SUM(pledged),0) FROM contribution_pledges WHERE request_id=?",
        (request["id"],),
    ).fetchone()[0]
    if total - pledged + quantity > request["target"]:
        return {
            "error": "The pledge would exceed the remaining target. Review the available quantity."
        }, 409
    # Keep a zeroed row so withdrawing does not reset its optimistic revision.
    db.execute(
        """INSERT INTO contribution_pledges (request_id, user_id, pledged, revision)
           VALUES (?, ?, ?, 1) ON CONFLICT(request_id, user_id) DO UPDATE
           SET pledged=excluded.pledged, revision=revision+1""",
        (request["id"], resident_id, quantity),
    )
    return None


def handle(
    db: sqlite3.Connection,
    route: re.Match[str],
    method: str,
    owner: str,
    data: dict[str, object],
    user: sqlite3.Row | None,
) -> Result:
    project, request_id, recipient = route.groups()
    organizer = user is not None and user["username"] == owner
    if method in {"GET", "HEAD"}:
        return _listing(db, project, user, organizer)
    if user is None:
        return {"error": "Sign in to participate."}, 401
    if (request_id is None or recipient is not None) and not organizer:
        return {"error": "Only the project organizer can publish requests or record receipts."}, 403
    if request_id is None:
        error = _create(db, project, data)
    else:
        request = db.execute(
            "SELECT id, target FROM contribution_requests WHERE project=? AND public_id=?",
            (project, request_id),
        ).fetchone()
        if request is None:
            return {"error": "Contribution request not found on this project."}, 404
        error = _record(db, request, user["id"], recipient, data)
    if error is not None:
        return error
    return _listing(db, project, user, organizer)

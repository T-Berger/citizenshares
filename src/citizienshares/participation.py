"""Public ideas and private rehearsal positions in the resident database."""

import re
import sqlite3
from collections.abc import Callable
from typing import TypeGuard

from .offer_repository import Record, positive_integer

type CurrentOffer = Callable[[str], Record | None]
type Result = tuple[dict[str, object], int]

IDEAS_PAGE_SIZE = 20
SQLITE_MAX_ID = 2**63 - 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL, body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE TABLE IF NOT EXISTS practice_investments (
    user_id INTEGER NOT NULL REFERENCES users(id),
    project_id TEXT NOT NULL, project_name TEXT NOT NULL,
    version INTEGER NOT NULL, units INTEGER NOT NULL, unit_price_minor INTEGER NOT NULL,
    amount_minor INTEGER NOT NULL, currency TEXT NOT NULL, PRIMARY KEY (user_id, project_id)
);
"""


def allowed_methods(action: str) -> tuple[str, ...]:
    if action == "ideas":
        return ("GET", "HEAD", "POST")
    if re.fullmatch(r"ideas/[1-9][0-9]{0,18}", action):
        return ("GET", "HEAD", "DELETE")
    if action == "practice-investments":
        return ("GET", "HEAD")
    if re.fullmatch(r"practice-investments/[A-Za-z0-9_-]+", action):
        return ("PUT", "DELETE")
    return ()


def _idea(row: sqlite3.Row, viewer: int | None) -> dict[str, object]:
    idea = {
        "id": row["id"],
        "title": row["title"],
        "body": row["body"],
        "username": row["username"],
        "created_at": row["created_at"],
        "mine": row["user_id"] == viewer,
    }
    if row["project_id"] is not None:
        idea["project_id"] = row["project_id"]
    return idea


IDEA_QUERY = (
    "SELECT ideas.id, ideas.title, ideas.body, ideas.created_at, ideas.user_id, users.username, "
    "project_suggestions.project_id "
    "FROM ideas JOIN users ON users.id = ideas.user_id "
    "LEFT JOIN project_suggestions ON project_suggestions.idea_id = ideas.id "
)


def find_idea(db: sqlite3.Connection, idea_id: int) -> sqlite3.Row | None:
    if not 0 < idea_id <= SQLITE_MAX_ID:
        return None
    row: sqlite3.Row | None = db.execute(IDEA_QUERY + "WHERE ideas.id = ?", (idea_id,)).fetchone()
    return row


def _ideas_page(db: sqlite3.Connection, before: str | None, viewer: int | None) -> Result:
    query = IDEA_QUERY
    args: list[int] = []
    if before is not None:
        if not re.fullmatch(r"[1-9][0-9]{0,18}", before) or int(before) > SQLITE_MAX_ID:
            return {"error": "Use a positive idea ID for the page cursor."}, 400
        query += "WHERE ideas.id < ? "
        args.append(int(before))
    rows = db.execute(
        query + "ORDER BY ideas.id DESC LIMIT ?", [*args, IDEAS_PAGE_SIZE + 1]
    ).fetchall()
    page = [_idea(row, viewer) for row in rows[:IDEAS_PAGE_SIZE]]
    next_before = page[-1]["id"] if len(rows) > IDEAS_PAGE_SIZE else None
    return {"ideas": page, "next_before": next_before}, 200


def valid_text(value: object, minimum: int, maximum: int) -> TypeGuard[str]:
    return (
        isinstance(value, str)
        and minimum <= len(value.strip()) <= maximum
        and not re.search(r"[\x00\ud800-\udfff]", value)
    )


def _positions(db: sqlite3.Connection, user_id: int) -> Result:
    rows = db.execute(
        "SELECT project_id, project_name, version, units, unit_price_minor, amount_minor, currency "
        "FROM practice_investments WHERE user_id = ? ORDER BY project_id",
        (user_id,),
    )
    return {"investments": [dict(row) for row in rows]}, 200


def handle(
    db: sqlite3.Connection,
    action: str,
    method: str,
    data: dict[str, object],
    user_id: int | None,
    before: str | None,
    current_offer: CurrentOffer,
) -> Result:
    reading = method in {"GET", "HEAD"}
    if action == "ideas" and reading:
        return _ideas_page(db, before, user_id)
    if action.startswith("ideas/") and reading:
        row = find_idea(db, int(action.removeprefix("ideas/")))
        if row is not None:
            return {"idea": _idea(row, user_id)}, 200
        return {"error": "Idea not found."}, 404
    if user_id is None:
        return {"error": "Sign in to participate."}, 401
    if method == "DELETE" and data:
        return {"error": "Expected an empty JSON object."}, 400
    if action == "ideas":
        title, body = data.get("title"), data.get("body")
        if (
            set(data) != {"title", "body"}
            or not valid_text(title, 3, 100)
            or not valid_text(body, 10, 1500)
        ):
            return {"error": "Use 3–100 characters for the title and 10–1,500 for the idea."}, 400
        created = db.execute(
            "INSERT INTO ideas (user_id, title, body) VALUES (?, ?, ?)",
            (user_id, title.strip(), body.strip()),
        )
        row = db.execute(IDEA_QUERY + "WHERE ideas.id = ?", (created.lastrowid,)).fetchone()
        return {"idea": _idea(row, user_id)}, 201
    if action.startswith("ideas/"):
        idea_id = int(action.removeprefix("ideas/"))
        if (
            idea_id > SQLITE_MAX_ID
            or not db.execute(
                "DELETE FROM ideas WHERE user_id = ? AND id = ?", (user_id, idea_id)
            ).rowcount
        ):
            return {"error": "Idea not found."}, 404
        return {"deleted": True}, 200

    if reading:
        return _positions(db, user_id)
    project_id = action.removeprefix("practice-investments/")
    if method == "DELETE":
        db.execute(
            "DELETE FROM practice_investments WHERE user_id = ? AND project_id = ?",
            (user_id, project_id),
        )
        return _positions(db, user_id)

    version, units = data.get("version"), data.get("units")
    if (
        set(data) != {"version", "units"}
        or not positive_integer(version)
        or type(units) is not int
        or units <= 0
    ):
        return {"error": "Enter the offer version and units as positive whole numbers."}, 400
    offer = current_offer(project_id)
    if offer is None:
        return {"error": "This project has no published practice offer."}, 404
    if version != offer["version"]:
        return {"error": "The offer version has changed. Review the current terms."}, 409
    price = offer["unit_price_minor"]
    minimum, maximum = offer["minimum_units"], offer["target_minor"] // price
    if not minimum <= units <= maximum:
        return {"error": f"Choose between {minimum} and {maximum} units."}, 400
    db.execute(
        """INSERT INTO practice_investments
           (user_id, project_id, project_name, version, units,
            unit_price_minor, amount_minor, currency)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(user_id, project_id) DO UPDATE SET
               project_name = excluded.project_name, version = excluded.version,
               units = excluded.units,
               unit_price_minor = excluded.unit_price_minor, amount_minor = excluded.amount_minor,
               currency = excluded.currency""",
        (
            user_id,
            project_id,
            offer["project_name"],
            version,
            units,
            price,
            units * price,
            offer["currency"],
        ),
    )
    return _positions(db, user_id)

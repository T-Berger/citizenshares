"""Public village meetings, volunteer places and advisory polls."""

import json
import re
import sqlite3
from datetime import UTC, datetime
from typing import Any

from .offer_repository import Record

SCHEMA = """
CREATE TABLE IF NOT EXISTS village_meetings (
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, title TEXT NOT NULL, starts INTEGER NOT NULL,
 zone TEXT NOT NULL, venue TEXT NOT NULL, accessibility TEXT NOT NULL, contact TEXT NOT NULL,
 cancelled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS village_meeting_notices (
 id INTEGER PRIMARY KEY, meeting INTEGER NOT NULL REFERENCES village_meetings(id),
 posted INTEGER NOT NULL, notice TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS village_tasks (
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, task TEXT NOT NULL, starts INTEGER NOT NULL,
 zone TEXT NOT NULL, coordinator INTEGER NOT NULL REFERENCES users(id), places INTEGER NOT NULL
 CHECK(places > 0), delete_after INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS village_bookings (
 task INTEGER NOT NULL REFERENCES village_tasks(id), resident INTEGER NOT NULL REFERENCES users(id),
 contact TEXT NOT NULL, PRIMARY KEY(task, resident)
);
CREATE TABLE IF NOT EXISTS village_polls (
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, question TEXT NOT NULL, options TEXT NOT NULL,
 closed INTEGER, response TEXT, responded INTEGER
);
CREATE TABLE IF NOT EXISTS village_votes (
 poll INTEGER NOT NULL REFERENCES village_polls(id), resident INTEGER NOT NULL REFERENCES users(id),
 choice INTEGER NOT NULL, PRIMARY KEY(poll, resident)
);
"""

ROUTE = re.compile(r"community/([A-Za-z0-9_-]+)(?:/(volunteers|polls)/([1-9][0-9]{0,17}))?")


def methods(route: re.Match[str] | None) -> tuple[str, ...]:
    if not route:
        return ()
    if not route[2]:
        return ("GET", "HEAD")
    return ("PUT", "DELETE") if route[2] == "volunteers" else ("PUT",)


def stamp(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def purge_contacts(db: sqlite3.Connection, now: int) -> int:
    return db.execute(
        "DELETE FROM village_bookings WHERE task IN "
        "(SELECT id FROM village_tasks WHERE delete_after <= ?)",
        (now,),
    ).rowcount


def _meetings(db: sqlite3.Connection, project: str) -> list[Record]:
    rows = db.execute(
        "SELECT * FROM village_meetings WHERE project=? ORDER BY starts,id", (project,)
    )
    result = []
    for row in rows:
        notices = db.execute(
            "SELECT posted,notice FROM village_meeting_notices WHERE meeting=? ORDER BY id",
            (row["id"],),
        )
        result.append(
            {
                **dict(row),
                "starts": stamp(row["starts"]),
                "cancelled": bool(row["cancelled"]),
                "notices": [{"posted": stamp(n["posted"]), "notice": n["notice"]} for n in notices],
            }
        )
    return result


def _tasks(db: sqlite3.Connection, project: str, viewer: int | None, now: int) -> list[Record]:
    rows = db.execute(
        "SELECT t.*,u.username FROM village_tasks t JOIN users u ON u.id=t.coordinator "
        "WHERE project=? ORDER BY starts,t.id",
        (project,),
    )
    result = []
    for row in rows:
        task = row["id"]
        count = db.execute(
            "SELECT COUNT(*) FROM village_bookings WHERE task=?", (task,)
        ).fetchone()[0]
        item = {
            "id": task,
            "task": row["task"],
            "coordinator": row["username"],
            "starts": stamp(row["starts"]),
            "zone": row["zone"],
            "places": row["places"],
            "remaining": row["places"] - count,
            "open": now < row["starts"],
            "delete_after": stamp(row["delete_after"]),
        }
        if viewer is not None and now < row["delete_after"]:
            own = db.execute(
                "SELECT contact FROM village_bookings WHERE task=? AND resident=?", (task, viewer)
            ).fetchone()
            if own:
                item["my_contact"] = own["contact"]
            if viewer == row["coordinator"]:
                contacts = db.execute(
                    "SELECT u.username,b.contact FROM village_bookings b "
                    "JOIN users u ON u.id=b.resident WHERE b.task=? ORDER BY u.username",
                    (task,),
                )
                item["volunteers"] = [dict(r) for r in contacts]
        result.append(item)
    return result


def _polls(db: sqlite3.Connection, project: str, viewer: int | None) -> list[Record]:
    result = []
    for row in db.execute("SELECT * FROM village_polls WHERE project=? ORDER BY id", (project,)):
        poll = row["id"]
        options = json.loads(row["options"])
        item = {
            "id": poll,
            "question": row["question"],
            "options": options,
            "closed": stamp(row["closed"]) if row["closed"] is not None else None,
            "response": row["response"],
            "responded": stamp(row["responded"]) if row["responded"] is not None else None,
        }
        if row["closed"] is not None:
            counts = dict(
                db.execute(
                    "SELECT choice,COUNT(*) FROM village_votes WHERE poll=? GROUP BY choice",
                    (poll,),
                ).fetchall()
            )
            item["counts"] = [counts.get(i, 0) for i in range(len(options))]
        vote = db.execute(
            "SELECT choice FROM village_votes WHERE poll=? AND resident=?", (poll, viewer)
        ).fetchone()
        if vote is not None:
            item["my_choice"] = vote["choice"]
        result.append(item)
    return result


def handle(
    db: sqlite3.Connection,
    route: re.Match[str],
    method: str,
    data: dict[str, object],
    user: sqlite3.Row | None,
    now: int,
) -> tuple[dict[str, Any], int]:
    from .charity import active_project_ids, appeal_link

    project, kind, target = route.groups()
    viewer = user["id"] if user is not None else None
    purge_contacts(db, now)
    if not kind:
        return {
            "meetings": _meetings(db, project),
            "volunteers": _tasks(db, project, viewer, now),
            "polls": _polls(db, project, viewer),
            "appeal": appeal_link(project, active_project_ids(db)),
            "viewer": user["username"] if user is not None else None,
        }, 200
    if viewer is None:
        return {"error": "Sign in to participate."}, 401
    if kind == "polls":
        row = db.execute(
            "SELECT options,closed FROM village_polls WHERE project=? AND id=?", (project, target)
        ).fetchone()
        if not row:
            return {"error": "Advisory poll not found."}, 404
        if row["closed"] is not None:
            return {"error": "This advisory poll is closed."}, 409
        choice = data.get("choice")
        if (
            set(data) != {"choice"}
            or type(choice) is not int
            or not 0 <= choice < len(json.loads(row["options"]))
        ):
            return {"error": "Choose one of the published options."}, 400
        db.execute(
            "INSERT INTO village_votes(poll,resident,choice) VALUES(?,?,?) "
            "ON CONFLICT(poll,resident) DO UPDATE SET choice=excluded.choice",
            (target, viewer, choice),
        )
        return {"saved": True}, 200
    row = db.execute(
        "SELECT starts,places FROM village_tasks WHERE project=? AND id=?", (project, target)
    ).fetchone()
    if not row:
        return {"error": "Volunteer task not found."}, 404
    if method == "DELETE":
        if data:
            return {"error": "Expected an empty JSON object."}, 400
        db.execute("DELETE FROM village_bookings WHERE task=? AND resident=?", (target, viewer))
        return {"released": True}, 200
    if now >= row["starts"]:
        return {"error": "Bookings for this task are closed."}, 409
    contact = data.get("contact")
    if (
        set(data) != {"contact"}
        or not isinstance(contact, str)
        or not 1 <= len(contact.strip()) <= 240
        or re.search(r"[\x00-\x1f\ud800-\udfff]", contact)
    ):
        return {"error": "Enter a contact of 1–240 characters for the coordinator."}, 400
    existing = db.execute(
        "SELECT 1 FROM village_bookings WHERE task=? AND resident=?", (target, viewer)
    ).fetchone()
    count = db.execute("SELECT COUNT(*) FROM village_bookings WHERE task=?", (target,)).fetchone()[
        0
    ]
    if not existing and count >= row["places"]:
        return {"error": "All volunteer places have been claimed."}, 409
    db.execute(
        "INSERT INTO village_bookings(task,resident,contact) VALUES (?,?,?) "
        "ON CONFLICT(task,resident) DO UPDATE SET contact=excluded.contact",
        (target, viewer, contact.strip()),
    )
    return {"claimed": True}, 200

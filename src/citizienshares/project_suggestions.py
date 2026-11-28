"""Resident ideas linked to a project and the project author's public replies."""

import re
import sqlite3

from . import demand_checks, participation
from .community import stamp

ROUTE = re.compile(
    r"projects/([A-Za-z0-9_-]+)/suggestions(?:/([1-9][0-9]{0,18})"
    r"(/reply|/demand(?:/interest|/decision)?)?)?"
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS project_suggestions (
    idea_id INTEGER PRIMARY KEY REFERENCES ideas(id) ON DELETE CASCADE,
    project_id TEXT NOT NULL,
    reply_author INTEGER REFERENCES users(id),
    reply_body TEXT,
    replied_at INTEGER
);
CREATE INDEX IF NOT EXISTS suggestions_by_project ON project_suggestions(project_id, idea_id);
"""


def methods(route: re.Match[str]) -> tuple[str, ...]:
    if route[3] == "/demand/interest":
        return ("PUT", "DELETE")
    return ("PUT",) if route[2] else ("GET", "HEAD")


def _listing(
    db: sqlite3.Connection, project: str, can_reply: bool, user: sqlite3.Row | None, now: int
) -> participation.Result:
    checks = demand_checks.for_project(db, project, user["id"] if user else None, now)
    rows = db.execute(
        """SELECT i.id, i.title, i.body, i.created_at, author.username,
                  s.reply_body, s.replied_at, responder.username AS reply_username
           FROM project_suggestions s JOIN ideas i ON i.id = s.idea_id
           JOIN users author ON author.id = i.user_id
           LEFT JOIN users responder ON responder.id = s.reply_author
           WHERE s.project_id = ? ORDER BY i.id DESC""",
        (project,),
    )
    suggestions = []
    for row in rows:
        reply = None
        if row["reply_body"] is not None:
            reply = {
                "username": row["reply_username"],
                "body": row["reply_body"],
                "created_at": stamp(row["replied_at"]),
            }
        suggestion = {key: row[key] for key in ("id", "title", "body", "created_at", "username")}
        suggestion["reply"] = reply
        if row["id"] in checks:
            suggestion["demand"] = checks[row["id"]]
        suggestions.append(suggestion)
    result: dict[str, object] = {"suggestions": suggestions, "can_reply": can_reply}
    if checks:
        result.update(server_now=stamp(now), viewer=user["username"] if user else None)
    return result, 200


def handle(
    db: sqlite3.Connection,
    route: re.Match[str],
    method: str,
    owner: str,
    data: dict[str, object],
    user: sqlite3.Row | None,
    now: int,
) -> participation.Result:
    project, idea_id, action = route.groups()
    can_reply = user is not None and user["username"] == owner
    if idea_id is None:
        return _listing(db, project, can_reply, user, now)
    if user is None:
        return {"error": "Sign in to participate."}, 401
    if int(idea_id) > participation.SQLITE_MAX_ID:
        return {"error": "Idea not found."}, 404
    idea = db.execute(
        """SELECT i.user_id, s.project_id FROM ideas i
           LEFT JOIN project_suggestions s ON s.idea_id = i.id WHERE i.id = ?""",
        (idea_id,),
    ).fetchone()
    if idea is None:
        return {"error": "Idea not found."}, 404
    if action and idea["project_id"] != project:
        return {"error": "Suggestion not found on this project."}, 404
    if action and action.startswith("/demand"):
        error = demand_checks.change(
            db, int(idea_id), action, method, data, user["id"], can_reply, now
        )
        if error is not None:
            return error
    elif action == "/reply":
        if not can_reply:
            return {"error": "Only the project author can reply."}, 403
        body = data.get("body")
        if set(data) != {"body"} or not participation.valid_text(body, 1, 1500):
            return {"error": "Use 1–1,500 characters for your reply."}, 400
        db.execute(
            """UPDATE project_suggestions SET reply_body = ?, reply_author = ?, replied_at = ?
               WHERE idea_id = ? AND reply_body IS NOT ?""",
            (body.strip(), user["id"], now, idea_id, body.strip()),
        )
    else:
        if data:
            return {"error": "Expected an empty JSON object."}, 400
        if idea["user_id"] != user["id"]:
            return {"error": "Only the idea author can link it to a project."}, 403
        if idea["project_id"] is None:
            db.execute(
                "INSERT INTO project_suggestions (idea_id, project_id) VALUES (?, ?)",
                (idea_id, project),
            )
        elif idea["project_id"] != project:
            return {"error": "This idea is already linked to another project."}, 409
    return _listing(db, project, can_reply, user, now)

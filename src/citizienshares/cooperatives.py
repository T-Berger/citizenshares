"""Private cooperative project workspaces attached to resident accounts."""

import hashlib
import re
import secrets
import sqlite3
from uuid import uuid4

from . import scic_ballots, scic_members, scic_statutes, scic_workflow
from .coop_records import fields as _fields
from .coop_records import timestamp
from .participation import Result

SCHEMA = """
CREATE TABLE IF NOT EXISTS coop_projects (
    id TEXT PRIMARY KEY, manager INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL, cooperative TEXT NOT NULL, description TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('planning','active','paused','completed')),
    next_milestone TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS coop_by_manager ON coop_projects(manager);
CREATE TABLE IF NOT EXISTS coop_members (
    project TEXT NOT NULL REFERENCES coop_projects(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY (project, user_id)
);
CREATE INDEX IF NOT EXISTS coop_by_member ON coop_members(user_id, project);
CREATE TABLE IF NOT EXISTS coop_invitations (
    token_hash BLOB PRIMARY KEY, project TEXT NOT NULL REFERENCES coop_projects(id),
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS coop_pending ON coop_invitations(project, expires);
CREATE TABLE IF NOT EXISTS coop_updates (
    id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES coop_projects(id),
    title TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS coop_updates_project ON coop_updates(project);
CREATE TABLE IF NOT EXISTS coop_replies (
    id TEXT PRIMARY KEY, update_id TEXT NOT NULL REFERENCES coop_updates(id),
    author INTEGER NOT NULL REFERENCES users(id), body TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS coop_replies_update ON coop_replies(update_id);
"""

ROUTE = re.compile(
    r"cooperatives(?:/(?P<redeem>redeem)|/(?P<project>[0-9a-f]{32})(?:"
    r"/(?P<updates>updates)(?:/(?P<update>[0-9a-f]{32})/replies)?"
    r"|/(?P<formation>formation)(?:/(?P<step>[a-z-]{1,40}))?"
    r"|/(?P<register>register)(?:/(?P<member_id>[0-9a-f]{32})/"
    r"(?P<member_action>mandate|exit|readmit))?"
    r"|/(?P<ballots>ballots)(?:/(?P<ballot_id>[0-9a-f]{32})"
    r"(?:/(?P<ballot_action>vote|close|proxy|minutes|signature))?)?"
    r"|/(?P<statutes>statutes)(?:/(?P<edition>[1-9][0-9]{0,8})"
    r"(?:/(?P<statute_action>review|signature))?)?"
    r"|/(?P<invitations>invitations)|/(?P<members>members))?)?"
)
INVITE_LIFETIME = 7 * 24 * 60 * 60
PROJECT_FIELDS = {
    "name": (1, 120),
    "cooperative": (1, 120),
    "description": (0, 1000),
    "status": (1, 12),
    "next_milestone": (0, 250),
}
UPDATE_FIELDS = {"title": (1, 120), "body": (1, 2000)}
REPLY_FIELDS = {"body": (1, 2000)}
VISIBLE_PROJECTS = """
SELECT p.id, p.name, p.cooperative, p.description, p.status, p.next_milestone,
       CASE WHEN p.manager = :user THEN 'manager' ELSE 'shareholder' END AS role
FROM coop_projects p
WHERE (p.manager = :user OR EXISTS (
    SELECT 1 FROM coop_members m WHERE m.project = p.id AND m.user_id = :user
))
"""


def prepare_governance(db: sqlite3.Connection) -> None:
    # These project tables are additive. Existing workspaces may have a newer account schema.
    # Create them together before opening the request's read or write transaction.
    if db.execute(
        "SELECT 1 FROM sqlite_schema WHERE name='scic_members' AND type='table'"
    ).fetchone():
        return
    db.executescript(
        "BEGIN IMMEDIATE;\n"
        + scic_members.SCHEMA
        + scic_statutes.SCHEMA
        + scic_ballots.SCHEMA
        + "COMMIT;"
    )


def methods(route: re.Match[str]) -> tuple[str, ...]:
    if route["register"] or route["ballots"] or route["statutes"]:
        if route["ballot_action"] == "minutes":
            return ("GET", "HEAD")
        if route["member_action"] or route["ballot_action"] or route["statute_action"]:
            return ("POST",)
        if route["ballot_id"] or route["edition"]:
            return ("GET", "HEAD")
        return ("GET", "HEAD", "POST")
    if route["redeem"] or route["updates"]:
        return ("POST",)
    if route["formation"]:
        return ("PUT",) if route["step"] else ("POST",)
    if route["members"]:
        return ("DELETE",)
    if route["invitations"]:
        return ("POST", "DELETE")
    return ("GET", "HEAD", "PUT" if route["project"] else "POST")


def _project(db: sqlite3.Connection, user: int, project: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = db.execute(
        VISIBLE_PROJECTS + " AND p.id = :project", {"user": user, "project": project}
    ).fetchone()
    return row


def _details(db: sqlite3.Connection, project: sqlite3.Row, now: int) -> Result:
    project_id = project["id"]
    updates = {
        row["id"]: dict(row, replies=[])
        for row in db.execute(
            """SELECT u.id, u.title, u.body, u.created_at, a.username AS author, 'manager' AS role
               FROM coop_updates u JOIN coop_projects p ON p.id=u.project
               JOIN users a ON a.id=p.manager WHERE u.project=? ORDER BY u.rowid DESC""",
            (project_id,),
        )
    }
    for row in db.execute(
        """SELECT r.update_id, r.id, r.body, r.created_at, a.username AS author,
                  CASE WHEN r.author=p.manager THEN 'manager' ELSE 'shareholder' END AS role
           FROM coop_replies r JOIN coop_updates u ON u.id=r.update_id
           JOIN coop_projects p ON p.id=u.project JOIN users a ON a.id=r.author
           WHERE u.project=? ORDER BY r.rowid""",
        (project_id,),
    ):
        reply = dict(row)
        updates[reply.pop("update_id")]["replies"].append(reply)
    result: dict[str, object] = {
        "project": dict(project),
        "updates": list(updates.values()),
        "formation": scic_workflow.details(db, project_id),
    }
    if project["role"] == "manager":
        members = db.execute(
            """SELECT u.username FROM coop_members m JOIN users u ON u.id=m.user_id
               WHERE m.project=? ORDER BY u.username""",
            (project_id,),
        )
        result["members"] = [dict(row) for row in members]
        result["pending_invitations"] = db.execute(
            "SELECT COUNT(*) FROM coop_invitations WHERE project=? AND expires>?", (project_id, now)
        ).fetchone()[0]
    return result, 200


def _save_project(
    db: sqlite3.Connection, user_id: int, data: dict[str, object], project_id: str | None
) -> Result:
    fields = _fields(data, PROJECT_FIELDS)
    if fields["status"] not in {"planning", "active", "paused", "completed"}:
        raise ValueError("Choose a listed project status.")
    if project_id is None:
        project_id = uuid4().hex
        db.execute(
            """INSERT INTO coop_projects
               (id,manager,name,cooperative,description,status,next_milestone)
               VALUES (:id,:manager,:name,:cooperative,:description,:status,:next_milestone)""",
            {**fields, "id": project_id, "manager": user_id},
        )
        status = 201
    else:
        db.execute(
            """UPDATE coop_projects SET name=:name,cooperative=:cooperative,
               description=:description,status=:status,next_milestone=:next_milestone
               WHERE id=:id AND manager=:manager""",
            {**fields, "id": project_id, "manager": user_id},
        )
        status = 200
    return {"project": {**fields, "id": project_id, "role": "manager"}}, status


def _invite(db: sqlite3.Connection, project_id: str, method: str, now: int) -> Result:
    db.execute("DELETE FROM coop_invitations WHERE project=? AND expires<=?", (project_id, now))
    if method == "DELETE":
        deleted = db.execute("DELETE FROM coop_invitations WHERE project=?", (project_id,))
        return {"cancelled": deleted.rowcount}, 200
    token = secrets.token_urlsafe(32)
    expires = now + INVITE_LIFETIME
    db.execute(
        "INSERT INTO coop_invitations (token_hash,project,expires) VALUES (?,?,?)",
        (hashlib.sha256(token.encode()).digest(), project_id, expires),
    )
    return {"token": token, "expires_at": timestamp(expires)}, 201


def _redeem(db: sqlite3.Connection, data: dict[str, object], user_id: int, now: int) -> Result:
    token = data.get("token")
    if (
        set(data) != {"token"}
        or not isinstance(token, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
    ):
        return {"error": "Enter the invitation code shared by your project manager."}, 400
    digest = hashlib.sha256(token.encode()).digest()
    invite = db.execute(
        "SELECT project FROM coop_invitations WHERE token_hash=? AND expires>?", (digest, now)
    ).fetchone()
    if invite is None:
        return {"error": "This invitation is unavailable. Ask the manager for a new one."}, 404
    project_id = invite["project"]
    if _project(db, user_id, project_id) is not None:
        return {"error": "You already have access to this project."}, 409
    # The account handler serializes the membership grant and token consumption in one transaction.
    db.execute("INSERT INTO coop_members (project,user_id) VALUES (?,?)", (project_id, user_id))
    db.execute("DELETE FROM coop_invitations WHERE token_hash=?", (digest,))
    project = _project(db, user_id, project_id)
    assert project is not None
    return {"project": dict(project)}, 200


def _post(
    db: sqlite3.Connection,
    project: sqlite3.Row,
    update_id: str | None,
    data: dict[str, object],
    user: sqlite3.Row,
    now: int,
) -> Result:
    fields = _fields(data, REPLY_FIELDS if update_id else UPDATE_FIELDS)
    record = {**fields, "id": uuid4().hex, "created_at": timestamp(now)}
    if update_id:
        if not db.execute(
            "SELECT 1 FROM coop_updates WHERE id=? AND project=?", (update_id, project["id"])
        ).fetchone():
            return {"error": "Update not found."}, 404
        db.execute(
            """INSERT INTO coop_replies (id,update_id,author,body,created_at)
               VALUES (:id,:update,:author,:body,:created_at)""",
            {**record, "update": update_id, "author": user["id"]},
        )
        return {"reply": {**record, "author": user["username"], "role": project["role"]}}, 201
    db.execute(
        """INSERT INTO coop_updates (id,project,title,body,created_at)
           VALUES (:id,:project,:title,:body,:created_at)""",
        {**record, "project": project["id"]},
    )
    return {"update": {**record, "author": user["username"], "role": "manager", "replies": []}}, 201


def handle(
    db: sqlite3.Connection,
    route: re.Match[str],
    method: str,
    data: dict[str, object],
    user: sqlite3.Row | None,
    now: int,
) -> Result:
    if user is None:
        return {"error": "Sign in to open your cooperative workspace."}, 401
    user_id = user["id"]
    if route["redeem"]:
        return _redeem(db, data, user_id, now)
    project_id = route["project"]
    reading = method in {"GET", "HEAD"}
    if not project_id:
        if reading:
            rows = db.execute(VISIBLE_PROJECTS + " ORDER BY p.rowid DESC", {"user": user_id})
            return {"username": user["username"], "projects": [dict(row) for row in rows]}, 200
        return _save_project(db, user_id, data, None)
    project = _project(db, user_id, project_id)
    if project is None:
        return {"error": "Project not found."}, 404
    if route["register"]:
        return scic_members.handle(
            db, project, user, route["member_id"], route["member_action"], method, data, now
        )
    if route["ballots"]:
        return scic_ballots.handle(
            db, project, user, route["ballot_id"], route["ballot_action"], method, data, now
        )
    if route["statutes"]:
        return scic_statutes.handle(
            db, project, user, route["edition"], route["statute_action"], method, data, now
        )
    if reading:
        return _details(db, project, now)
    if project["role"] != "manager" and not route["update"]:
        return {"error": "Only the project manager can make this change."}, 403
    if route["formation"]:
        if not route["step"]:
            if data:
                return {"error": "Expected an empty JSON object."}, 400
            return scic_workflow.start(db, project_id)
        revision = data.get("revision", 0)
        fields = _fields(
            {key: value for key, value in data.items() if key != "revision"},
            {"status": (1, 7), "note": (0, 300)},
        )
        return scic_workflow.update(
            db, project_id, route["step"], fields["status"], fields["note"], revision
        )
    if route["updates"]:
        return _post(db, project, route["update"], data, user, now)
    if method == "PUT":
        return _save_project(db, user_id, data, project_id)
    if route["invitations"]:
        if data:
            return {"error": "Expected an empty JSON object."}, 400
        return _invite(db, project_id, method, now)
    member = _fields(data, {"username": (3, 32)})["username"]
    removed = db.execute(
        """SELECT m.user_id FROM coop_members m JOIN users u ON u.id=m.user_id
           WHERE m.project=? AND u.username=?""",
        (project_id, member),
    ).fetchone()
    if removed is None:
        return {"error": "Member not found on this project."}, 404
    removed_id = removed["user_id"]
    scic_ballots.revoke_workspace_proxies(db, project_id, removed_id)
    scic_members.revoke_workspace_mandates(db, project_id, removed_id, user_id, now)
    db.execute("DELETE FROM coop_members WHERE project=? AND user_id=?", (project_id, removed_id))
    return {"removed": True}, 200

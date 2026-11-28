"""Member identities and voting mandates in a private cooperative project."""

import sqlite3
import unicodedata
from uuid import uuid4

from . import coop_records
from .offer_repository import Record, positive_integer
from .participation import Result

SCHEMA = """
CREATE TABLE IF NOT EXISTS scic_members (
    id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES coop_projects(id),
    reference TEXT NOT NULL, reference_key TEXT NOT NULL, name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('person','organization')),
    category TEXT NOT NULL CHECK(category IN ('beneficiary','employee','producer','contributor')),
    status TEXT NOT NULL CHECK(status IN ('active','exited')),
    voter_id INTEGER REFERENCES users(id), term INTEGER NOT NULL, revision INTEGER NOT NULL,
    UNIQUE(project,reference_key), CHECK(kind != 'person' OR voter_id IS NOT NULL)
);
CREATE UNIQUE INDEX IF NOT EXISTS scic_individual_identity
    ON scic_members(project,voter_id) WHERE kind='person';
CREATE TABLE IF NOT EXISTS scic_member_events (
    member TEXT NOT NULL REFERENCES scic_members(id), revision INTEGER NOT NULL,
    event TEXT NOT NULL, actor INTEGER NOT NULL REFERENCES users(id), recorded_at TEXT NOT NULL,
    voter_id INTEGER REFERENCES users(id), evidence TEXT NOT NULL, PRIMARY KEY(member,revision)
);
"""
CATEGORIES = {"beneficiary", "employee", "producer", "contributor"}
MEMBERS = """
SELECT m.id,m.reference,m.name,m.kind,m.category,m.status,m.revision,m.term,u.username AS voter
FROM scic_members m LEFT JOIN users u ON u.id=m.voter_id WHERE m.project=?
"""
HISTORY = """
SELECT e.member,e.event,e.revision,e.recorded_at,e.evidence,
       author.username AS actor, voter.username AS voter
FROM scic_member_events e JOIN scic_members m ON m.id=e.member
JOIN users author ON author.id=e.actor LEFT JOIN users voter ON voter.id=e.voter_id
WHERE m.project=?
"""


def _members(db: sqlite3.Connection, project: str, member: str | None = None) -> list[Record]:
    scope = " AND m.id=?" if member else ""
    params = (project, member) if member else (project,)
    members = {
        row["id"]: dict(row, history=[])
        for row in db.execute(MEMBERS + scope + " ORDER BY m.name COLLATE NOCASE,m.id", params)
    }
    for row in db.execute(HISTORY + scope + " ORDER BY e.member,e.revision", params):
        event = dict(row)
        members[event.pop("member")]["history"].append(event)
    return list(members.values())


def _username(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not 1 <= len(value) <= 32 or not value.isascii():
        raise ValueError("Choose a voting account from this project's participants.")
    return value.lower()


def _voter(db: sqlite3.Connection, project: str, value: object) -> int | None:
    username = _username(value)
    if username is None:
        return None
    row = db.execute(
        coop_records.CANDIDATES + " AND u.username=?", (project, project, username)
    ).fetchone()
    if row is None:
        raise ValueError("The voting account must already have access to this project.")
    return int(row["id"])


def _record(
    db: sqlite3.Connection, member_id: str, event: str, evidence: str, actor: int, now: int
) -> None:
    db.execute(
        """INSERT INTO scic_member_events
               (member,revision,event,actor,recorded_at,voter_id,evidence)
           SELECT id,revision,?,?,?,voter_id,? FROM scic_members WHERE id=?""",
        (event, actor, coop_records.timestamp(now), evidence, member_id),
    )


def _admit(
    db: sqlite3.Connection, project: str, actor: int, data: dict[str, object], now: int
) -> Result:
    if "voter" not in data:
        raise ValueError("Supply a voting account or leave the organization mandate unassigned.")
    fields = coop_records.fields(
        {k: v for k, v in data.items() if k != "voter"},
        {
            "reference": (1, 80),
            "kind": (1, 12),
            "name": (1, 120),
            "category": (1, 12),
            "evidence": (1, 250),
        },
    )
    if fields["kind"] not in {"person", "organization"} or fields["category"] not in CATEGORIES:
        raise ValueError("Choose a listed member type and category.")
    if not fields["reference"].isprintable() or not fields["name"].isprintable():
        raise ValueError("Use a single line for the member reference and name.")
    reference_key = " ".join(unicodedata.normalize("NFKC", fields["reference"]).casefold().split())
    previous = db.execute(
        """SELECT m.id,m.kind,m.name,m.category,e.evidence,u.username AS voter
           FROM scic_members m JOIN scic_member_events e ON e.member=m.id AND e.revision=1
           LEFT JOIN users u ON u.id=e.voter_id WHERE m.project=? AND m.reference_key=?""",
        (project, reference_key),
    ).fetchone()
    if previous:
        if all(previous[k] == fields[k] for k in ("kind", "name", "category", "evidence")) and (
            _username(previous["voter"]) == _username(data["voter"])
        ):
            return {"member": _members(db, project, previous["id"])[0]}, 200
        return {"error": "This member reference already has a register entry."}, 409
    voter = _voter(db, project, data["voter"])
    if fields["kind"] == "person":
        if voter is None:
            raise ValueError("Select the individual member's own account.")
        if db.execute(
            "SELECT 1 FROM scic_members WHERE project=? AND kind='person' AND voter_id=?",
            (project, voter),
        ).fetchone():
            return {"error": "This account already has an individual membership record."}, 409
    member = uuid4().hex
    db.execute(
        """INSERT INTO scic_members (id,project,reference,reference_key,kind,name,
                                     category,status,voter_id,revision,term)
           VALUES (:id,:project,:reference,:key,:kind,:name,:category,'active',:voter,1,1)""",
        {**fields, "id": member, "project": project, "key": reference_key, "voter": voter},
    )
    _record(db, member, "admitted", fields["evidence"], actor, now)
    return {"member": _members(db, project, member)[0]}, 201


def _change(
    db: sqlite3.Connection,
    project: str,
    actor: int,
    member_id: str,
    action: str,
    data: dict[str, object],
    now: int,
) -> Result:
    row = db.execute(
        "SELECT * FROM scic_members WHERE project=? AND id=?", (project, member_id)
    ).fetchone()
    if row is None:
        return {"error": "Member not found in this project."}, 404
    expected = (
        {"revision", "evidence", "voter"} if action == "mandate" else {"revision", "evidence"}
    )
    revision = data.get("revision")
    if data.keys() != expected or not positive_integer(revision):
        raise ValueError("Use the current register revision and the fields shown.")
    evidence = coop_records.fields({"evidence": data["evidence"]}, {"evidence": (1, 250)})[
        "evidence"
    ]
    if revision != row["revision"]:
        # An exact replay may arrive after a later update. Return the current record without
        # applying that old instruction a second time.
        prior = (
            db.execute(
                """SELECT e.event,e.evidence,u.username AS voter FROM scic_member_events e
               LEFT JOIN users u ON u.id=e.voter_id WHERE e.member=? AND e.revision=?""",
                (member_id, revision + 1),
            ).fetchone()
            if revision < row["revision"]
            else None
        )
        if (
            prior
            and prior["evidence"] == evidence
            and (
                (action == "exit" and prior["event"] == "exited")
                or (action == "readmit" and prior["event"] == "readmitted")
                or (
                    action == "mandate"
                    and prior["event"].startswith("mandate_")
                    and _username(prior["voter"]) == _username(data["voter"])
                )
            )
        ):
            return {"member": _members(db, project, member_id)[0]}, 200
        return {"error": "This register entry changed. Reload it before recording a decision."}, 409

    voter = row["voter_id"]
    term = row["term"]
    if action == "readmit":
        if row["status"] != "exited":
            return {"error": "Only an exited member can be readmitted."}, 409
        if (
            row["kind"] == "person"
            and not db.execute(
                coop_records.CANDIDATES + " AND u.id=?", (project, project, voter)
            ).fetchone()
        ):
            raise ValueError("Restore this person's workspace access before readmitting them.")
        status, event = "active", "readmitted"
        term += 1
    elif row["status"] != "active":
        return {"error": "This membership has ended."}, 409
    elif action == "exit":
        status, event = "exited", "exited"
        if row["kind"] == "organization":
            voter = None
    elif action == "mandate" and row["kind"] == "organization":
        voter = _voter(db, project, data["voter"])
        if voter == row["voter_id"]:
            return {"error": "This organization already has the selected mandate."}, 409
        status = "active"
        event = "mandate_granted" if row["voter_id"] is None else "mandate_replaced"
        if voter is None:
            event = "mandate_revoked"
    else:
        raise ValueError("Only an organization can appoint a voting representative.")
    db.execute(
        "UPDATE scic_members SET revision=revision+1,term=?,status=?,voter_id=? WHERE id=?",
        (term, status, voter, member_id),
    )
    _record(db, member_id, event, evidence, actor, now)
    return {"member": _members(db, project, member_id)[0]}, 200


def revoke_workspace_mandates(
    db: sqlite3.Connection, project_id: str, user_id: int, actor_id: int, now: int
) -> None:
    """End organization mandates when the manager removes their representative's access."""
    rows = db.execute(
        """SELECT id FROM scic_members WHERE project=? AND voter_id=?
           AND kind='organization' AND status='active'""",
        (project_id, user_id),
    ).fetchall()
    for row in rows:
        db.execute(
            "UPDATE scic_members SET voter_id=NULL, revision=revision+1 WHERE id=?", (row["id"],)
        )
        _record(db, row["id"], "mandate_revoked", "Workspace access removed.", actor_id, now)


def handle(
    db: sqlite3.Connection,
    project: sqlite3.Row,
    user: sqlite3.Row,
    member_id: str | None,
    action: str | None,
    method: str,
    data: dict[str, object],
    now: int,
) -> Result:
    if project["role"] != "manager":
        return {"error": "Only the project manager can access the membership register."}, 403
    project_id = project["id"]
    if method in {"GET", "HEAD"}:
        candidates = db.execute(
            coop_records.CANDIDATES + " ORDER BY u.username", (project_id, project_id)
        )
        return {
            "members": _members(db, project_id),
            "candidates": [u["username"] for u in candidates],
        }, 200
    if member_id and action:
        return _change(db, project_id, user["id"], member_id, action, data, now)
    return _admit(db, project_id, user["id"], data, now)

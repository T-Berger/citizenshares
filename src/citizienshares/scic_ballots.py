"""Member-based resolutions for private cooperative workspaces."""

import json
import re
import sqlite3
from uuid import uuid4

from . import coop_records
from .offer_repository import Record
from .participation import Result

SCHEMA = """
CREATE TABLE IF NOT EXISTS scic_ballots (
    id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES coop_projects(id),
    request_id TEXT NOT NULL, title TEXT NOT NULL, proposal TEXT NOT NULL,
    quorum_percent INTEGER NOT NULL CHECK (quorum_percent BETWEEN 0 AND 100),
    majority TEXT NOT NULL CHECK (majority IN ('simple','two_thirds')),
    allow_proxies INTEGER NOT NULL CHECK (allow_proxies IN (0,1)), statutes_version INTEGER,
    opened_by TEXT NOT NULL, opened_at TEXT NOT NULL,
    closed_by TEXT, closed_at TEXT, result TEXT, signature TEXT, UNIQUE(project, request_id),
    FOREIGN KEY(project, statutes_version) REFERENCES scic_statutes(project,version)
);
CREATE TABLE IF NOT EXISTS scic_ballot_seats (
    ballot TEXT NOT NULL REFERENCES scic_ballots(id),
    member TEXT NOT NULL REFERENCES scic_members(id),
    term INTEGER NOT NULL, name TEXT NOT NULL,
    proxy_id INTEGER REFERENCES users(id), grantor INTEGER REFERENCES users(id),
    mandate_revision INTEGER, proxy_revision INTEGER NOT NULL DEFAULT 0,
    choice TEXT CHECK (choice IN ('for','against','abstain')),
    cast_by INTEGER REFERENCES users(id), cast_at TEXT, PRIMARY KEY(ballot, member)
);
"""

# A seat stays in the quorum denominator even if the member later exits. Only a
# member still in the original admission term can exercise or delegate that seat.
_SEATS = """
SELECT s.*, m.voter_id, m.revision AS member_revision,
       CASE WHEN s.mandate_revision=m.revision AND s.grantor=m.voter_id
            THEN s.proxy_id END AS active_proxy,
       p.username AS proxy_name
FROM scic_ballot_seats s
JOIN scic_members m ON m.id=s.member AND m.term=s.term AND m.status='active'
LEFT JOIN users p ON p.id=s.proxy_id
WHERE s.ballot=?
"""


def revoke_workspace_proxies(db: sqlite3.Connection, project: str, user_id: int) -> None:
    db.execute(
        """UPDATE scic_ballot_seats SET proxy_id=NULL, grantor=NULL, mandate_revision=NULL,
                  proxy_revision=proxy_revision+1
           WHERE ballot IN (SELECT id FROM scic_ballots WHERE project=? AND closed_at IS NULL)
             AND choice IS NULL AND (proxy_id=? OR grantor=?)""",
        (project, user_id, user_id),
    )


def _revision(seat: sqlite3.Row) -> str:
    return f"{seat['member_revision']}:{seat['proxy_revision']}"


def _tally(db: sqlite3.Connection, ballot_id: str) -> dict[str, int]:
    row = db.execute(
        """SELECT COUNT(*) AS eligible, COUNT(choice) AS cast_count,
                  COUNT(CASE WHEN choice='for' THEN 1 END) AS yes,
                  COUNT(CASE WHEN choice='against' THEN 1 END) AS no,
                  COUNT(CASE WHEN choice='abstain' THEN 1 END) AS abstain
           FROM scic_ballot_seats WHERE ballot=?""",
        (ballot_id,),
    ).fetchone()
    return dict(row)


def _ballot(db: sqlite3.Connection, row: sqlite3.Row, user: int) -> Record:
    closed = row["closed_at"] is not None
    data = dict(row)
    del data["request_id"]
    del data["project"]
    result = json.loads(row["result"]) if closed else None
    if result is None:
        counts = db.execute(
            "SELECT COUNT(*) AS eligible, COUNT(choice) AS cast_count "
            "FROM scic_ballot_seats WHERE ballot=?",
            (row["id"],),
        ).fetchone()
        eligible, cast = counts["eligible"], counts["cast_count"]
    else:
        eligible, cast = result["eligible_count"], result["cast_count"]
    seats = []
    if not closed:
        for seat in db.execute(
            _SEATS + " AND (m.voter_id=? OR s.proxy_id=?) ORDER BY s.name, s.member",
            (row["id"], user, user),
        ):
            proxy = seat["active_proxy"]
            standing = seat["voter_id"] == user
            if not standing and proxy != user:
                continue
            voted = seat["choice"] is not None
            seats.append(
                {
                    "id": seat["member"],
                    "name": seat["name"],
                    "has_voted": voted,
                    "can_delegate": bool(row["allow_proxies"]) and standing and not voted,
                    "can_vote": not voted and (proxy or seat["voter_id"]) == user,
                    "proxy_username": seat["proxy_name"] if proxy else None,
                    "revision": _revision(seat),
                }
            )
    data.update(
        status="closed" if closed else "open",
        allow_proxies=bool(row["allow_proxies"]),
        eligible_count=eligible,
        required_for_quorum=(eligible * row["quorum_percent"] + 99) // 100,
        cast_count=cast,
        result=result,
        signature=json.loads(row["signature"]) if row["signature"] else None,
        my_members=seats,
    )
    return data


def _open(
    db: sqlite3.Connection, project: str, user: sqlite3.Row, data: dict[str, object], now: int
) -> Result:
    if set(data) - {
        "title",
        "proposal",
        "quorum_percent",
        "majority",
        "allow_proxies",
        "statutes_version",
        "request_id",
    }:
        raise ValueError("Unexpected ballot fields.")
    request_id = data.get("request_id")
    if not isinstance(request_id, str) or not re.fullmatch("[a-f0-9]{32}", request_id):
        raise ValueError("Provide a valid request ID.")
    fields: Record = dict(
        coop_records.fields(
            {key: data.get(key) for key in ("title", "proposal")},
            {"title": (1, 160), "proposal": (1, 3000)},
        )
    )
    quorum = data.get("quorum_percent")
    majority = data.get("majority")
    allow_proxies = data.get("allow_proxies", False)
    version = data.get("statutes_version")
    if type(quorum) is not int or not 0 <= quorum <= 100:
        raise ValueError("Set a whole-number quorum from 0 to 100 percent (0 means no minimum).")
    if majority not in ("simple", "two_thirds") or type(allow_proxies) is not bool:
        raise ValueError("Choose a listed majority and proxy rule.")
    if version is not None and (type(version) is not int or not 1 <= version <= 2**63 - 1):
        raise ValueError("Select a statutes version for this project.")
    fields.update(
        quorum_percent=quorum,
        majority=majority,
        allow_proxies=allow_proxies,
        statutes_version=version,
    )
    existing = db.execute(
        "SELECT * FROM scic_ballots WHERE project=? AND request_id=?", (project, request_id)
    ).fetchone()
    if existing:
        if any(existing[key] != value for key, value in fields.items()):
            return {"error": "This ballot request was already used for different terms."}, 409
        return {"ballot": _ballot(db, existing, user["id"])}, 200
    if (
        version is not None
        and not db.execute(
            "SELECT 1 FROM scic_statutes WHERE project=? AND version=?", (project, version)
        ).fetchone()
    ):
        raise ValueError("Select a statutes version for this project.")
    if not db.execute(
        "SELECT 1 FROM scic_members WHERE project=? AND status='active' LIMIT 1", (project,)
    ).fetchone():
        return {"error": "Admit at least one member before opening a ballot."}, 409
    ballot_id = uuid4().hex
    db.execute(
        """INSERT INTO scic_ballots
           (id,project,request_id,title,proposal,quorum_percent,majority,allow_proxies,
            statutes_version,opened_at,opened_by)
           VALUES (:id,:project,:request_id,:title,:proposal,:quorum_percent,:majority,
                   :allow_proxies,:statutes_version,:opened_at,:opened_by)""",
        dict(
            fields,
            id=ballot_id,
            project=project,
            request_id=request_id,
            opened_at=coop_records.timestamp(now),
            opened_by=user["username"],
        ),
    )
    db.execute(
        """INSERT INTO scic_ballot_seats (ballot,member,term,name)
           SELECT ?,id,term,name FROM scic_members WHERE project=? AND status='active'""",
        (ballot_id, project),
    )
    new = db.execute("SELECT * FROM scic_ballots WHERE id=?", (ballot_id,)).fetchone()
    return {"ballot": _ballot(db, new, user["id"])}, 201


def _close(db: sqlite3.Connection, row: sqlite3.Row, user: sqlite3.Row, now: int) -> None:
    counts = _tally(db, row["id"])
    yes, no = counts["yes"], counts["no"]
    quorum = counts["cast_count"] * 100 >= counts["eligible"] * row["quorum_percent"]
    passes = yes > no if row["majority"] == "simple" else yes > 0 and 3 * yes >= 2 * (yes + no)
    outcome = "no_quorum" if not quorum else ("adopted" if passes else "rejected")
    result = {
        "for": yes,
        "against": no,
        "abstain": counts["abstain"],
        "quorum_met": quorum,
        "outcome": outcome,
        "eligible_count": counts["eligible"],
        "cast_count": counts["cast_count"],
    }
    db.execute(
        "UPDATE scic_ballots SET closed_at=?, closed_by=?, result=? WHERE id=?",
        (coop_records.timestamp(now), user["username"], json.dumps(result), row["id"]),
    )


def _vote(
    db: sqlite3.Connection,
    row: sqlite3.Row,
    seat: sqlite3.Row,
    user: int,
    data: dict[str, object],
    now: int,
) -> Result | None:
    choice = data.get("choice")
    if set(data) not in (
        {"member_id", "choice"},
        {"member_id", "choice", "revision"},
    ) or choice not in ("for", "against", "abstain"):
        raise ValueError("Choose for, against or abstain.")
    actor = seat["active_proxy"] or seat["voter_id"]
    if actor != user:
        return {"error": "This account cannot cast a vote for that member."}, 403
    if seat["choice"] is not None:
        if seat["cast_by"] == user and seat["choice"] == choice:
            return None
        return {"error": "This member has already voted."}, 409
    if row["closed_at"]:
        return {"error": "This ballot has closed."}, 409
    if "revision" in data and data["revision"] != _revision(seat):
        return {"error": "Voting authority changed. Refresh the ballot."}, 409
    db.execute(
        "UPDATE scic_ballot_seats SET choice=?, cast_by=?, cast_at=? WHERE ballot=? AND member=?",
        (choice, user, coop_records.timestamp(now), row["id"], seat["member"]),
    )
    return None


def _proxy(
    db: sqlite3.Connection, row: sqlite3.Row, seat: sqlite3.Row, user: int, data: dict[str, object]
) -> Result | None:
    if not row["allow_proxies"] or seat["voter_id"] != user:
        return {"error": "This account cannot appoint a proxy for this member."}, 403
    if row["closed_at"] or seat["choice"] is not None:
        return {"error": "This seat can no longer change its proxy."}, 409
    if set(data) != {"member_id", "username", "revision"} or not isinstance(data["revision"], str):
        raise ValueError(
            "Send the proxy username and current revision. Use an empty name to revoke."
        )
    name = coop_records.fields({"username": data["username"]}, {"username": (0, 32)})["username"]
    proxy = None
    if name:
        target = db.execute(
            coop_records.CANDIDATES + " AND u.username=?", (row["project"], row["project"], name)
        ).fetchone()
        if target is None or target["id"] == user:
            raise ValueError("Choose another participant in this workspace as proxy.")
        proxy = target["id"]
    if proxy == seat["active_proxy"]:
        return None
    if data["revision"] != _revision(seat):
        return {"error": "The mandate or proxy changed. Refresh and review this seat."}, 409
    db.execute(
        """UPDATE scic_ballot_seats SET proxy_id=?,grantor=?,mandate_revision=?,
           proxy_revision=proxy_revision+1 WHERE ballot=? AND member=?""",
        (proxy, user, seat["member_revision"], row["id"], seat["member"]),
    )
    return None


def handle(
    db: sqlite3.Connection,
    project: sqlite3.Row,
    user: sqlite3.Row,
    ballot_id: str | None,
    action: str | None,
    method: str,
    data: dict[str, object],
    now: int,
) -> Result:
    manager = project["role"] == "manager"
    reading = method in ("GET", "HEAD")
    if ballot_id is None:
        if reading:
            rows = db.execute(
                "SELECT * FROM scic_ballots WHERE project=? ORDER BY rowid DESC", (project["id"],)
            )
            return {"ballots": [_ballot(db, row, user["id"]) for row in rows]}, 200
        if not manager:
            return {"error": "Only the project manager can open a ballot."}, 403
        return _open(db, project["id"], user, data, now)

    row = db.execute(
        "SELECT * FROM scic_ballots WHERE project=? AND id=?", (project["id"], ballot_id)
    ).fetchone()
    if row is None:
        return {"error": "Ballot not found."}, 404
    if reading:
        if action == "minutes" and row["closed_at"] is None:
            return {"error": "Close the ballot to record its resolution."}, 409
        details = _ballot(db, row, user["id"])
        if action == "minutes":
            del details["my_members"]
            return {"minutes": details}, 200
        return {"ballot": details}, 200
    if action == "close":
        if not manager:
            return {"error": "Only the project manager can close a ballot."}, 403
        if data:
            raise ValueError("Expected an empty JSON object.")
        if row["closed_at"] is None:
            _close(db, row, user, now)
            row = db.execute("SELECT * FROM scic_ballots WHERE id=?", (ballot_id,)).fetchone()
    elif action == "signature":
        if not manager:
            return {"error": "Only the project manager can record signed minutes."}, 403
        if row["closed_at"] is None:
            return {"error": "Close the ballot before recording signed minutes."}, 409
        evidence = coop_records.fields(data, {"evidence": (1, 240)})["evidence"]
        if row["signature"]:
            if json.loads(row["signature"])["evidence"] != evidence:
                return {"error": "A signed minutes reference is already recorded."}, 409
        else:
            signature = {
                "evidence": evidence,
                "recorded_at": coop_records.timestamp(now),
                "recorded_by": user["username"],
            }
            db.execute(
                "UPDATE scic_ballots SET signature=? WHERE id=?", (json.dumps(signature), ballot_id)
            )
            row = db.execute("SELECT * FROM scic_ballots WHERE id=?", (ballot_id,)).fetchone()
    elif action in ("vote", "proxy"):
        member = data.get("member_id")
        if not isinstance(member, str) or not re.fullmatch("[a-f0-9]{32}", member):
            raise ValueError("Select a registered member.")
        seat = db.execute(_SEATS + " AND s.member=?", (ballot_id, member)).fetchone()
        if seat is None:
            return {"error": "This membership is ineligible for this ballot."}, 403
        if action == "vote":
            error_response = _vote(db, row, seat, user["id"], data, now)
        else:
            error_response = _proxy(db, row, seat, user["id"], data)
        if error_response is not None:
            return error_response
    else:
        return {"error": "Ballot action not found."}, 404
    return {"ballot": _ballot(db, row, user["id"])}, 200

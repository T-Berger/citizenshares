"""A project organizer's demand check on a resident suggestion."""

import re
import sqlite3
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .community import stamp
from .participation import Result, valid_text

SCHEMA = """
CREATE TABLE IF NOT EXISTS demand_checks (
    idea_id INTEGER PRIMARY KEY REFERENCES project_suggestions(idea_id) ON DELETE CASCADE,
    question TEXT NOT NULL, target INTEGER NOT NULL CHECK(target > 0),
    deadline INTEGER NOT NULL, time_zone TEXT NOT NULL, decision_date TEXT NOT NULL,
    outcome TEXT CHECK(outcome IN ('proceed','revise','pause')),
    reason TEXT, next_action TEXT, published_at INTEGER
);
CREATE TABLE IF NOT EXISTS demand_interests (
    idea_id INTEGER NOT NULL REFERENCES demand_checks(idea_id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY (idea_id, user_id)
);
"""

DEADLINE_FORMAT = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.0{1,6})?)?"
    r"(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)?"
)


def for_project(
    db: sqlite3.Connection, project: str, viewer: int | None, now: int
) -> dict[int, dict[str, object]]:
    rows = db.execute(
        """SELECT d.*,
           (SELECT count(*) FROM demand_interests i WHERE i.idea_id=d.idea_id) AS count,
           EXISTS(SELECT 1 FROM demand_interests i WHERE i.idea_id=d.idea_id
                  AND i.user_id=?) AS my_interest
           FROM project_suggestions s JOIN demand_checks d ON d.idea_id=s.idea_id
           WHERE s.project_id=?""",
        (viewer, project),
    )
    checks = {}
    for row in rows:
        check = {
            key: row[key] for key in ("question", "target", "time_zone", "decision_date", "count")
        }
        check["deadline"] = stamp(row["deadline"])
        check["closed"] = now >= row["deadline"] or row["outcome"] is not None
        check["decision"] = None
        if row["outcome"] is not None:
            check["decision"] = {
                "outcome": row["outcome"],
                "reason": row["reason"],
                "next_action": row["next_action"],
                "published_at": stamp(row["published_at"]),
            }
        if viewer is not None:
            check["my_interest"] = bool(row["my_interest"])
        checks[row["idea_id"]] = check
    return checks


def _schedule(deadline: object, zone_name: object, decision_date: object) -> tuple[int, str, str]:
    if (
        not isinstance(deadline, str)
        or not DEADLINE_FORMAT.fullmatch(deadline)
        or not isinstance(zone_name, str)
        or not 1 <= len(zone_name) <= 128
        or not isinstance(decision_date, str)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", decision_date)
    ):
        raise ValueError("Enter a deadline, its time zone and the expected decision date.")
    try:
        zone = ZoneInfo(zone_name)
        value = datetime.fromisoformat(deadline)
        decision = date.fromisoformat(decision_date)
        if value.tzinfo is None:
            # A local wall time can correspond to zero, one or two real instants.
            instants = set()
            for fold in (0, 1):
                instant = value.replace(tzinfo=zone, fold=fold).astimezone(UTC)
                if instant.astimezone(zone).replace(tzinfo=None) == value:
                    instants.add(instant)
            if len(instants) != 1:
                raise ValueError("ambiguous or missing local time")
            instant = instants.pop()
        else:
            instant = value.astimezone(UTC)
            if (
                not deadline.endswith("Z")
                and instant.astimezone(zone).utcoffset() != value.utcoffset()
            ):
                raise ValueError("offset differs from the time zone")
        local_day = instant.astimezone(zone).date()
        timestamp = int(instant.timestamp())
    except (ValueError, OverflowError, OSError, ZoneInfoNotFoundError) as exc:
        raise ValueError(
            "Choose a valid date and time in the named time zone. "
            "During a clock change, choose an unambiguous time or specify the offset."
        ) from exc
    if decision < local_day:
        raise ValueError("Choose a decision date on or after the local deadline date.")
    return timestamp, zone_name, decision_date


def _publish(
    db: sqlite3.Connection,
    idea_id: int,
    check: sqlite3.Row | None,
    data: dict[str, object],
    now: int,
) -> Result | None:
    question, target = data.get("question"), data.get("target")
    if (
        data.keys() != {"question", "target", "deadline", "time_zone", "decision_date"}
        or not valid_text(question, 1, 300)
        or type(target) is not int
        or not 1 <= target <= 1_000_000
    ):
        return {
            "error": "Enter a question of 1–300 characters and a target of 1–1,000,000 residents."
        }, 400
    try:
        deadline, zone, decision_date = _schedule(
            data["deadline"], data["time_zone"], data["decision_date"]
        )
    except ValueError as exc:
        return {"error": str(exc)}, 400
    fields = (question.strip(), target, deadline, zone, decision_date)
    if check is not None:
        if (
            tuple(
                check[key]
                for key in ("question", "target", "deadline", "time_zone", "decision_date")
            )
            != fields
        ):
            return {"error": "This suggestion already has a published demand check."}, 409
    elif deadline <= now:
        return {"error": "Choose a response deadline in the future."}, 400
    else:
        db.execute(
            """INSERT INTO demand_checks
               (idea_id, question, target, deadline, time_zone, decision_date)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (idea_id, *fields),
        )
    return None


def _decide(
    db: sqlite3.Connection, idea_id: int, check: sqlite3.Row, data: dict[str, object], now: int
) -> Result | None:
    if now < check["deadline"]:
        return {
            "error": "The organizer can publish a decision once the response deadline passes."
        }, 409
    outcome, reason, next_action = data.get("outcome"), data.get("reason"), data.get("next_action")
    if (
        data.keys() != {"outcome", "reason", "next_action"}
        or outcome not in ("proceed", "revise", "pause")
        or not valid_text(reason, 1, 1500)
        or not valid_text(next_action, 1, 1500)
    ):
        return {
            "error": "Choose proceed, revise or pause. Give a reason and next action "
            "(1–1,500 characters each)."
        }, 400
    fields = (outcome, reason.strip(), next_action.strip())
    if check["outcome"] is None:
        db.execute(
            "UPDATE demand_checks SET outcome=?, reason=?, next_action=?, published_at=? "
            "WHERE idea_id=?",
            (*fields, now, idea_id),
        )
    elif tuple(check[key] for key in ("outcome", "reason", "next_action")) != fields:
        return {"error": "The organizer has already published a decision."}, 409
    return None


def change(
    db: sqlite3.Connection,
    idea_id: int,
    action: str,
    method: str,
    data: dict[str, object],
    user_id: int,
    organizer: bool,
    now: int,
) -> Result | None:
    if action != "/demand/interest" and not organizer:
        return {
            "error": "Only the project organizer can publish the demand check or its decision."
        }, 403
    check = db.execute("SELECT * FROM demand_checks WHERE idea_id=?", (idea_id,)).fetchone()
    if action == "/demand":
        return _publish(db, idea_id, check, data, now)
    if check is None:
        return {"error": "Demand check not found."}, 404
    if action == "/demand/decision":
        return _decide(db, idea_id, check, data, now)
    if data:
        return {"error": "Expected an empty JSON object."}, 400
    if now >= check["deadline"] or check["outcome"] is not None:
        return {"error": "This demand check is closed."}, 409
    if method == "DELETE":
        db.execute("DELETE FROM demand_interests WHERE idea_id=? AND user_id=?", (idea_id, user_id))
    else:
        db.execute(
            "INSERT INTO demand_interests (idea_id, user_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
            (idea_id, user_id),
        )
    return None

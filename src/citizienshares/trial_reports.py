"""Public trial results published by the resident who organizes a project."""

import sqlite3

from .community import stamp
from .participation import Result, valid_text

SCHEMA = """
CREATE TABLE IF NOT EXISTS project_trial_reports (
    project TEXT PRIMARY KEY,
    expected_turnout INTEGER NOT NULL CHECK(expected_turnout >= 0),
    actual_turnout INTEGER NOT NULL CHECK(actual_turnout >= 0),
    budget_minor INTEGER NOT NULL CHECK(budget_minor >= 0),
    actual_cost_minor INTEGER NOT NULL CHECK(actual_cost_minor >= 0),
    next_steps TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision > 0),
    published_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
);
"""
QUANTITIES = ("expected_turnout", "actual_turnout", "budget_minor", "actual_cost_minor")
REPORT_FIELDS = (*QUANTITIES, "next_steps")
MAX_SAFE_INTEGER = 2**53 - 1


def _public(row: sqlite3.Row) -> dict[str, object]:
    return {
        **{key: row[key] for key in REPORT_FIELDS},
        "turnout_variance": row["actual_turnout"] - row["expected_turnout"],
        "cost_variance_minor": row["actual_cost_minor"] - row["budget_minor"],
        "currency": "EUR",
        "revision": row["revision"],
        "published_at": stamp(row["published_at"]),
        "updated_at": stamp(row["updated_at"]),
    }


def _whole_number(value: object) -> bool:
    return type(value) is int and 0 <= value <= MAX_SAFE_INTEGER


def handle(
    db: sqlite3.Connection,
    project: str,
    method: str,
    owner: str,
    data: dict[str, object],
    user: sqlite3.Row | None,
    now: int,
) -> Result:
    viewer = user["username"] if user else None
    organizer = viewer == owner
    lookup = "SELECT * FROM project_trial_reports WHERE project=?"
    row = db.execute(lookup, (project,)).fetchone()
    if method == "PUT":
        if user is None:
            return {"error": "Sign in to publish a trial report."}, 401
        if not organizer:
            return {"error": "Only the project organizer can publish a trial report."}, 403
        if data.keys() != {*REPORT_FIELDS, "revision"}:
            return {"error": "Send both turnout figures, both costs, next steps and revision."}, 400
        revision, steps = data["revision"], data["next_steps"]
        if type(revision) is not int or not 0 <= revision <= MAX_SAFE_INTEGER:
            return {"error": "Send the current report revision."}, 400
        if not all(_whole_number(data[key]) for key in QUANTITIES):
            return {"error": "Use nonnegative whole visitor counts and costs in euro cents."}, 400
        if not valid_text(steps, 1, 1500):
            return {"error": "Describe the next steps in 1–1,500 characters."}, 400
        fields = {**data, "next_steps": steps.strip()}
        current_revision = row["revision"] if row is not None else 0
        changed = row is None or any(row[key] != fields[key] for key in REPORT_FIELDS)
        if revision > current_revision or (changed and revision != current_revision):
            return {
                "error": "The trial report changed. Reload the current revision before editing."
            }, 409
        if changed:
            db.execute(
                """INSERT INTO project_trial_reports
                   (project, expected_turnout, actual_turnout, budget_minor, actual_cost_minor,
                    next_steps, revision, published_at, updated_at)
                   VALUES (:project, :expected_turnout, :actual_turnout, :budget_minor,
                           :actual_cost_minor, :next_steps, 1, :now, :now)
                   ON CONFLICT(project) DO UPDATE SET expected_turnout=excluded.expected_turnout,
                     actual_turnout=excluded.actual_turnout, budget_minor=excluded.budget_minor,
                     actual_cost_minor=excluded.actual_cost_minor, next_steps=excluded.next_steps,
                     revision=revision+1, updated_at=excluded.updated_at""",
                {**fields, "project": project, "now": now},
            )
            row = db.execute(lookup, (project,)).fetchone()
    return {"viewer": viewer, "can_manage": organizer, "report": _public(row) if row else None}, 200

"""Private formation planning for the French one-member, one-vote solar pilot."""

import sqlite3

from .participation import Result

SCHEMA = """
CREATE TABLE IF NOT EXISTS coop_formation_steps (
    project TEXT NOT NULL REFERENCES coop_projects(id), step TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','working','blocked','done')),
    note TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (project, step)
);
"""

STEPS = {
    "brief": {
        "title": "Define the solar project and its public benefit",
        "owner": "Project organizer",
        "action": "Identify the commune, proposed roof and who controls it. Describe who would "
        "regularly benefit, how the electricity would be used or sold, and the social value.",
        "completion": "The roof holder and a beneficiary representative have reviewed the brief. "
        "Pass their questions and the brief reference to the founding group.",
    },
    "founders": {
        "title": "Recruit the three founding member categories",
        "owner": "Founding group coordinator",
        "action": "Find regular beneficiaries and employee members or, if the SCIC has no "
        "employees, producers of its goods or services. Recruit a third contributing category, "
        "such as a local association that will organize energy workshops.",
        "completion": "The coordinator has a private record of willing participants, their "
        "category and their actual contribution. Give the category list to the statutes lead.",
    },
    "governance": {
        "title": "Agree the voting and membership rules",
        "owner": "Founding members",
        "action": "Review the intended fundraising route with French counsel before choosing "
        "the SCIC’s legal form. Draft admission, exit, capital and reserve rules. Propose one "
        "general assembly without voting colleges. Each admitted member has one vote.",
        "completion": "The founders have reviewed the draft with a cooperative adviser, recorded "
        "how one vote is counted per member, and sent the agreed draft to the formation lead.",
    },
    "incorporation": {
        "title": "Prepare the formation documents",
        "owner": "Formation lead",
        "action": "Coordinate the registered office, founding capital deposit, signed statutes, "
        "appointment of the officers required for the chosen form and legal notice.",
        "completion": "The authorized filer has the signed documents, appointment record, "
        "capital deposit evidence and notice certificate in the private formation file.",
    },
    "registration": {
        "title": "File and verify the registration",
        "owner": "Authorized representative or mandated filer",
        "action": "Submit the applicable documents through the French business formalities "
        "portal (guichet unique). Track requests for corrections and the registry’s decision.",
        "completion": "The filer has checked the registered name, form and SIREN against the "
        "official record and given the reference to the issuer representative.",
    },
    "handoff": {
        "title": "Hand the proposed share offer to the launch reviewers",
        "owner": "Issuer representative",
        "action": "Ask French counsel to review the proposed cooperative shares, admission and "
        "transfer rules, signing authority and fundraising route. Identify who records admitted "
        "members and reconciles them with the legal ownership register. Give the provider "
        "reviewer the proposed shares and investor countries.",
        "completion": "Dated review references, outstanding questions and the owner of each "
        "follow-up are in the private launch file. A live offer needs a separate decision.",
    },
}


def details(db: sqlite3.Connection, project: str) -> dict[str, object] | None:
    rows = {
        row["step"]: row
        for row in db.execute(
            "SELECT step,status,note,revision FROM coop_formation_steps WHERE project=?", (project,)
        )
    }
    if not rows:
        return None
    return {"steps": [_step(step_id, rows[step_id]) for step_id in STEPS if step_id in rows]}


def _step(step_id: str, row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": step_id,
        **STEPS[step_id],
        "status": row["status"],
        "note": row["note"],
        "revision": row["revision"],
    }


def start(db: sqlite3.Connection, project: str) -> Result:
    result = db.executemany(
        """INSERT INTO coop_formation_steps (project,step) VALUES (?,?)
           ON CONFLICT(project,step) DO NOTHING""",
        ((project, step_id) for step_id in STEPS),
    )
    return {"formation": details(db, project)}, 201 if result.rowcount else 200


def update(
    db: sqlite3.Connection, project: str, step_id: str, status: str, note: str, revision: object
) -> Result:
    if status not in {"open", "working", "blocked", "done"}:
        raise ValueError("Choose a listed formation step status.")
    if not note and status in {"blocked", "done"}:
        raise ValueError("Record the obstacle or a short reference to the completed work.")
    if type(revision) is not int or revision < 0:
        raise ValueError("Use the revision returned with the step.")
    row = db.execute(
        "SELECT status,note,revision FROM coop_formation_steps WHERE project=? AND step=?",
        (project, step_id),
    ).fetchone()
    if row is None or step_id not in STEPS:
        return {"error": "Formation step not found."}, 404
    # The account transaction holds the write lock while checking and changing this step.
    if (status, note) != (row["status"], row["note"]):
        if revision != row["revision"]:
            return {
                "error": "This step has changed. Review the saved entry before updating it.",
                "current_step": _step(step_id, row),
            }, 409
        db.execute(
            """UPDATE coop_formation_steps SET status=?, note=?, revision=revision+1
               WHERE project=? AND step=?""",
            (status, note, project, step_id),
        )
    return {"formation": details(db, project)}, 200

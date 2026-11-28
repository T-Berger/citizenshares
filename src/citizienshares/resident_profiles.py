"""Public contributions a resident has made to listed village projects and the ideas board."""

import sqlite3
from urllib.parse import quote

from .offer_repository import OfferRepository, Record
from .practice_reporting import public_investor_rows


def public_profile(
    db: sqlite3.Connection, repository: OfferRepository, username: str
) -> Record | None:
    user = db.execute("SELECT id, username FROM users WHERE username = ?", (username,)).fetchone()
    if user is None:
        return None
    user_id = user["id"]
    shared = {
        row[0]
        for row in db.execute(
            "SELECT project_id FROM practice_public_investors WHERE user_id = ?", (user_id,)
        )
    }
    ideas = db.execute(
        """SELECT i.id, i.title, i.body, i.created_at, s.project_id
           FROM ideas i LEFT JOIN project_suggestions s ON s.idea_id = i.id
           WHERE i.user_id = ? ORDER BY i.id DESC""",
        (user_id,),
    ).fetchall()
    projects = repository.profile_projects(
        shared | {idea["project_id"] for idea in ideas if idea["project_id"] is not None}
    )

    investments = []
    offers = [
        terms for project, (_, terms) in projects.items() if project in shared and terms is not None
    ]
    for row in public_investor_rows(db, offers, user_id=user_id):
        if row["username"] is None:
            continue
        project_id = row["project_id"]
        name, terms = projects[project_id]
        assert terms is not None
        project_url = "/projects/" + quote(project_id, safe="")
        investments.append(
            {
                "project_id": project_id,
                "project_name": name,
                "version": terms["version"],
                "status": row["status"],
                "project_url": project_url + "#investor-profiles",
                "offer_url": f"{project_url}/offer?version={terms['version']}",
            }
        )
    investments.sort(key=lambda item: (item["project_name"].casefold(), item["project_id"]))

    suggestions = []
    for idea in ideas:
        project_id = idea["project_id"]
        project_name: str | None
        if project_id is None:
            project_name = None
            url = f"/ideas?idea={idea['id']}#idea-{idea['id']}"
        elif project_id in projects:
            project_name = projects[project_id][0]
            url = f"/projects/{quote(project_id, safe='')}#suggestion-{idea['id']}"
        else:
            continue
        suggestions.append(dict(idea) | {"project_name": project_name, "source_url": url})
    if not (investments or suggestions):
        return None
    return {"username": user["username"], "investments": investments, "suggestions": suggestions}

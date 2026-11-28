import sqlite3
from contextlib import closing
from html import escape
from pathlib import Path
from urllib.parse import urldefrag
from uuid import uuid4

import pytest
from werkzeug.test import Client

from citizienshares.accounts import BASE
from citizienshares.map_server import create_app

HEADERS = {"Origin": "http://localhost", "X-CSRF-Protection": "1"}


def test_public_suggestions_link_to_sources_and_belong_to_the_idea_author(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    app = create_app()
    guest, author, owner = (Client(app) for _ in range(3))
    for client, name in ((author, "PlumNeighbor"), (owner, "WillowOwner")):
        assert (
            client.post(
                BASE + "/register",
                headers=HEADERS,
                json={"username": name, "password": "fictional orchard passphrase"},
            ).status_code
            == 201
        )
    listing = owner.post(
        BASE + "/projects",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "name": "Orchard workshop",
            "village": "Green Orchard",
            "category": "logistics",
            "latitude": 48.5,
            "longitude": 7.0,
            "purpose": "Share a workshop for fruit growers.",
            "operations": "Growers can reserve space for repairs.",
            "benefit": "Neighbors can mend their tools close to home.",
        },
    )
    assert listing.status_code == 201
    project = listing.get_json()
    linked, standalone = [
        author.post(
            BASE + "/ideas", json={"title": title, "body": body}, headers=HEADERS
        ).get_json()["idea"]
        for title, body in (
            ("A shared <tool> cupboard", "Put shared tools beside the workbench."),
            ("Friday repair evening", "Stay open on a Friday for neighbors."),
        )
    ]
    target = f"{BASE}/projects/{project['id']}/suggestions/{linked['id']}"
    assert author.put(target, headers=HEADERS, json={}).status_code == 200
    response = {"body": "We can fit a cupboard by the door."}
    assert owner.put(target + "/reply", headers=HEADERS, json=response).status_code == 200
    assert owner.put(BASE + "/saved/mill-roof", headers=HEADERS, json={}).status_code == 200

    path = "/residents/PlumNeighbor"
    api = "/api/v1" + path
    data = guest.get(api)
    assert data.status_code == 200 and data.cache_control.no_store
    payload = data.get_json()
    assert guest.get(api.lower()).get_json() == payload
    assert payload["username"] == "PlumNeighbor" and payload["investments"] == []
    assert len(payload["suggestions"]) == 2
    entries = {row["id"]: row for row in payload["suggestions"]}
    expected_urls = [
        f"/projects/{project['id']}#suggestion-{linked['id']}",
        f"/ideas?idea={standalone['id']}#idea-{standalone['id']}",
    ]
    page = guest.get(path)
    assert page.status_code == 200 and page.cache_control.no_store
    for idea, url in zip((linked, standalone), expected_urls, strict=True):
        attached = idea == linked
        assert entries[idea["id"]] == {
            "id": idea["id"],
            "title": idea["title"],
            "body": idea["body"],
            "created_at": idea["created_at"],
            "project_id": project["id"] if attached else None,
            "project_name": project["name"] if attached else None,
            "source_url": url,
        }
        assert escape(idea["title"]) in page.text and f'href="{url}"' in page.text
        assert guest.get(urldefrag(url).url).status_code == 200
    assert response["body"] not in page.text
    for name in ("WillowOwner", "AbsentNeighbor"):
        assert guest.get(f"/api/v1/residents/{name}").status_code == 404
        assert guest.get(f"/residents/{name}").status_code == 404

    assert (
        owner.post(
            BASE + "/ideas",
            headers=HEADERS,
            json={"title": "New repair nights", "body": "Try an evening for bicycle repairs."},
        ).status_code
        == 201
    )
    owners = guest.get("/api/v1/residents/WillowOwner").get_json()
    assert [idea["title"] for idea in owners["suggestions"]] == ["New repair nights"]
    assert owners["investments"] == []
    assert guest.get(api).get_json() == payload
    with closing(sqlite3.connect(tmp_path / "offers.sqlite3")) as catalog, catalog:
        catalog.execute(
            "UPDATE projects SET position = NULL WHERE project_id = ?", (project["id"],)
        )
    assert guest.get(api).get_json()["suggestions"] == [entries[standalone["id"]]]
    assert escape(linked["title"]) not in guest.get(path).text
    for idea in (linked, standalone):
        assert (
            author.delete(f"{BASE}/ideas/{idea['id']}", headers=HEADERS, json={}).status_code == 200
        )
    assert guest.get(api).status_code == guest.get(path).status_code == 404

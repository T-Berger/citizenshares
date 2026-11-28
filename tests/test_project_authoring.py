from pathlib import Path
from uuid import uuid4

import pytest
from werkzeug.test import Client

from citizienshares.accounts import BASE
from citizienshares.map_server import create_app

HEADERS = {"X-CSRF-Protection": "1", "Origin": "http://localhost"}
SUBMISSIONS = BASE + "/projects"
PLAN = {
    "name": "Orchard packing shed",
    "category": "logistics",
    "village": "Little Orchard",
    "region": "Grand Est",
    "country": "France",
    "purpose": "Give local growers a place to pack their fruit.",
    "operations": "Growers could reserve the packing tables by the hour.",
    "benefit": "Small farms could prepare deliveries close to home.",
    "latitude": 48.7,
    "longitude": 6.2,
}


def test_resident_publishes_from_an_idea_to_a_shared_map(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CITIZENSHARES_DB_PATH", raising=False)
    monkeypatch.delenv("CITIZENSHARES_ORGANIZER_PASSWORD", raising=False)
    owner, visitor = Client(create_app()), Client(create_app())
    assert visitor.get("/projects/new").status_code == 200
    submission = {**PLAN, "request_id": str(uuid4())}
    assert visitor.post(SUBMISSIONS, json=submission, headers=HEADERS).status_code == 401
    assert visitor.get(SUBMISSIONS).status_code == 401

    credentials = {"username": "PipOrchard", "password": "fictional orchard password"}
    assert owner.post(BASE + "/register", json=credentials, headers=HEADERS).status_code == 201
    idea = owner.post(
        BASE + "/ideas", json={"title": PLAN["name"], "body": PLAN["purpose"]}, headers=HEADERS
    ).get_json()["idea"]
    idea_path = BASE + "/ideas/" + str(idea["id"])
    assert owner.get(idea_path).get_json()["idea"] == idea
    assert visitor.get(idea_path).get_json()["idea"] == idea | {"mine": False}
    assert owner.get(BASE + "/ideas/9999999999999999999").status_code == 404

    assert owner.post(SUBMISSIONS, json=submission).status_code == 403
    switched = owner.post(
        SUBMISSIONS, json=submission, headers=HEADERS | {"X-Draft-Owner": "Other"}
    )
    assert switched.status_code == 409
    assert (
        owner.post(
            SUBMISSIONS, json=submission | {"submitted_by": "Pine"}, headers=HEADERS
        ).status_code
        == 400
    )
    assert owner.get(SUBMISSIONS).get_json() == {"projects": []}
    result = owner.post(SUBMISSIONS, json=submission, headers=HEADERS)
    assert result.status_code == 201
    listing = result.get_json()
    url = result.headers["Location"]
    assert listing["project_url"] == url == "/projects/" + listing["id"]
    assert owner.post(SUBMISSIONS, json=submission, headers=HEADERS).get_json() == listing
    assert (
        owner.post(
            SUBMISSIONS, json=submission | {"village": "Hilltop"}, headers=HEADERS
        ).status_code
        == 409
    )
    published = [p for p in visitor.get("/projects.json").get_json() if p["id"] == listing["id"]]
    assert [p["region"] for p in published] == [PLAN["region"]]
    assert published[0]["country"] == PLAN["country"]
    for client in (visitor, Client(create_app())):
        assert client.get(url).status_code == 200
        data = client.get("/api/v1" + url).get_json()
        assert data["submitted_by"] == credentials["username"]
        assert data["category_label"] == "Logistics" and data["village"] == PLAN["village"]
        assert data["region"] == PLAN["region"]
        assert data["country"] == PLAN["country"]
        assert data["profile"]["operations"] == PLAN["operations"]
        assert data["geometry"]["coordinates"] == [PLAN["longitude"], PLAN["latitude"]]
        assert "offer_version" not in data and client.get(url + "/offer").status_code == 404
    assert owner.get(SUBMISSIONS).get_json() == {
        "projects": [{"id": listing["id"], "name": listing["name"]}]
    }
    visitor.post(
        BASE + "/register", json=credentials | {"username": "PineOrchard"}, headers=HEADERS
    )
    assert visitor.get(SUBMISSIONS).get_json() == {"projects": []}
    saved = visitor.put(BASE + "/saved/" + listing["id"], json={}, headers=HEADERS)
    assert saved.get_json()["saved_projects"] == [listing["id"]]

    organizer = Client(create_app(local_preview=True, local_organizer=True))
    eligible = organizer.get("/admin/offers/context", environ_base={"REMOTE_ADDR": "127.0.0.1"})
    assert listing["id"] in [item["id"] for item in eligible.get_json()["projects"]]

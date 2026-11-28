import json
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from werkzeug.test import Client

from citizienshares.accounts import BASE
from citizienshares.map_server import PACKAGE, create_app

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
    "milestones": ["Walk through the shed with the growers."],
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
    assert owner.get(SUBMISSIONS).get_json()["projects"] == []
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
    assert published[0]["next_step"] == "Walk through the shed with the growers."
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
    assert owner.get(SUBMISSIONS).get_json()["projects"] == [
        {"id": listing["id"], "name": listing["name"], "donations_active": False}
    ]
    visitor.post(
        BASE + "/register", json=credentials | {"username": "PineOrchard"}, headers=HEADERS
    )
    assert visitor.get(SUBMISSIONS).get_json()["projects"] == []
    saved = visitor.put(BASE + "/saved/" + listing["id"], json={}, headers=HEADERS)
    assert saved.get_json()["saved_projects"] == [listing["id"]]

    organizer = Client(create_app(local_preview=True, local_organizer=True))
    eligible = organizer.get("/admin/offers/context", environ_base={"REMOTE_ADDR": "127.0.0.1"})
    assert listing["id"] in [item["id"] for item in eligible.get_json()["projects"]]


def test_only_resident_owner_can_activate_their_project_donations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CITIZENSHARES_DB_PATH", raising=False)
    monkeypatch.delenv("CITIZENSHARES_DISABLE_SAMPLE_APPEALS", raising=False)
    owner, neighbor, guest = (Client(create_app()) for _ in range(3))
    for client, name in [(owner, "OrchardOwner"), (neighbor, "OrchardNeighbor")]:
        response = client.post(
            BASE + "/register",
            json={"username": name, "password": "fictional orchard password"},
            headers=HEADERS,
        )
        assert response.status_code == 201
    proposal = owner.post(SUBMISSIONS, json=PLAN | {"request_id": str(uuid4())}, headers=HEADERS)
    project = proposal.get_json()["project_url"]
    route = BASE + project + "/donations"
    active = {"active": True}
    assert guest.put(route, json=active, headers=HEADERS).status_code == 401
    assert neighbor.put(route, json=active, headers=HEADERS).status_code == 403
    assert (
        owner.put(BASE + "/projects/mill-roof/donations", json=active, headers=HEADERS).status_code
        == 404
    )
    assert owner.put(route, json=active).status_code == 403
    assert owner.put(route, json={"active": "yes"}, headers=HEADERS).status_code == 400
    assert guest.get(project + "/appeal").status_code == 404
    assert owner.put(route, json=active, headers=HEADERS).status_code == 200
    assert owner.get(SUBMISSIONS).get_json()["projects"][0]["donations_active"] is True
    assert guest.get("/api/v1" + project).get_json()["appeal"]["href"] == project + "/appeal"
    assert guest.get(project + "/appeal").status_code == 200
    assert owner.put(route, json={"active": False}, headers=HEADERS).status_code == 200
    assert guest.get(project + "/appeal").status_code == 404


def test_project_suggestion_and_owner_reply_are_public_and_project_scoped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "catalog.sqlite3"))
    owner, author, visitor = (Client(create_app()) for _ in range(3))
    for client, username in [(owner, "OrchardOwner"), (author, "OrchardNeighbor")]:
        credentials = {"username": username, "password": "fictional orchard password"}
        assert client.post(BASE + "/register", json=credentials, headers=HEADERS).status_code == 201

    def publish(client: Client, name: str) -> str:
        payload = PLAN | {"name": name, "request_id": str(uuid4())}
        result = client.post(SUBMISSIONS, json=payload, headers=HEADERS)
        assert result.status_code == 201
        return f"{SUBMISSIONS}/{result.get_json()['id']}/suggestions"

    orchard = publish(owner, "Orchard packing shed")
    second = publish(author, "Hilltop fruit store")
    idea = author.post(
        BASE + "/ideas",
        headers=HEADERS,
        json={"title": "Add a sorting table", "body": "Provide a low table for sorting fruit."},
    ).get_json()["idea"]
    item = f"{orchard}/{idea['id']}"
    empty = {"suggestions": [], "can_reply": False}
    assert visitor.get(f"{SUBMISSIONS}/mill-roof/suggestions").status_code == 404
    assert visitor.get(orchard).get_json() == empty
    assert owner.get(orchard).get_json() == empty | {"can_reply": True}
    assert visitor.put(item, json={}, headers=HEADERS).status_code == 401
    assert owner.put(item, json={}, headers=HEADERS).status_code == 403
    assert author.put(item, json={}).status_code == 403

    entry = {key: idea[key] for key in ("id", "username", "title", "body", "created_at")}
    entry["reply"] = None
    for _ in range(2):
        linked = author.put(item, json={}, headers=HEADERS)
        assert linked.status_code == 200
        assert linked.get_json() == {"can_reply": False, "suggestions": [entry]}
    assert visitor.get(orchard).get_json() == linked.get_json()
    assert author.put(f"{second}/{idea['id']}", json={}, headers=HEADERS).status_code == 409
    assert visitor.get(second).get_json() == empty

    reply = {"body": "  We can put one by the packing bench.  "}
    reply_url = item + "/reply"
    assert author.put(reply_url, json=reply, headers=HEADERS).status_code == 403
    assert visitor.put(reply_url, json=reply, headers=HEADERS).status_code == 401
    other_reply = f"{second}/{idea['id']}/reply"
    assert author.put(other_reply, json=reply, headers=HEADERS).status_code == 404
    for invalid in ({"body": " "}, {"body": "b" * 1501}, reply | {"username": "OrchardOwner"}):
        assert owner.put(reply_url, json=invalid, headers=HEADERS).status_code == 400
    answered = owner.put(reply_url, json=reply, headers=HEADERS)
    assert answered.status_code == 200
    response = answered.get_json()["suggestions"][0]["reply"]
    assert datetime.fromisoformat(response["created_at"]).utcoffset() is not None
    assert response == {
        "body": reply["body"].strip(),
        "username": "OrchardOwner",
        "created_at": response["created_at"],
    }
    later = time.time() + 60
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: later)
    assert owner.put(reply_url, json=reply, headers=HEADERS).get_json() == answered.get_json()
    assert visitor.get(orchard).get_json() == {
        "suggestions": [entry | {"reply": response}],
        "can_reply": False,
    }
    assert visitor.get(second).get_json() == empty
    assert author.delete(f"{BASE}/ideas/{idea['id']}", json={}, headers=HEADERS).status_code == 200
    assert Client(create_app()).get(orchard).get_json() == empty
    assert owner.put(reply_url, json=reply, headers=HEADERS).status_code == 404


def test_existing_resident_catalog_is_cleaned_without_losing_publication_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "catalog.sqlite3"
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(database))
    monkeypatch.delenv("CITIZENSHARES_ORGANIZER_PASSWORD", raising=False)
    credentials = {"username": "DemoMaraWillow", "password": "fictional orchard password"}
    original = Client(create_app())
    assert original.post(BASE + "/register", json=credentials, headers=HEADERS).status_code == 201
    canopy = "resident-9ea8dcf44f1842f6bf01105c0f628f4b"
    concepts = {
        "resident-54efdb6d8453404985a6fe15607392f1": (
            "Sonnenwinkel Tool Library",
            "In this fictional proposal, residents could borrow a drill, a sander "
            "or a sewing machine for the jobs that come up once a year.",
        ),
        "resident-f6be7e2c5cfe427b952acde704d1a033": (
            "Presse des Trois Vergers",
            "This fictional apple-press project would let households bring a few crates "
            "from a garden tree and take home juice from their own harvest.",
        ),
        "resident-2a350d2ca2df457ab0a9101a636d7d56": (
            "Alder Quay Chill Room",
            "In this fictional proposal, small food producers would share chilled shelves "
            "while they wait for a weekly collection van.",
        ),
        canopy: (
            "Lindenmarkt Solar Canopy",
            "A fictional market in Angermünde would put solar panels above an open row of stalls. "
            "The canopy would shelter shoppers and supply daytime electricity to stalls "
            "and a shared produce fridge.",
        ),
    }
    hidden = "resident-367daff396e245d68ad205c7a8f9dfe3"
    storage_purpose = (
        "Fictional project used to verify that resident submissions survive a platform update."
    )
    template = PLAN | {"name": "Tool library storage check", "purpose": storage_purpose}
    untouched = template | {"request_id": str(uuid4())}
    control = original.post(SUBMISSIONS, json=untouched, headers=HEADERS).get_json()["id"]
    control_path = f"/api/v1/projects/{control}"
    original_control = original.get(control_path).get_json()
    requests = {}
    # Reproduce the published IDs while the original app is still serving the old records.
    stable_ids = [*concepts, hidden]
    ids = iter(UUID(project_id.removeprefix("resident-")) for project_id in stable_ids)
    with monkeypatch.context() as fixed_ids:
        fixed_ids.setattr("citizienshares.offer_repository.uuid4", lambda: next(ids))
        for project_id in stable_ids:
            payload = template | {"request_id": str(uuid4())}
            if project_id in concepts:
                title, purpose = concepts[project_id]
                payload.update(name=title + " (demo)", purpose=purpose)
            if project_id == canopy:
                payload.update(
                    category="energy",
                    village="Angermünde",
                    region="Brandenburg",
                    country="Germany",
                    longitude=14.0,
                    latitude=53.02,
                    operations="The panels would power market stalls and a shared produce fridge.",
                )
            result = original.post(SUBMISSIONS, json=payload, headers=HEADERS)
            assert result.status_code == 201 and result.get_json()["id"] == project_id
            requests[project_id] = payload

    offer_path = f"/api/v1/projects/{canopy}/offer"
    assert original.get(offer_path).status_code == 404
    packaged_offer = json.loads((PACKAGE / "offers" / canopy / "1.json").read_text())
    for _ in range(2):
        app = create_app(local_preview=True, local_organizer=True)
        owner, visitor = Client(app), Client(app)
        assert owner.post(BASE + "/login", json=credentials, headers=HEADERS).status_code == 200
        catalog = {p["id"]: p for p in visitor.get("/projects.json").get_json()}
        assert hidden not in catalog
        assert [p for p in catalog if p.startswith("resident-")] == [control, *concepts]
        assert visitor.get(control_path).get_json() == original_control
        assert {p["id"]: p["name"] for p in owner.get(SUBMISSIONS).get_json()["projects"]} == {
            **{project_id: title for project_id, (title, _) in concepts.items()},
            control: untouched["name"],
        }
        for project_id, (name, _) in concepts.items():
            url = f"/projects/{project_id}"
            assert visitor.get(url).status_code == 200
            assert catalog[project_id]["name"] == name
            detail = visitor.get("/api/v1" + url).get_json()
            assert detail["source"] == catalog[project_id]["source"] == "concept"
            assert detail["submitted_by"] == credentials["username"]
            assert detail["location_precision"] == "town"
            submission = requests[project_id]
            assert detail["profile"]["operations"] == submission["operations"]
            assert detail["geometry"]["coordinates"] == [
                submission["longitude"],
                submission["latitude"],
            ]
            assert detail["detail"] == catalog[project_id]["detail"] == detail["profile"]["purpose"]
            assert not re.search(r"\b(?:fictional|demo)\b", json.dumps(detail), re.I)
            suggestions = f"{SUBMISSIONS}/{project_id}/suggestions"
            assert owner.get(suggestions).get_json()["can_reply"]
            assert not visitor.get(suggestions).get_json()["can_reply"]
            donations = f"{SUBMISSIONS}/{project_id}/donations"
            assert owner.put(donations, json={"active": True}, headers=HEADERS).status_code == 200
            assert visitor.get(url + "/appeal").status_code == 200
            replay = owner.post(SUBMISSIONS, json=requests[project_id], headers=HEADERS)
            assert replay.status_code == 201
            assert replay.get_json() == {"id": project_id, "name": name, "project_url": url}
        assert catalog["resident-f6be7e2c5cfe427b952acde704d1a033"]["region"] == "Bretagne"
        assert catalog[canopy]["offer_version"] == 1
        assert visitor.get(offer_path).get_json() == packaged_offer
        assert visitor.get(offer_path + "/versions/1").get_json() == packaged_offer
        assert visitor.get(offer_path + "/versions/2").status_code == 404
        for path in (f"/projects/{hidden}", f"/api/v1/projects/{hidden}"):
            assert visitor.get(path).status_code == 404
        context = owner.get("/admin/offers/context", environ_base={"REMOTE_ADDR": "127.0.0.1"})
        assert context.status_code == 200
        assert hidden not in {row["id"] for row in context.get_json()["projects"]}
        assert owner.post(SUBMISSIONS, json=requests[hidden], headers=HEADERS).status_code == 409
        with closing(sqlite3.connect(database)) as db:
            archived = db.execute(
                "SELECT p.position, p.record, r.profile FROM projects p "
                "JOIN resident_projects r USING (project_id) WHERE p.project_id = ?",
                (hidden,),
            ).fetchone()
        assert archived and archived[0] is None
        assert (
            json.loads(archived[1])["detail"]
            == json.loads(archived[2])["purpose"]
            == template["purpose"]
        )

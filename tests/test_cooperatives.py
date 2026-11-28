import hashlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest
from werkzeug.test import Client

from citizienshares import accounts
from citizienshares.map_server import create_app

ROOT = accounts.BASE + "/cooperatives"
HEADERS = {"X-CSRF-Protection": "1", "Origin": "http://localhost"}
PROJECT = {
    "name": "Fictional Hilltop roof",
    "cooperative": "Hilltop Neighbours",
    "description": "Plan the roof works.",
    "status": "planning",
    "next_milestone": "Receive the survey.",
}
UPDATE = {"title": "Roof survey", "body": "The roof survey is ready."}


@pytest.fixture(autouse=True)
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    return tmp_path / "accounts.sqlite3"


def resident(name: str) -> Client:
    client = Client(create_app())
    response = client.post(
        accounts.BASE + "/register",
        headers=HEADERS,
        json={"username": name, "password": "an imaginary account password"},
    )
    assert response.status_code == 201
    return client


def create_project(client: Client, name: str = PROJECT["name"]) -> str:
    response = client.post(ROOT, json=PROJECT | {"name": name}, headers=HEADERS)
    assert response.status_code == 201 and response.cache_control.no_store
    return f"{ROOT}/{response.get_json()['project']['id']}"


def invitation(manager: Client, url: str) -> str:
    response = manager.post(url + "/invitations", json={}, headers=HEADERS)
    assert response.status_code == 201 and response.cache_control.no_store
    return str(response.get_json()["token"])


def test_private_workspaces_updates_replies_and_revocation() -> None:
    manager, shareholder, outsider = resident("CoopElm"), resident("CoopAsh"), resident("CoopFir")
    visitor = Client(create_app())
    assert visitor.get(ROOT).status_code == 401
    url = create_project(manager)
    second = create_project(manager, "Workshop renovation")
    assert manager.get(ROOT).get_json()["projects"][1]["name"] == PROJECT["name"]
    assert shareholder.get(ROOT).get_json()["projects"] == []
    assert visitor.get(url).status_code == 401
    assert outsider.get(url).status_code == 404
    assert outsider.put(url, json=PROJECT, headers=HEADERS).status_code == 404
    assert PROJECT["name"] not in visitor.get("/projects.json").get_data(as_text=True)

    progress = PROJECT | {"status": "active", "next_milestone": "Book the builders."}
    assert (
        manager.put(url, json=progress, headers=HEADERS).get_json()["project"]["status"] == "active"
    )
    posted = manager.post(url + "/updates", json=UPDATE, headers=HEADERS)
    assert posted.status_code == 201
    update = posted.get_json()["update"]
    assert update["role"] == "manager" and update["author"] == "CoopElm"
    token = invitation(manager, url)
    assert manager.get(url).get_json()["pending_invitations"] == 1
    granted = shareholder.post(ROOT + "/redeem", json={"token": token}, headers=HEADERS)
    assert granted.get_json()["project"]["role"] == "shareholder"
    assert len(shareholder.get(ROOT).get_json()["projects"]) == 1
    assert shareholder.get(second).status_code == 404
    detail = shareholder.get(url).get_json()
    assert (
        detail["updates"] == [update]
        and "members" not in detail
        and "pending_invitations" not in detail
    )
    assert shareholder.post(url + "/invitations", json={}, headers=HEADERS).status_code == 403
    assert shareholder.post(url + "/updates", json=UPDATE, headers=HEADERS).status_code == 403
    assert shareholder.put(url, json=PROJECT, headers=HEADERS).status_code == 403
    membership = {"username": "CoopAsh"}
    assert shareholder.delete(url + "/members", json=membership, headers=HEADERS).status_code == 403
    replies_url = url + "/updates/" + update["id"] + "/replies"
    comment = {"body": "What date can the builders start?"}
    assert outsider.post(replies_url, json=comment, headers=HEADERS).status_code == 404
    assert (
        manager.post(replies_url.replace(url, second), json=comment, headers=HEADERS).status_code
        == 404
    )
    reply = shareholder.post(replies_url, json=comment, headers=HEADERS).get_json()["reply"]
    assert reply["role"] == "shareholder" and reply["author"] == "CoopAsh"
    answer = manager.post(replies_url, json={"body": "Tuesday."}, headers=HEADERS).get_json()[
        "reply"
    ]
    assert answer["role"] == "manager"
    assert manager.get(url).get_json()["members"] == [{"username": "CoopAsh"}]
    assert manager.get(url).get_json()["pending_invitations"] == 0
    assert shareholder.get(url).get_json()["updates"][0]["replies"] == [reply, answer]

    assert manager.delete(second + "/members", json=membership, headers=HEADERS).status_code == 404
    assert shareholder.get(url).status_code == 200
    removed = manager.delete(url + "/members", json=membership, headers=HEADERS)
    assert removed.get_json() == {"removed": True}
    assert shareholder.get(ROOT).get_json() == {"username": "CoopAsh", "projects": []}
    assert shareholder.get(url).status_code == 404
    assert shareholder.post(replies_url, json=comment, headers=HEADERS).status_code == 404
    assert (
        shareholder.post(ROOT + "/redeem", json={"token": token}, headers=HEADERS).status_code
        == 404
    )
    # Existing discussion remains legible to authorized participants after a member leaves.
    assert manager.get(url).get_json()["updates"][0]["replies"] == [reply, answer]


def test_invites_are_hashed_expiring_cancellable_and_single_use(store: Path) -> None:
    manager = resident("InviteManager")
    members = [resident(name) for name in ("OneMember", "TwoMember")]
    url = create_project(manager)
    first = invitation(manager, url)
    with closing(sqlite3.connect(store)) as db:
        assert (
            db.execute("SELECT token_hash FROM coop_invitations").fetchone()[0]
            == hashlib.sha256(first.encode()).digest()
        )
        db.execute("UPDATE coop_invitations SET expires=0")
        db.commit()
    assert (
        members[0].post(ROOT + "/redeem", json={"token": first}, headers=HEADERS).status_code == 404
    )
    unused = invitation(manager, url)
    assert manager.delete(url + "/invitations", json={}, headers=HEADERS).get_json() == {
        "cancelled": 1
    }
    assert (
        members[0].post(ROOT + "/redeem", json={"token": unused}, headers=HEADERS).status_code
        == 404
    )
    code = invitation(manager, url)
    assert manager.post(ROOT + "/redeem", json={"token": code}, headers=HEADERS).status_code == 409

    def redeem(client: Client) -> int:
        return client.post(ROOT + "/redeem", json={"token": code}, headers=HEADERS).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(redeem, members)) == [200, 404]
    assert len(manager.get(url).get_json()["members"]) == 1


def test_writes_require_session_origin_and_valid_fields() -> None:
    manager = resident("FieldManager")
    visitor = Client(create_app())
    assert visitor.post(ROOT, json=PROJECT, headers=HEADERS).status_code == 401
    assert manager.post(ROOT, json=PROJECT).status_code == 403
    assert (
        manager.post(
            ROOT, json=PROJECT, headers=HEADERS | {"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    assert (
        manager.post(ROOT, json=PROJECT, headers=HEADERS | {"X-Draft-Owner": "Other"}).status_code
        == 409
    )
    for changes in (
        {"status": "paid"},
        {"name": "  "},
        {"description": "x" * 1001},
        {"role": "manager"},
    ):
        assert manager.post(ROOT, json=PROJECT | changes, headers=HEADERS).status_code == 400
    assert manager.get(ROOT).get_json() == {"username": "FieldManager", "projects": []}
    url = create_project(manager)
    assert (
        manager.post(
            url + "/updates", json=UPDATE | {"body": "健" * 2000}, headers=HEADERS
        ).status_code
        == 201
    )
    assert (
        manager.post(
            url + "/updates", json=UPDATE | {"body": "x" * 2001}, headers=HEADERS
        ).status_code
        == 400
    )
    assert (
        manager.post(
            url + "/invitations", json={"shareholder": "fake"}, headers=HEADERS
        ).status_code
        == 400
    )
    assert manager.get(url).get_json()["pending_invitations"] == 0


def test_version_five_upgrade_preserves_accounts_and_existing_session(store: Path) -> None:
    owner = resident("ReturningOwner")
    owner.put(accounts.BASE + "/saved/mill-roof", json={}, headers=HEADERS)
    with closing(sqlite3.connect(store)) as db:
        db.execute("DROP TABLE coop_formation_steps")
        db.execute("DROP TABLE project_suggestions")
        for table in ("replies", "updates", "invitations", "members", "projects"):
            db.execute(f"DROP TABLE coop_{table}")
        db.execute("PRAGMA user_version = 5")
        db.commit()
    url = create_project(owner)
    assert owner.get(accounts.BASE).get_json()["saved_projects"] == ["mill-roof"]
    assert owner.get(url).get_json()["project"]["role"] == "manager"
    with closing(sqlite3.connect(store)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 12


def test_french_solar_formation_steps_are_private_and_opt_in(store: Path) -> None:
    manager = resident("SolarManager")
    member = resident("RoofMember")
    outsider = resident("OtherRoof")
    project = create_project(manager)
    other_project = create_project(manager, "A different project")
    formation = project + "/formation"
    entry = {"status": "done", "note": "Brief F-01 reviewed with the roof holder.", "revision": 0}
    with closing(sqlite3.connect(store)) as db:
        # An existing version-seven workspace has no formation records to backfill.
        db.execute("DROP TABLE coop_formation_steps")
        db.execute("PRAGMA user_version = 7")
        db.commit()

    assert manager.get(project).get_json()["formation"] is None
    assert manager.put(formation + "/brief", json=entry, headers=HEADERS).status_code == 404
    assert manager.post(formation, json={"status": "active"}, headers=HEADERS).status_code == 400
    assert manager.post(formation, json={}).status_code == 403
    assert Client(create_app()).post(formation, json={}, headers=HEADERS).status_code == 401
    assert outsider.post(formation, json={}, headers=HEADERS).status_code == 404
    token = invitation(manager, project)
    assert member.post(ROOT + "/redeem", json={"token": token}, headers=HEADERS).status_code == 200
    assert member.post(formation, json={}, headers=HEADERS).status_code == 403
    created = manager.post(formation, json={}, headers=HEADERS)
    assert created.status_code == 201 and created.cache_control.no_store
    initial = created.get_json()["formation"]["steps"]
    assert [s["id"] for s in initial] == [
        "brief",
        "founders",
        "governance",
        "incorporation",
        "registration",
        "handoff",
    ]
    assert all(s["revision"] == 0 and s["status"] == "open" and s["note"] == "" for s in initial)
    assert all(all(s[key] for key in ("title", "owner", "action", "completion")) for s in initial)
    assert member.put(formation + "/brief", json=entry, headers=HEADERS).status_code == 403
    assert outsider.put(formation + "/brief", json=entry, headers=HEADERS).status_code == 404
    assert manager.put(formation + "/unknown", json=entry, headers=HEADERS).status_code == 404
    changed = manager.put(formation + "/brief", json=entry, headers=HEADERS)
    assert changed.status_code == 200
    saved = changed.get_json()["formation"]
    assert saved["steps"][0] == {**initial[0], **entry, "revision": 1}
    assert saved["steps"][1:] == initial[1:]
    assert member.get(project).get_json()["formation"] == saved
    assert manager.get(other_project).get_json()["formation"] is None
    assert manager.get(project).get_json()["project"]["status"] == "planning"
    retry = manager.post(formation, json={}, headers=HEADERS)
    assert retry.status_code == 200 and retry.get_json()["formation"] == saved
    assert manager.put(formation + "/brief", json=entry, headers=HEADERS).get_json() == {
        "formation": saved
    }
    stale = manager.put(formation + "/brief", json=entry | {"status": "working"}, headers=HEADERS)
    assert stale.status_code == 409 and stale.get_json()["current_step"] == saved["steps"][0]
    assert (
        manager.delete(
            project + "/members", json={"username": "RoofMember"}, headers=HEADERS
        ).status_code
        == 200
    )
    assert member.get(project).status_code == 404
    assert manager.get(project).get_json()["formation"] == saved


def test_formation_rejects_invalid_progress_before_saving() -> None:
    manager = resident("FormationOwner")
    project = create_project(manager)
    start = manager.post(project + "/formation", json={}, headers=HEADERS).get_json()
    url = project + "/formation/registration"
    valid = {"status": "blocked", "note": "Filing correction with the authorized filer."}
    for invalid in (
        {"status": "registered"},
        {"status": "done", "note": "  "},
        {"note": ""},
        {"note": "x" * 301},
        {"note": 123},
        {"revision": True},
        {"revision": -1},
        {"owner": "Other"},
    ):
        assert manager.put(url, json=valid | invalid, headers=HEADERS).status_code == 400
    assert manager.get(project).get_json()["formation"] == start["formation"]
    saved = manager.put(url, json=valid, headers=HEADERS)
    assert saved.status_code == 200
    assert manager.put(url, json={**valid, "status": "open"}, headers=HEADERS).status_code == 409
    updated = manager.put(url, json={**valid, "status": "working", "revision": 1}, headers=HEADERS)
    step = updated.get_json()["formation"]["steps"][4]
    assert (step["status"], step["revision"]) == ("working", 2)

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from test_cooperatives import HEADERS, ROOT, create_project, invitation, resident
from test_cooperatives import store as store
from werkzeug.test import Client

ORG = {
    "reference": "HALL-001",
    "kind": "organization",
    "name": "Fictional Village Kitchen",
    "category": "beneficiary",
    "voter": None,
    "evidence": "Meeting three, admission one",
}


def test_register_is_scoped_to_the_manager_and_project() -> None:
    manager, participant, outsider = (
        resident("HallChair"),
        resident("HallCook"),
        resident("HillLead"),
    )
    project = create_project(manager)
    other = create_project(outsider)
    register = project + "/register"
    token = invitation(manager, project)
    assert (
        participant.post(ROOT + "/redeem", headers=HEADERS, json={"token": token}).status_code
        == 200
    )
    assert manager.get(register).get_json() == {
        "members": [],
        "candidates": ["HallChair", "HallCook"],
    }
    assert outsider.get(register).status_code == 404
    assert participant.get(register).status_code == 403
    assert participant.post(register, headers=HEADERS, json=ORG).status_code == 403
    assert manager.post(register, json=ORG).status_code == 403
    assert (
        manager.post(register, headers=HEADERS, json=ORG | {"voter": "HillLead"}).status_code == 400
    )
    assert manager.get(register).get_json()["members"] == []

    payload = ORG | {"voter": "hallcook"}
    created = manager.post(register, headers=HEADERS, json=payload)
    assert created.status_code == 201 and created.cache_control.no_store
    member = created.get_json()["member"]
    assert (member["reference"], member["voter"], member["term"]) == ("HALL-001", "HallCook", 1)
    assert len(member["history"]) == 1 and member["history"][0]["actor"] == "HallChair"
    assert manager.post(register, headers=HEADERS, json=payload).get_json()["member"] == member
    assert (
        manager.post(register, headers=HEADERS, json=ORG | {"reference": "hall-001"}).status_code
        == 409
    )
    uri = register + "/" + member["id"]
    state = {"revision": 1, "evidence": "Replaced mandate", "voter": "HallChair"}
    assert participant.post(uri + "/mandate", headers=HEADERS, json=state).status_code == 403
    assert (
        outsider.post(
            other + "/register/" + member["id"] + "/mandate", headers=HEADERS, json=state
        ).status_code
        == 404
    )
    assert outsider.get(other + "/register").get_json()["members"] == []
    assert "register" not in participant.get(project).get_json()


def test_mandate_and_exit_changes_replay_without_reactivating_old_authority() -> None:
    manager, first = resident("SolarChair"), resident("SolarProducer")
    project = create_project(manager)
    token = invitation(manager, project)
    assert first.post(ROOT + "/redeem", headers=HEADERS, json={"token": token}).status_code == 200
    register = project + "/register"
    asset = manager.post(register, headers=HEADERS, json=ORG).get_json()["member"]
    uri = register + "/" + asset["id"]
    assign = {"revision": 1, "evidence": "Mandate M1", "voter": "SolarProducer"}
    assert manager.post(uri + "/mandate", headers=HEADERS, json=assign).status_code == 200
    assert (
        manager.post(
            uri + "/mandate", headers=HEADERS, json=assign | {"voter": "SolarChair"}
        ).status_code
        == 409
    )
    replace = {"revision": 2, "evidence": "Mandate M2", "voter": "SolarChair"}
    assert manager.post(uri + "/mandate", headers=HEADERS, json=replace).status_code == 200
    replay = manager.post(uri + "/mandate", headers=HEADERS, json=assign).get_json()["member"]
    assert (replay["voter"], replay["revision"], replay["term"]) == ("SolarChair", 3, 1)
    revoke = {"revision": 3, "evidence": "No representative", "voter": None}
    assert manager.post(uri + "/mandate", headers=HEADERS, json=revoke).status_code == 200

    exit_payload = {"revision": 4, "evidence": "Exit X1"}
    assert manager.post(uri + "/exit", headers=HEADERS, json=exit_payload).status_code == 200
    assert (
        manager.post(uri + "/mandate", headers=HEADERS, json=assign | {"revision": 5}).status_code
        == 409
    )
    assert (
        manager.post(register, headers=HEADERS, json=ORG).get_json()["member"]["status"] == "exited"
    )
    updated = manager.post(
        uri + "/readmit", headers=HEADERS, json={"revision": 5, "evidence": "New admission"}
    ).get_json()["member"]
    assert (updated["id"], updated["status"], updated["term"], updated["voter"]) == (
        asset["id"],
        "active",
        2,
        None,
    )
    assert (
        manager.post(uri + "/exit", headers=HEADERS, json=exit_payload).get_json()["member"]
        == updated
    )
    assert [h["event"] for h in updated["history"]] == [
        "admitted",
        "mandate_granted",
        "mandate_replaced",
        "mandate_revoked",
        "exited",
        "readmitted",
    ]
    assert all(h["recorded_at"].endswith("Z") and h["evidence"] for h in updated["history"])


def test_workspace_removal_revokes_organizational_authority_and_keeps_person_identity() -> None:
    manager, representative = resident("HillChair"), resident("HillMember")
    project = create_project(manager)
    token = invitation(manager, project)
    assert (
        representative.post(ROOT + "/redeem", headers=HEADERS, json={"token": token}).status_code
        == 200
    )
    register = project + "/register"
    org = manager.post(register, headers=HEADERS, json=ORG | {"voter": "HillMember"}).get_json()[
        "member"
    ]
    person = ORG | {
        "reference": "PERSON-01",
        "kind": "person",
        "name": "Member Ash",
        "voter": "HillMember",
    }
    assert manager.post(register, headers=HEADERS, json=person | {"voter": None}).status_code == 400
    stored = manager.post(register, headers=HEADERS, json=person).get_json()["member"]
    assert (
        manager.post(
            register, headers=HEADERS, json=person | {"reference": "PERSON-02"}
        ).status_code
        == 409
    )
    uri = register + "/" + stored["id"]
    assert (
        manager.post(
            uri + "/mandate",
            headers=HEADERS,
            json={"voter": "HillChair", "revision": 1, "evidence": "Request"},
        ).status_code
        == 400
    )
    assert (
        manager.delete(
            project + "/members", headers=HEADERS, json={"username": "HillMember"}
        ).status_code
        == 200
    )
    records = {m["id"]: m for m in manager.get(register).get_json()["members"]}
    assert records[org["id"]]["voter"] is None and records[org["id"]]["revision"] == 2
    assert records[org["id"]]["history"][-1]["event"] == "mandate_revoked"
    assert records[stored["id"]]["voter"] == "HillMember"
    assert (
        manager.post(
            uri + "/exit", headers=HEADERS, json={"revision": 1, "evidence": "Exit"}
        ).status_code
        == 200
    )
    assert (
        manager.post(
            uri + "/readmit", headers=HEADERS, json={"revision": 2, "evidence": "Readmit"}
        ).status_code
        == 400
    )
    token = invitation(manager, project)
    assert (
        representative.post(ROOT + "/redeem", headers=HEADERS, json={"token": token}).status_code
        == 200
    )
    fresh = manager.post(
        uri + "/readmit", headers=HEADERS, json={"revision": 2, "evidence": "Readmit"}
    ).get_json()["member"]
    assert (fresh["voter"], fresh["revision"], fresh["term"]) == ("HillMember", 3, 2)
    assert manager.get(register).get_json()["members"][0]["voter"] is None


def test_concurrent_admissions_cannot_duplicate_a_member() -> None:
    manager = resident("MeetingChair")
    register = create_project(manager) + "/register"

    def admit(client: Client) -> int:
        return client.post(register, headers=HEADERS, json=ORG).status_code

    with ThreadPoolExecutor(2) as workers:
        assert sorted(workers.map(admit, [manager, manager])) == [200, 201]
    members = manager.get(register).get_json()["members"]
    assert len(members) == 1 and len(members[0]["history"]) == 1


def test_existing_workspace_installs_governance_without_replacing_later_account_schema(
    store: Path,
) -> None:
    manager = resident("ReturningChair")
    project = create_project(manager)
    with closing(sqlite3.connect(store)) as db:
        for table in (
            "scic_ballot_seats",
            "scic_ballots",
            "scic_member_events",
            "scic_members",
            "scic_statutes",
        ):
            db.execute(f"DROP TABLE {table}")
        db.execute("PRAGMA user_version=13")
        db.commit()
    assert manager.get(project + "/register").get_json()["members"] == []
    assert manager.post(project + "/register", headers=HEADERS, json=ORG).status_code == 201
    assert manager.get(project).get_json()["project"]["next_milestone"] == "Receive the survey."
    with closing(sqlite3.connect(store)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 13

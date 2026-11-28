from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from test_cooperatives import HEADERS, ROOT, create_project, invitation, resident
from test_cooperatives import store as store
from werkzeug.test import Client

from citizienshares.offer_repository import Record


def join(manager: Client, project: str, username: str) -> Client:
    user = resident(username)
    token = invitation(manager, project)
    assert user.post(ROOT + "/redeem", headers=HEADERS, json={"token": token}).status_code == 200
    return user


def admit(manager: Client, project: str, ref: str, voter: str) -> str:
    data = {
        "reference": ref,
        "kind": "organization",
        "name": "Fictional " + ref,
        "category": "producer",
        "voter": voter,
        "evidence": "Meeting register " + ref,
    }
    created = manager.post(project + "/register", headers=HEADERS, json=data)
    assert created.status_code == 201
    return str(created.get_json()["member"]["id"])


def proposal(**settings: object) -> Record:
    return {
        "title": "Review the roof survey",
        "proposal": "Commission the proposed village roof survey.",
        "quorum_percent": 50,
        "majority": "simple",
        "request_id": uuid4().hex,
        **settings,
    }


def open_ballot(manager: Client, project: str, **settings: object) -> str:
    created = manager.post(project + "/ballots", headers=HEADERS, json=proposal(**settings))
    assert created.status_code == 201
    return project + "/ballots/" + str(created.get_json()["ballot"]["id"])


def test_snapshot_counted_by_member_and_closed_minutes_are_stable() -> None:
    manager, outsider = resident("HallManager"), resident("OtherManager")
    project = create_project(manager)
    voter = join(manager, project, "HallDelegate")
    url = project + "/ballots"
    body = proposal()
    assert manager.post(url, headers=HEADERS, json=body).status_code == 409
    ids = [
        admit(manager, project, code, "HallDelegate") for code in ("Kitchen", "Energy", "Village")
    ]
    assert voter.post(url, headers=HEADERS, json=body).status_code == 403
    assert outsider.get(url).status_code == 404
    created = manager.post(url, headers=HEADERS, json=body).get_json()["ballot"]
    assert created["eligible_count"] == 3 and created["required_for_quorum"] == 2
    assert manager.post(url, headers=HEADERS, json=body).get_json()["ballot"] == created
    assert manager.post(url, headers=HEADERS, json=body | {"title": "Changed"}).status_code == 409
    b = url + "/" + created["id"]
    other_project = create_project(outsider)
    assert outsider.get(other_project + "/ballots/" + created["id"]).status_code == 404
    assert manager.get(b + "/minutes").status_code == 409
    assert voter.post(b + "/close", headers=HEADERS, json={}).status_code == 403
    late = admit(manager, project, "Late", "HallManager")
    assert (
        manager.post(
            b + "/vote", headers=HEADERS, json={"member_id": late, "choice": "for"}
        ).status_code
        == 403
    )
    assert {s["id"] for s in voter.get(b).get_json()["ballot"]["my_members"]} == set(ids)
    for member, choice in zip(ids, ("for", "abstain", "for"), strict=True):
        payload = {"member_id": member, "choice": choice}
        assert voter.post(b + "/vote", headers=HEADERS, json=payload).status_code == 200
        assert voter.post(b + "/vote", headers=HEADERS, json=payload).status_code == 200
        assert (
            voter.post(
                b + "/vote", headers=HEADERS, json=payload | {"choice": "against"}
            ).status_code
            == 409
        )
    progress = manager.get(b).get_json()["ballot"]
    assert progress["cast_count"] == 3 and progress["result"] is None and not progress["my_members"]
    closed = manager.post(b + "/close", headers=HEADERS, json={}).get_json()["ballot"]
    assert closed["result"] == {
        "for": 2,
        "against": 0,
        "abstain": 1,
        "quorum_met": True,
        "outcome": "adopted",
        "cast_count": 3,
        "eligible_count": 3,
    }
    assert closed["closed_by"] == closed["opened_by"] == "HallManager"
    assert closed["closed_at"] >= closed["opened_at"]
    assert manager.post(b + "/close", headers=HEADERS, json={}).get_json()["ballot"] == closed
    minutes = voter.get(b + "/minutes").get_json()["minutes"]
    assert minutes == {key: value for key, value in closed.items() if key != "my_members"}
    assert (
        manager.post(
            project + "/register/" + ids[0] + "/exit",
            headers=HEADERS,
            json={"evidence": "Later exit", "revision": 1},
        ).status_code
        == 200
    )
    assert manager.get(b + "/minutes").get_json()["minutes"] == minutes


def test_mandates_turn_over_without_resetting_votes_or_reactivating_an_exited_seat() -> None:
    manager = resident("FictionalChair")
    project = create_project(manager)
    first = join(manager, project, "FirstDelegate")
    second = join(manager, project, "NextDelegate")
    member = admit(manager, project, "Kitchen", "FirstDelegate")
    register = project + "/register/" + member
    b = open_ballot(manager, project)
    own = {"member_id": member, "choice": "for"}
    m = {"voter": "NextDelegate", "evidence": "Minute 2", "revision": 1}
    assert manager.post(register + "/mandate", headers=HEADERS, json=m).status_code == 200
    assert first.post(b + "/vote", headers=HEADERS, json=own).status_code == 403
    assert second.post(b + "/vote", headers=HEADERS, json=own).status_code == 200
    assert (
        manager.post(
            register + "/mandate",
            headers=HEADERS,
            json=m | {"voter": "FirstDelegate", "revision": 2},
        ).status_code
        == 200
    )
    assert first.post(b + "/vote", headers=HEADERS, json=own).status_code == 409
    assert (
        first.post(b + "/vote", headers=HEADERS, json=own | {"choice": "against"}).status_code
        == 409
    )
    b2 = open_ballot(manager, project)
    for action, revision in (("exit", 3), ("readmit", 4)):
        assert (
            manager.post(
                register + "/" + action,
                headers=HEADERS,
                json={"evidence": "Term change", "revision": revision},
            ).status_code
            == 200
        )
    assert (
        manager.post(register + "/mandate", headers=HEADERS, json=m | {"revision": 5}).status_code
        == 200
    )
    assert not second.get(b2).get_json()["ballot"]["my_members"]
    assert second.post(b2 + "/vote", headers=HEADERS, json=own).status_code == 403
    assert (
        manager.post(b2 + "/close", headers=HEADERS, json={}).get_json()["ballot"]["result"][
            "outcome"
        ]
        == "no_quorum"
    )
    b3 = open_ballot(manager, project)
    assert second.post(b3 + "/vote", headers=HEADERS, json=own).status_code == 200


def test_optional_proxy_cannot_chain_and_revoked_workspace_access_invalidates_appointment() -> None:
    manager = resident("HallChair")
    project = create_project(manager)
    rep = join(manager, project, "VillageRep")
    proxy = join(manager, project, "VillageProxy")
    member = admit(manager, project, "Association", "VillageRep")
    default = open_ballot(manager, project)
    payload = {"member_id": member, "username": "VillageProxy", "revision": "1:0"}
    assert rep.post(default + "/proxy", headers=HEADERS, json=payload).status_code == 403
    ballot = open_ballot(manager, project, allow_proxies=True)
    assert (
        rep.post(
            ballot + "/proxy", headers=HEADERS, json=payload | {"username": "AbsentProxy"}
        ).status_code
        == 400
    )
    assert rep.post(ballot + "/proxy", headers=HEADERS, json=payload).status_code == 200
    assert rep.post(ballot + "/proxy", headers=HEADERS, json=payload).status_code == 200
    assert (
        rep.post(ballot + "/proxy", headers=HEADERS, json=payload | {"username": ""}).status_code
        == 409
    )
    vote = {"member_id": member, "choice": "for"}
    assert rep.post(ballot + "/vote", headers=HEADERS, json=vote).status_code == 403
    assert proxy.get(ballot).get_json()["ballot"]["my_members"][0]["can_delegate"] is False
    assert (
        proxy.post(
            ballot + "/proxy",
            headers=HEADERS,
            json=payload | {"username": "HallChair", "revision": "1:1"},
        ).status_code
        == 403
    )
    assert (
        manager.delete(
            project + "/members", headers=HEADERS, json={"username": "VillageProxy"}
        ).status_code
        == 200
    )
    token = invitation(manager, project)
    assert proxy.post(ROOT + "/redeem", headers=HEADERS, json={"token": token}).status_code == 200
    assert proxy.get(ballot).get_json()["ballot"]["my_members"] == []
    assert proxy.post(ballot + "/vote", headers=HEADERS, json=vote).status_code == 403

    def appoint() -> None:
        revision = rep.get(ballot).get_json()["ballot"]["my_members"][0]["revision"]
        assert (
            rep.post(
                ballot + "/proxy", headers=HEADERS, json=payload | {"revision": revision}
            ).status_code
            == 200
        )

    appoint()
    for revision, voter in ((1, "HallChair"), (2, "VillageRep")):
        assert (
            manager.post(
                project + "/register/" + member + "/mandate",
                headers=HEADERS,
                json={"revision": revision, "evidence": "New mandate", "voter": voter},
            ).status_code
            == 200
        )
    assert proxy.post(ballot + "/vote", headers=HEADERS, json=vote).status_code == 403
    appoint()
    with ThreadPoolExecutor(2) as workers:

        def cast(choice: str) -> int:
            return proxy.post(
                ballot + "/vote", headers=HEADERS, json=vote | {"choice": choice}
            ).status_code

        assert sorted(workers.map(cast, ["for", "against"])) == [200, 409]
    assert rep.get(ballot).get_json()["ballot"]["cast_count"] == 1


@pytest.mark.parametrize(
    ("majority", "quorum", "votes", "expected"),
    [
        ("simple", 0, [], "rejected"),
        ("two_thirds", 0, ["abstain"], "rejected"),
        ("simple", 100, ["for", "for"], "no_quorum"),
        ("simple", 66, ["for", "against"], "rejected"),
        ("two_thirds", 100, ["for", "for", "against"], "adopted"),
        ("two_thirds", 100, ["for", "against", "abstain"], "rejected"),
        ("two_thirds", 100, ["abstain", "abstain", "abstain"], "rejected"),
    ],
)
def test_recorded_rules_determine_resolution(
    majority: str, quorum: int, votes: list[str], expected: str
) -> None:
    manager = resident("Chairperson")
    project = create_project(manager)
    members = [admit(manager, project, ref, "Chairperson") for ref in ("A", "B", "C")]
    ballot = open_ballot(manager, project, majority=majority, quorum_percent=quorum)
    for member, choice in zip(members[: len(votes)], votes, strict=True):
        assert (
            manager.post(
                ballot + "/vote", headers=HEADERS, json={"member_id": member, "choice": choice}
            ).status_code
            == 200
        )
    closed = manager.post(ballot + "/close", headers=HEADERS, json={}).get_json()["ballot"]
    assert closed["result"]["outcome"] == expected
    if len(votes) < len(members):
        assert (
            manager.post(
                ballot + "/vote", headers=HEADERS, json={"member_id": members[-1], "choice": "for"}
            ).status_code
            == 409
        )


def test_resolution_keeps_the_chosen_statutes_and_signed_minutes_reference() -> None:
    manager = resident("RoofManager")
    project = create_project(manager)
    participant = join(manager, project, "RoofParticipant")
    admit(manager, project, "Workshop", "RoofParticipant")
    draft = {
        "base_version": 0,
        "title": "Fictional rules",
        "body": "One member casts one vote.",
        "reviewer": "",
    }
    assert (
        manager.post(
            project + "/ballots", headers=HEADERS, json=proposal(statutes_version=1)
        ).status_code
        == 400
    )
    assert manager.post(project + "/statutes", headers=HEADERS, json=draft).status_code == 201
    ballot = open_ballot(manager, project, statutes_version=1)
    evidence = {"evidence": "Private signed minutes book, resolution M4"}
    assert manager.post(ballot + "/signature", headers=HEADERS, json=evidence).status_code == 409
    assert (
        manager.post(
            project + "/statutes",
            headers=HEADERS,
            json=draft | {"base_version": 1, "body": "A newer draft."},
        ).status_code
        == 201
    )
    manager.post(ballot + "/close", headers=HEADERS, json={})
    minutes = manager.get(ballot + "/minutes").get_json()["minutes"]
    assert minutes["statutes_version"] == 1 and minutes["signature"] is None
    assert (
        participant.post(ballot + "/signature", headers=HEADERS, json=evidence).status_code == 403
    )
    signed = manager.post(ballot + "/signature", headers=HEADERS, json=evidence).get_json()[
        "ballot"
    ]["signature"]
    assert signed["evidence"] == evidence["evidence"] and signed["recorded_by"] == "RoofManager"
    assert signed["recorded_at"] >= minutes["closed_at"]
    assert manager.post(ballot + "/signature", headers=HEADERS, json=evidence).status_code == 200
    assert (
        manager.post(
            ballot + "/signature", headers=HEADERS, json={"evidence": "Changed ref"}
        ).status_code
        == 409
    )
    assert participant.get(ballot + "/minutes").get_json()["minutes"] == minutes | {
        "signature": signed
    }

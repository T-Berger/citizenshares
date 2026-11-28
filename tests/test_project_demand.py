import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest
from werkzeug.test import Client
from werkzeug.wrappers import Response

from citizienshares.accounts import BASE
from citizienshares.map_server import create_app

HEADERS = {"X-CSRF-Protection": "1", "Origin": "http://localhost"}
START = datetime.fromisoformat("2030-06-04T08:00:00+00:00").timestamp()
DEADLINE = "2030-06-05T18:00:00+02:00"
CLOSE = datetime.fromisoformat(DEADLINE).timestamp()
QUESTION = {
    "question": "Would you visit a Saturday café on the village square?",
    "target": 12,
    "deadline": DEADLINE,
    "time_zone": "Europe/Berlin",
    "decision_date": "2030-06-07",
}
DECISION = {
    "outcome": "revise",
    "reason": "Eleven residents expressed interest ahead of the deadline.",
    "next_action": "Try one smaller opening on market day.",
}


def resident(name: str, address: str = "192.0.2.1") -> Client:
    client = Client(create_app())
    result = client.post(
        BASE + "/register",
        json={"username": name, "password": "fictional village password"},
        headers=HEADERS,
        environ_base={"REMOTE_ADDR": address},
    )
    assert result.status_code == 201
    return client


def publish(client: Client, name: str) -> str:
    result = client.post(
        BASE + "/projects",
        headers=HEADERS,
        json={
            "name": name,
            "request_id": str(uuid4()),
            "category": "retail",
            "village": "Alder Hollow",
            "purpose": "Open a café on the village square.",
            "operations": "Local bakers would run a stall on Saturdays.",
            "benefit": "Neighbors would have a place to eat together.",
            "latitude": 50,
            "longitude": 10,
        },
    )
    assert result.status_code == 201
    return str(result.get_json()["id"])


@dataclass(frozen=True)
class Suggestion:
    owner: Client
    author: Client
    listing: str
    idea_id: int

    @property
    def demand(self) -> str:
        return f"{self.listing}/{self.idea_id}/demand"


@pytest.fixture
def cafe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Suggestion:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "catalog.sqlite3"))
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: START)
    owner, author = resident("CafeOrganizer"), resident("MarketBaker")
    listing = f"{BASE}/projects/{publish(owner, 'Saturday village café')}/suggestions"
    idea = author.post(
        BASE + "/ideas",
        json={"title": "Saturday opening", "body": "Try opening when the village market runs."},
        headers=HEADERS,
    )
    assert idea.status_code == 201
    idea_id = idea.get_json()["idea"]["id"]
    assert author.put(f"{listing}/{idea_id}", headers=HEADERS, json={}).status_code == 200
    return Suggestion(owner, author, listing, idea_id)


def demand(response: Response) -> dict[str, object]:
    assert response.status_code == 200, response.get_data(as_text=True)
    result: dict[str, object] = response.get_json()["suggestions"][0]["demand"]
    return result


def test_cafe_interest_and_public_decision_through_the_deadline(
    cafe: Suggestion, monkeypatch: pytest.MonkeyPatch
) -> None:
    initial = demand(cafe.owner.put(cafe.demand, json=QUESTION, headers=HEADERS))
    assert initial["count"] == 0 and initial["closed"] is False
    assert initial["decision"] is None and initial["target"] == 12
    assert initial["question"] == QUESTION["question"]
    assert datetime.fromisoformat(str(initial["deadline"])).timestamp() == CLOSE
    assert initial["time_zone"] == "Europe/Berlin" and initial["decision_date"] == "2030-06-07"
    assert demand(cafe.owner.put(cafe.demand, json=QUESTION, headers=HEADERS)) == initial
    interest = cafe.demand + "/interest"
    for i in range(1, 12):
        neighbor = resident(f"CafeNeighbor{i}", f"192.0.2.{i + 1}")
        assert demand(neighbor.put(interest, json={}, headers=HEADERS))["count"] == i
    last = resident("LastNeighbor")
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: CLOSE - 1)
    for _ in range(2):
        response = demand(last.put(interest, json={}, headers=HEADERS))
        assert response["count"] == 12 and response["my_interest"] is True
        assert response["decision"] is None and response["closed"] is False
    assert demand(cafe.owner.get(cafe.listing))["my_interest"] is False
    decision_url = cafe.demand + "/decision"
    assert cafe.owner.put(decision_url, json=DECISION, headers=HEADERS).status_code == 409
    for _ in range(2):
        response = demand(last.delete(interest, json={}, headers=HEADERS))
        assert response["count"] == 11 and response["my_interest"] is False

    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: CLOSE)
    assert last.put(interest, json={}, headers=HEADERS).status_code == 409
    assert neighbor.delete(interest, json={}, headers=HEADERS).status_code == 409
    assert demand(neighbor.get(cafe.listing))["my_interest"] is True
    assert demand(cafe.owner.get(cafe.listing))["closed"] is True
    assert cafe.author.put(decision_url, json=DECISION, headers=HEADERS).status_code == 403
    for changes in ({"outcome": "maybe"}, {"reason": " "}, {"next_action": ""}):
        assert (
            cafe.owner.put(decision_url, json=DECISION | changes, headers=HEADERS).status_code
            == 400
        )
    final = demand(cafe.owner.put(decision_url, json=DECISION, headers=HEADERS))
    decision = final["decision"]
    assert isinstance(decision, dict)
    assert {key: decision[key] for key in DECISION} == DECISION
    assert datetime.fromisoformat(decision["published_at"]).timestamp() == CLOSE
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: CLOSE + 300)
    assert demand(cafe.owner.put(decision_url, json=DECISION, headers=HEADERS)) == final
    assert (
        cafe.owner.put(
            decision_url, json=DECISION | {"outcome": "proceed"}, headers=HEADERS
        ).status_code
        == 409
    )

    guest = Client(create_app())
    idea = guest.get(f"{BASE}/ideas/{cafe.idea_id}").get_json()["idea"]
    assert guest.get("/projects/" + idea["project_id"]).status_code == 200
    public = guest.get(f"{BASE}/projects/{idea['project_id']}/suggestions")
    assert demand(public) == {key: value for key, value in final.items() if key != "my_interest"}
    assert demand(public)["count"] == 11
    for viewer in (guest, cafe.owner, cafe.author, last):
        listing = viewer.get(cafe.listing)
        assert listing.cache_control.no_store
        assert "CafeNeighbor" not in listing.get_data(as_text=True)
        if viewer is not last:
            assert "LastNeighbor" not in listing.get_data(as_text=True)


def test_question_and_response_belong_to_the_attached_suggestion(
    cafe: Suggestion, tmp_path: Path
) -> None:
    guest = Client(create_app())
    other = f"{BASE}/projects/{publish(cafe.author, 'Market-day kitchen')}/suggestions"
    other_demand = f"{other}/{cafe.idea_id}/demand"
    assert cafe.author.put(other_demand, json=QUESTION, headers=HEADERS).status_code == 404
    assert cafe.author.put(cafe.demand, json=QUESTION, headers=HEADERS).status_code == 403
    assert guest.put(cafe.demand, json=QUESTION, headers=HEADERS).status_code == 401
    assert cafe.owner.put(cafe.demand, json=QUESTION).status_code == 403
    for changes in (
        {"target": True},
        {"target": 0},
        {"deadline": "2030-06-03T18:00:00+02:00"},
        {"time_zone": "Imaginary/Town"},
        {"decision_date": "2030-06-04"},
        {"question": " "},
        {"deadline": "2030-06-05T18:00+01:00"},
        {"deadline": "2030-10-27T02:30", "decision_date": "2030-10-28"},
        {"deadline": "2031-03-30T02:30", "decision_date": "2031-03-31"},
    ):
        assert (
            cafe.owner.put(cafe.demand, json=QUESTION | changes, headers=HEADERS).status_code == 400
        )
    assert cafe.owner.put(cafe.demand, json=QUESTION, headers=HEADERS).status_code == 200
    assert (
        cafe.owner.put(cafe.demand, json=QUESTION | {"target": 1}, headers=HEADERS).status_code
        == 409
    )
    interest = cafe.demand + "/interest"
    assert cafe.author.put(other_demand + "/interest", json={}, headers=HEADERS).status_code == 404
    assert guest.put(interest, json={}, headers=HEADERS).status_code == 401
    assert (
        cafe.author.put(
            interest, json={}, headers=HEADERS | {"Origin": "https://elsewhere.example"}
        ).status_code
        == 403
    )
    assert (
        cafe.author.put(interest, json={"username": "AnotherNeighbor"}, headers=HEADERS).status_code
        == 400
    )
    assert demand(cafe.author.put(interest, json={}, headers=HEADERS))["count"] == 1
    assert guest.get(other).get_json()["suggestions"] == []
    idea_url = f"{BASE}/ideas/{cafe.idea_id}"
    assert cafe.owner.delete(idea_url, json={}, headers=HEADERS).status_code == 404
    assert cafe.author.delete(idea_url, json={}, headers=HEADERS).status_code == 200
    assert guest.get(cafe.listing).get_json()["suggestions"] == []
    assert guest.get(idea_url).status_code == 404
    assert cafe.author.put(interest, json={}, headers=HEADERS).status_code == 404
    with closing(sqlite3.connect(tmp_path / "accounts.sqlite3")) as db:
        assert db.execute("SELECT count(*) FROM demand_checks").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM demand_interests").fetchone() == (0,)


def test_existing_suggestion_and_reply_survive_the_demand_check_migration(
    cafe: Suggestion, tmp_path: Path
) -> None:
    reply = cafe.owner.put(
        f"{cafe.listing}/{cafe.idea_id}/reply",
        json={"body": "Let's ask neighbors before setting an opening day."},
        headers=HEADERS,
    )
    assert reply.status_code == 200
    original = reply.get_json()["suggestions"][0]
    path = tmp_path / "accounts.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE demand_interests")
        db.execute("DROP TABLE demand_checks")
        db.execute("PRAGMA user_version = 8")

    guest = Client(create_app())
    assert guest.get(cafe.listing).get_json()["suggestions"] == [original]
    local = QUESTION | {"deadline": "2030-06-05T18:00"}
    created = cafe.owner.put(cafe.demand, json=local, headers=HEADERS)
    assert created.status_code == 200
    assert created.get_json()["suggestions"][0] == original | {"demand": demand(created)}
    assert datetime.fromisoformat(str(demand(created)["deadline"])).timestamp() == CLOSE
    assert (
        demand(cafe.author.put(cafe.demand + "/interest", json={}, headers=HEADERS))["count"] == 1
    )
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (13,)


def test_contribution_migration_preserves_demand_decision_and_participant(
    cafe: Suggestion, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert cafe.owner.put(cafe.demand, json=QUESTION, headers=HEADERS).status_code == 200
    assert cafe.author.put(cafe.demand + "/interest", json={}, headers=HEADERS).status_code == 200
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: CLOSE)
    decision = DECISION | {"reason": "One resident offered to visit."}
    assert (
        cafe.owner.put(cafe.demand + "/decision", json=decision, headers=HEADERS).status_code == 200
    )
    before = demand(cafe.author.get(cafe.listing))
    path = tmp_path / "accounts.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE contribution_pledges")
        db.execute("DROP TABLE contribution_requests")
        db.execute("PRAGMA user_version = 9")

    contributions = cafe.listing.removesuffix("/suggestions") + "/contributions"
    guest = Client(create_app())
    assert guest.get(contributions).get_json()["requests"] == []
    request = {
        "request_id": str(uuid4()),
        "title": "Arrange tables",
        "kind": "time",
        "target": "1.5",
        "unit": "hours",
    }
    assert cafe.owner.post(contributions, json=request, headers=HEADERS).status_code == 200
    assert demand(cafe.author.get(cafe.listing)) == before
    assert before["my_interest"] is True and before["count"] == 1
    assert (
        guest.get(cafe.listing).get_json()["suggestions"][0]["demand"]["decision"]
        == before["decision"]
    )

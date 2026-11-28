import hashlib
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

import pytest
from werkzeug.test import Client
from werkzeug.wrappers import Request, Response

from citizienshares import (
    charity,
    community,
    cooperatives,
    participation,
    practice_agreements,
    practice_closing,
    practice_payments,
    practice_receipts,
    practice_register,
    practice_register_chain,
)
from citizienshares.accounts import BASE, COOKIE, SCHEMA, handle_accounts
from citizienshares.offer_repository import OfferRepository, Record

BOARD = f"{BASE}/ideas"
PRACTICE = f"{BASE}/practice-investments"
PROJECT = f"{PRACTICE}/mill-roof"
HEADERS = {"Origin": "http://localhost", "X-CSRF-Protection": "1"}
IDEA = {"title": " A repair café ", "body": " Share a workbench and repair tools. "}


@pytest.fixture
def offers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Record]:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    return {
        "mill-roof": {
            "version": 1,
            "project_name": "Mill roof solar",
            "minimum_units": 4,
            "target_minor": 100_000,
            "unit_price_minor": 2500,
            "currency": "EUR",
        }
    }


def resident(offers: dict[str, Record], username: str | None = None) -> Client:
    catalog = Mock(spec_set=OfferRepository)
    catalog.offer.side_effect = offers.get
    catalog.has_project.side_effect = offers.__contains__
    catalog.project_detail.side_effect = {
        "resident-orchard": {"source": "resident", "submitted_by": "Pine"}
    }.get

    @Request.application
    def app(request: Request) -> Response:
        response = handle_accounts(request, catalog, frozenset())
        assert response is not None
        return response

    client = Client(app)
    if username is not None:
        registration = client.post(
            f"{BASE}/register",
            headers=HEADERS,
            json={"username": username, "password": "a long fictional password"},
        )
        assert registration.status_code == 201
    return client


def test_idea_visibility_validation_and_owner_deletion(offers: dict[str, Record]) -> None:
    visitor, owner, other = resident(offers), resident(offers, "Elm"), resident(offers, "Pine")
    assert visitor.get(BOARD).get_json() == {"ideas": [], "next_before": None}
    assert visitor.post(BOARD, json=IDEA, headers=HEADERS).status_code == 401
    assert owner.post(BOARD, json=IDEA).status_code == 403
    assert (
        owner.post(
            BOARD, json=IDEA, headers=HEADERS | {"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    for bad in [
        IDEA | {"body": " " * 10},
        IDEA | {"title": "xy"},
        IDEA | {"title": "x" * 101},
        IDEA | {"body": "b" * 1501},
        IDEA | {"username": "other"},
    ]:
        assert owner.post(BOARD, json=bad, headers=HEADERS).status_code == 400
    created = owner.post(BOARD, json=IDEA, headers=HEADERS)
    assert created.status_code == 201
    idea = created.get_json()["idea"]
    assert idea["title"] == IDEA["title"].strip()
    assert idea["body"] == IDEA["body"].strip()
    assert datetime.fromisoformat(idea["created_at"]).utcoffset() is not None
    assert idea["username"] == "Elm" and idea["mine"] is True
    assert visitor.get(BOARD).get_json()["ideas"] == [idea | {"mine": False}]
    assert owner.get(BOARD).get_json()["ideas"] == [idea]
    target = BOARD + "/" + str(idea["id"])
    assert other.delete(target, json={}, headers=HEADERS).status_code == 404
    assert visitor.delete(target, json={}, headers=HEADERS).status_code == 401
    assert owner.delete(target, json={}, headers=HEADERS).get_json() == {"deleted": True}
    assert visitor.get(BOARD).get_json()["ideas"] == []


def test_idea_cursor_and_publication_limit(offers: dict[str, Record]) -> None:
    people = [resident(offers, n) for n in ("Elm", "Birch", "Larch")]
    for i in range(21):
        response = people[i // 7].post(BOARD, json=IDEA | {"title": f"Idea {i}"}, headers=HEADERS)
        assert response.status_code == 201
    first = people[0].get(BOARD).get_json()
    assert [entry["id"] for entry in first["ideas"]] == list(range(21, 1, -1))
    assert first["next_before"] == 2
    # A later insert must not shift entries between cursor pages.
    assert people[0].post(BOARD, json=IDEA, headers=HEADERS).status_code == 201
    assert people[0].post(BOARD, json=IDEA, headers=HEADERS).status_code == 429
    second = people[0].get(BOARD + "?before=2").get_json()
    assert [entry["id"] for entry in second["ideas"]] == [1] and second["next_before"] is None
    for bad in ("0", "abc", "9999999999999999999"):
        assert people[0].get(BOARD + "?before=" + bad).status_code == 400


def test_practice_is_private_idempotent_and_uses_current_published_terms(
    offers: dict[str, Record],
) -> None:
    a, b, anon = resident(offers, "Elm"), resident(offers, "Pine"), resident(offers)
    intent = {"version": 1, "units": 4}
    assert anon.get(PRACTICE).status_code == 401
    assert anon.put(PROJECT, json=intent, headers=HEADERS).status_code == 401
    for bad in [
        intent | {"units": True},
        intent | {"units": 4.0},
        intent | {"units": 3},
        intent | {"units": 41},
        intent | {"version": False},
        intent | {"unit_price_minor": 1},
    ]:
        assert a.put(PROJECT, json=bad, headers=HEADERS).status_code == 400
    assert a.put(PRACTICE + "/missing", json=intent, headers=HEADERS).status_code == 404
    assert a.put(PROJECT, json=intent).status_code == 403
    first = {
        "project_id": "mill-roof",
        "project_name": "Mill roof solar",
        "version": 1,
        "units": 4,
        "unit_price_minor": 2500,
        "amount_minor": 10_000,
        "currency": "EUR",
    }
    for _ in range(2):
        assert a.put(PROJECT, json=intent, headers=HEADERS).get_json() == {"investments": [first]}
    assert b.get(PRACTICE).get_json() == {"investments": []}
    assert b.delete(PROJECT, json={}, headers=HEADERS).get_json() == {"investments": []}
    assert a.get(PRACTICE).get_json() == {"investments": [first]}
    assert a.put(PROJECT, json=intent | {"units": 40}, headers=HEADERS).get_json()[
        "investments"
    ] == [first | {"units": 40, "amount_minor": 100_000}]
    offers["mill-roof"].update(version=2, unit_price_minor=3000, project_name="Revised solar")
    assert a.put(PROJECT, json=intent, headers=HEADERS).status_code == 409
    assert a.get(PRACTICE).get_json()["investments"][0]["unit_price_minor"] == 2500
    updated = a.put(PROJECT, json=intent | {"version": 2}, headers=HEADERS)
    assert updated.get_json()["investments"] == [
        first
        | {
            "version": 2,
            "project_name": "Revised solar",
            "unit_price_minor": 3000,
            "amount_minor": 12_000,
        }
    ]
    offers.clear()
    assert a.get(PRACTICE).get_json()["investments"] == updated.get_json()["investments"]
    assert a.put(PROJECT, json=intent, headers=HEADERS).status_code == 404
    for _ in range(2):
        assert a.delete(PROJECT, json={}, headers=HEADERS).get_json() == {"investments": []}


@pytest.mark.parametrize("previous_version", [1, 2, 5, 6])
def test_account_migration_preserves_existing_resident_data(
    offers: dict[str, Record], tmp_path: Path, previous_version: int
) -> None:
    path = tmp_path / "accounts.sqlite3"
    token = "a" * 43
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO users VALUES (1,'Maple','old-password-hash')")
        db.execute("INSERT INTO saved VALUES (1,'mill-roof')")
        db.execute(
            "INSERT INTO sessions VALUES (?,1,?)",
            (hashlib.sha256(token.encode()).digest(), int(time.time()) + 1000),
        )
        if previous_version >= 2:
            db.executescript(participation.SCHEMA)
            db.execute(
                "INSERT INTO practice_investments VALUES "
                "(1,'mill-roof','Mill roof solar',1,6,2500,15000,'EUR')"
            )
        if previous_version >= 5:
            db.executescript(
                practice_receipts.SCHEMA
                + practice_receipts.WITHDRAWAL_SCHEMA
                + practice_payments.SCHEMA
                + practice_closing.SCHEMA
                + practice_register.SCHEMA
                + practice_register_chain.SCHEMA
                + practice_agreements.SCHEMA
                + community.SCHEMA
                + charity.SCHEMA
            )
            db.execute(
                "INSERT INTO ideas (user_id, title, body) VALUES (1, 'Shade trees', "
                "'Plant shade trees beside the village hall.')"
            )
        if previous_version == 6:
            db.executescript(cooperatives.SCHEMA)
            db.execute(
                "INSERT INTO coop_projects VALUES (?,1,'Packing shed','Orchard cooperative',"
                "'Local growers share a packing shed.','planning','Visit the shed.')",
                ("a" * 32,),
            )
        db.execute(f"PRAGMA user_version = {previous_version}")
    first = resident(offers)
    first.set_cookie(COOKIE, token, path=BASE)
    expected = {"user": {"username": "Maple"}, "saved_projects": ["mill-roof"]}
    assert first.get(BASE).get_json() == expected
    assert first.get(BASE + "/practice-receipts").get_json() == {"receipts": []}
    if previous_version >= 2:
        assert first.get(PRACTICE).get_json()["investments"][0]["amount_minor"] == 15000
    if previous_version >= 5:
        idea = first.get(BOARD + "/1").get_json()["idea"]
        assert idea["username"] == "Maple" and idea["title"] == "Shade trees"
        assert "project_id" not in idea
        suggestions = f"{BASE}/projects/resident-orchard/suggestions"
        assert first.get(suggestions).get_json()["suggestions"] == []
        linked = first.put(suggestions + "/1", headers=HEADERS, json={})
        assert linked.status_code == 200
        assert linked.get_json()["suggestions"][0]["body"] == idea["body"]
        public_idea = resident(offers).get(BOARD).get_json()["ideas"][0]
        assert public_idea == idea | {"mine": False, "project_id": "resident-orchard"}
    assert first.post(BOARD, json=IDEA, headers=HEADERS).status_code == 201
    assert first.put(PROJECT, json={"version": 1, "units": 4}, headers=HEADERS).status_code == 200
    restarted = resident(offers)
    restarted.set_cookie(COOKIE, token, path=BASE)
    assert restarted.get(BASE).get_json() == expected
    assert restarted.get(BOARD).get_json()["ideas"][0]["mine"] is True
    assert restarted.get(PRACTICE).get_json()["investments"][0]["units"] == 4
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 12
        if previous_version == 6:
            existing = db.execute(
                "SELECT name, cooperative, manager FROM coop_projects WHERE id = ?", ("a" * 32,)
            ).fetchone()
            assert existing == ("Packing shed", "Orchard cooperative", 1)

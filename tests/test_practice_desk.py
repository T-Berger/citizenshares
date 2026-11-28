from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from werkzeug.test import Client

from citizienshares import practice_receipts, practice_settlement
from citizienshares.accounts import account_database
from citizienshares.map_server import create_app, offer_repository

DESK = "/admin/practice"
LOCAL = {"REMOTE_ADDR": "127.0.0.1"}
RESIDENT_HEADERS = {"Origin": "http://localhost", "X-CSRF-Protection": "1"}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Client:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.delenv("CITIZENSHARES_ORGANIZER_PASSWORD", raising=False)
    monkeypatch.setattr(
        practice_settlement,
        "time",
        SimpleNamespace(time=lambda: datetime(2027, 2, 1, tzinfo=UTC).timestamp()),
    )
    return Client(create_app(local_organizer=True))


def seed_receipt(units: int, withdrawn: bool = False) -> str:
    now = int(datetime(2026, 10, 10, tzinfo=UTC).timestamp())
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO users VALUES (1,'WillowPractice','fixture')")
        repository = offer_repository()
        data = {
            "project_id": "mill-roof",
            "offer_id": "mill-roof-ordinary",
            "version": 1,
            "units": units,
            "confirmation_key": f"desk-confirmation-{units}",
        }
        result, status = practice_receipts.confirm(db, 1, data, repository, now)
        assert status == 201
        receipt = result["receipt"]
        assert isinstance(receipt, dict)
        reference = str(receipt["reference"])
        if withdrawn:
            assert practice_receipts.withdraw(db, 1, reference, now + 1)[1] == 200
        return reference


def test_desk_is_restricted_and_checks_organizer_context(client: Client) -> None:
    public = Client(create_app())
    assert (
        public.post(
            "/api/v1/account/register",
            headers=RESIDENT_HEADERS,
            json={"username": "ResidentExample", "password": "a fictional test passphrase"},
        ).status_code
        == 201
    )
    for path in (
        DESK,
        DESK + "/report",
        DESK + "/allotments",
        "/admin/practice.html",
        "/admin/practice.js",
    ):
        assert public.get(path, environ_base=LOCAL).status_code == 404
        assert client.get(path, environ_base={"REMOTE_ADDR": "192.0.2.0"}).status_code == 404
    assert client.get(DESK, environ_base=LOCAL).status_code == 200
    assert "/admin/practice" in client.get("/admin/offers/new", environ_base=LOCAL).get_data(
        as_text=True
    )
    assert client.get(DESK + "/payment", environ_base=LOCAL).status_code == 405
    assert client.post(DESK + "/report", environ_base=LOCAL).status_code == 405
    token = client.get("/admin/offers/context", environ_base=LOCAL).get_json()["csrf_token"]
    for headers in (
        RESIDENT_HEADERS,
        {"X-CSRF-Token": token},
        {"Origin": "https://other.invalid", "X-CSRF-Token": token},
    ):
        assert (
            client.post(DESK + "/payment", json={}, environ_base=LOCAL, headers=headers).status_code
            == 403
        )
    headers = {"Origin": "http://localhost", "X-CSRF-Token": token}
    assert client.post(DESK + "/return", headers=headers, environ_base=LOCAL).status_code == 415
    assert (
        client.post(
            DESK + "/return", json="x" * 9000, headers=headers, environ_base=LOCAL
        ).status_code
        == 413
    )
    assert client.get(DESK + "/report", environ_base=LOCAL).cache_control.no_store


def test_desk_reconciles_closes_returns_and_downloads(client: Client) -> None:
    reference, other = seed_receipt(2400), seed_receipt(4, withdrawn=True)
    token = client.get("/admin/offers/context", environ_base=LOCAL).get_json()["csrf_token"]
    headers = {"Origin": "http://localhost", "X-CSRF-Token": token}

    def post(action: str, data: dict[str, object]) -> dict[str, object]:
        response = client.post(DESK + "/" + action, json=data, headers=headers, environ_base=LOCAL)
        assert response.status_code in (200, 201), response.get_data(as_text=True)
        return dict(response.get_json())

    event = {
        "reference": reference,
        "payment_id": "p1",
        "event_id": "e1",
        "kind": "cleared",
        "amount_minor": 6_000_000,
        "currency": "EUR",
    }
    assert post("payment", event) == post("payment", event)
    post(
        "payment",
        {**event, "payment_id": "p2", "event_id": "e2", "amount_minor": 10000, "reference": other},
    )
    post(
        "payment",
        {
            **event,
            "payment_id": "p3",
            "event_id": "e3",
            "amount_minor": 50,
            "reference": "unidentified",
        },
    )
    report = client.get(DESK + "/report", environ_base=LOCAL).get_json()
    assert report["unmatched"][0]["reference"] == "unidentified" and len(report["events"]) == 3
    withdrawn = next(r for r in report["subscriptions"] if r["reference"] == other)
    assert withdrawn["return"]["pending_minor"] == 10000
    return_event = {"reference": other, "event_id": "return-2", "amount_minor": 10000}
    assert post("return", return_event) == post("return", return_event)
    query = {"project_id": "mill-roof", "version": 1}
    assert (
        client.get(DESK + "/allotments", query_string=query, environ_base=LOCAL).status_code == 404
    )
    closed = post("close", {**query, "decision": "successful"})
    assert closed == post("close", {**query, "decision": "successful"})
    export = client.get(DESK + "/allotments", query_string=query, environ_base=LOCAL)
    assert "attachment" in export.headers["Content-Disposition"]
    assert export.get_json()["allotments"] == [
        {"reference": reference, "amount_minor": 6_000_000, "units": 2400}
    ]
    assert (
        client.get(DESK + "/snapshot", query_string=query, environ_base=LOCAL).get_json() == closed
    )
    assert client.get(DESK + "/report", environ_base=LOCAL).get_json()["closings"] == [
        closed["closing"]
    ]
    conflict = client.post(
        DESK + "/close",
        json={**query, "decision": "unsuccessful"},
        headers=headers,
        environ_base=LOCAL,
    )
    assert conflict.status_code == 409

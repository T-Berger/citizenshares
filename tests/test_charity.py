import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest
from werkzeug.test import Client
from werkzeug.wrappers import Response

from citizienshares import charity
from citizienshares.accounts import account_database
from citizienshares.map_server import create_app

PROJECT = "mill-roof"
KEY = "fictional-neighbour-energy-gift-key-001"
API = f"/api/v1/projects/{PROJECT}/appeal"
HEADERS = {"Origin": "http://localhost", "X-CSRF-Protection": "1"}


@pytest.fixture
def db() -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(charity.SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def test_checkouts_and_pending_adjustments(db: sqlite3.Connection) -> None:
    gift = charity.checkout(db, PROJECT, KEY)
    assert charity.checkout(db, PROJECT, KEY) == gift
    assert charity.confirm_payment(db, gift["reference"]) == gift
    assert charity.statement(db, PROJECT)["gift_count"] == 0
    paid = charity.simulate_checkout(db, PROJECT, KEY, "paid")
    assert charity.simulate_checkout(db, PROJECT, KEY, "paid") == paid
    assert charity.confirm_payment(db, paid["reference"]) == paid
    assert paid["reference"] == gift["reference"] and paid["confirmed_at"]
    before = charity.statement(db, PROJECT)
    assert (before["gift_count"], before["gross_minor"], before["fees_minor"]) == (1, 500, 10)
    ref = gift["reference"]
    pending = charity.adjust(db, ref, "refund-1", "refund", 500, "pending")
    assert charity.adjust(db, ref, "refund-1", "refund", 500, "pending") == pending
    assert not pending["adjustments"][0]["confirmed_at"]
    assert charity.statement(db, PROJECT)["pending_refund_minor"] == 500
    assert charity.statement(db, PROJECT)["net_minor"] == 490
    returned = charity.adjust(db, ref, "refund-1", "refund", 500, "confirmed")
    assert returned["adjustments"][0]["confirmed_at"]
    assert charity.adjust(db, ref, "refund-1", "refund", 500, "pending") == returned
    assert charity.adjust(db, ref, "refund-1", "refund", 500, "confirmed") == returned
    after = charity.statement(db, PROJECT)
    assert (
        after["gift_count"],
        after["refund_count"],
        after["retained_minor"],
        after["net_minor"],
    ) == (1, 1, 0, -10)
    assert after["pending_refund_minor"] == 0


@pytest.mark.parametrize(
    "field",
    [
        "national_review",
        "registration",
        "provider_acceptance",
        "payments_enabled",
        "settlements_enabled",
    ],
)
def test_recipient_gates_block_checkout_and_recheck_open_payment(
    db: sqlite3.Connection, field: str
) -> None:
    gift = charity.checkout(db, PROJECT, KEY)
    old = charity.readiness(db, PROJECT)[field]
    disabled = charity.set_readiness(
        db, PROJECT, {field: False if field.endswith("_enabled") else ""}
    )
    assert (
        disabled["practice_checkout_enabled"] is False
        and disabled["live_checkout_enabled"] is False
    )
    with pytest.raises(ValueError, match="unavailable"):
        charity.checkout(db, PROJECT, KEY + "B")
    assert charity.checkout(db, PROJECT, KEY) == gift
    with pytest.raises(ValueError, match="unavailable"):
        charity.simulate_checkout(db, PROJECT, KEY, "paid")
    charity.set_readiness(db, PROJECT, {field: bool(old) if field.endswith("_enabled") else old})
    assert charity.simulate_checkout(db, PROJECT, KEY, "paid")["status"] == "paid"


@pytest.mark.parametrize(
    "field,value",
    [("currency", "USD"), ("mode", "live"), ("amount_minor", 10), ("profile", "test-other")],
)
def test_confirmation_checks_recipient_provider_record(
    db: sqlite3.Connection, field: str, value: object
) -> None:
    gift = charity.checkout(db, PROJECT, KEY)
    db.execute(
        "INSERT INTO charity_profiles VALUES ('test-other','review','registration','scope',1,1)"
    )
    db.execute(f"UPDATE charity_provider_payments SET {field}=?,status='paid'", (value,))
    with pytest.raises(ValueError, match="provider record"):
        charity.confirm_payment(db, gift["reference"])
    assert charity.statement(db, PROJECT)["gift_count"] == 0


def test_abandonment_and_chargeback_limits(db: sqlite3.Connection) -> None:
    first = charity.checkout(db, PROJECT, KEY)
    abandoned = charity.simulate_checkout(db, PROJECT, KEY, "abandoned")
    assert abandoned["status"] == "abandoned" and abandoned["confirmed_at"] is None
    with pytest.raises(ValueError, match="finished"):
        charity.simulate_checkout(db, PROJECT, KEY, "paid")
    with pytest.raises(ValueError, match="confirmed practice gift"):
        charity.adjust(db, first["reference"], "cb-1", "chargeback", 500, "confirmed")
    assert charity.statement(db, PROJECT)["gross_minor"] == 0

    second = charity.checkout(db, PROJECT, KEY + "B")
    charity.simulate_checkout(db, PROJECT, KEY + "B", "paid")
    ref = second["reference"]
    charity.adjust(db, ref, "cb-1", "chargeback", 350, "pending")
    with pytest.raises(ValueError, match="remaining"):
        charity.adjust(db, ref, "refund-2", "refund", 250, "confirmed")
    with pytest.raises(ValueError, match="already identifies"):
        charity.adjust(db, ref, "cb-1", "refund", 350, "confirmed")
    charity.adjust(db, ref, "cb-1", "chargeback", 350, "confirmed")
    charity.adjust(db, ref, "refund-2", "refund", 150, "confirmed")
    statement = charity.statement(db, PROJECT)
    assert statement["chargeback_count"] == 1 and statement["chargeback_minor"] == 350
    assert statement["refund_minor"] == 150 and statement["net_minor"] == -10


def test_concurrent_checkouts_and_notifications(tmp_path: Path) -> None:
    path = tmp_path / "charity.sqlite3"
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(charity.SCHEMA)

    def contribute(_: int) -> tuple[str, str]:
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN IMMEDIATE")
            opened = charity.checkout(conn, PROJECT, KEY)
            paid = charity.simulate_checkout(conn, PROJECT, KEY, "paid")
            return opened["payment_id"], paid["confirmed_at"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(contribute, range(8)))
    assert len(set(results)) == 1
    with closing(sqlite3.connect(path)) as conn:
        assert charity.statement(conn, PROJECT)["gross_minor"] == 500


def test_public_appeal_and_private_rehearsal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CITIZENSHARES_DB_PATH", raising=False)
    client = Client(create_app())
    page = client.get(f"/projects/{PROJECT}/appeal").get_data(as_text=True)
    assert "Feldheim Neighbour Aid Association" in page and "€1,000.00" in page and "€0.10" in page
    assert client.get("/projects/village-grocery/appeal").status_code == 404
    assert client.get(API).get_json()["statement"]["gross_minor"] == 0
    body = {"key": KEY}
    assert client.get(API + "/pay").status_code == 405
    assert client.post(API + "/checkout", json=body).status_code == 403
    assert (
        client.post(
            API + "/checkout", json=body, headers={**HEADERS, "Origin": "https://elsewhere.invalid"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            API + "/checkout", json={**body, "amount_minor": 1}, headers=HEADERS
        ).status_code
        == 400
    )
    first = client.post(API + "/checkout", json=body, headers=HEADERS).get_json()["gift"]
    paid = client.post(API + "/pay", json=body, headers=HEADERS).get_json()["gift"]
    assert first["payment_id"] == paid["payment_id"] and paid["status"] == "paid"
    assert (
        client.post(API + "/receipt", json={"key": KEY + "X"}, headers=HEADERS).status_code == 400
    )
    assert client.post(API + "/receipt", json=body, headers=HEADERS).get_json()["gift"] == paid
    public = client.get(API).get_json()
    assert public["statement"]["gift_count"] == 1
    assert paid["reference"] not in str(public) and paid["payment_id"] not in str(public)
    assert KEY not in str(paid)
    for identifier in (paid["reference"], paid["payment_id"]):
        other = Client(create_app())
        response = other.post(API + "/receipt", json={"key": identifier}, headers=HEADERS)
        assert response.status_code == 400 and "gift" not in response.get_json()
    # Published gift pages and opaque-key private responses are never cached.
    assert client.get(API).cache_control.no_store
    assert client.post(API + "/receipt", json=body, headers=HEADERS).cache_control.no_store


def test_unpublished_appeal_preserves_gift_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CITIZENSHARES_DB_PATH", raising=False)
    monkeypatch.delenv("CITIZENSHARES_DISABLE_SAMPLE_APPEALS", raising=False)
    client = Client(create_app())
    links = {p["id"]: p["appeal"] for p in client.get("/projects.json").get_json() if "appeal" in p}
    assert set(links) == {PROJECT}
    assert client.get(links[PROJECT]["href"]).status_code == 200
    client.post(API + "/checkout", json={"key": KEY}, headers=HEADERS)
    assert (
        client.post(API + "/pay", json={"key": KEY}, headers=HEADERS).get_json()["gift"]["status"]
        == "paid"
    )
    monkeypatch.setenv("CITIZENSHARES_DISABLE_SAMPLE_APPEALS", "1")
    assert all("appeal" not in p for p in client.get("/projects.json").get_json())
    assert client.get("/projects/mill-roof/appeal").status_code == 404
    assert (
        client.post(API + "/checkout", json={"key": KEY + "X"}, headers=HEADERS).status_code == 404
    )
    assert (
        client.post(API + "/receipt", json={"key": KEY}, headers=HEADERS).get_json()["gift"][
            "status"
        ]
        == "paid"
    )


def test_switching_an_appeal_keeps_its_gifts_and_recipient_separate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CITIZENSHARES_DB_PATH", raising=False)
    client = Client(create_app())
    path = "/api/v1/projects/village-grocery"
    project = client.get(path).get_json()
    appeal = path + "/appeal"

    def gift(action: str, key: str) -> Response:
        return client.post(appeal + "/" + action, json={"key": key}, headers=HEADERS)

    with account_database() as conn:
        charity.set_appeal_active(conn, project, True)
    assert client.get(path).get_json()["appeal"]["href"] == "/projects/village-grocery/appeal"
    recipient = client.get(appeal).get_json()["recipient"]
    assert project["name"] in recipient
    assert gift("checkout", KEY).get_json()["gift"]["recipient"] == recipient
    paid = gift("pay", KEY).get_json()["gift"]
    assert paid["status"] == "paid" and paid["project_id"] == project["id"]
    assert client.get(API).get_json()["statement"]["gift_count"] == 0
    assert client.post(API + "/receipt", json={"key": KEY}, headers=HEADERS).status_code == 400

    assert gift("checkout", KEY + "B").get_json()["gift"]["status"] == "open"
    with account_database() as conn:
        charity.set_appeal_active(conn, project, False)
    assert "appeal" not in client.get(path).get_json()
    assert client.get(appeal).status_code == 404
    assert gift("checkout", KEY + "C").status_code == 404
    assert gift("pay", KEY + "B").status_code == 404
    assert gift("receipt", KEY).get_json()["gift"] == paid
    assert gift("abandon", KEY + "B").get_json()["gift"]["status"] == "abandoned"

    with account_database() as conn:
        charity.set_appeal_active(conn, project, True)
        charity.set_appeal_active(conn, project, True)
    reopened = client.get(appeal).get_json()
    assert reopened["practice_checkout_enabled"] and reopened["recipient"] == recipient
    assert reopened["statement"]["gift_count"] == 1
    assert gift("receipt", KEY).get_json()["gift"] == paid


def test_existing_ledger_keeps_recipient_capabilities_and_gift_history_on_upgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    with account_database() as conn:
        charity.checkout(conn, PROJECT, KEY)
        paid = charity.simulate_checkout(conn, PROJECT, KEY, "paid")
        charity.set_readiness(conn, PROJECT, {"payments_enabled": False})
        conn.execute("DROP TABLE charity_appeals")
        conn.execute("PRAGMA user_version = 10")
    with account_database() as conn:
        assert charity.active_project_ids(conn) == {PROJECT}
        assert not charity.readiness(conn, PROJECT)["practice_checkout_enabled"]
        assert charity.gift_receipt(conn, PROJECT, KEY) == paid
        assert charity.statement(conn, PROJECT)["gross_minor"] == 500


def test_missing_profile_disables_checkouts_until_all_evidence_is_present(
    db: sqlite3.Connection,
) -> None:
    db.execute("DELETE FROM charity_profiles")
    readiness = charity.readiness(db, PROJECT)
    assert not readiness["practice_checkout_enabled"] and not readiness["live_checkout_enabled"]
    with pytest.raises(ValueError, match="unavailable"):
        charity.checkout(db, PROJECT, KEY)
    assert not charity.set_readiness(db, PROJECT, {"payments_enabled": True})[
        "practice_checkout_enabled"
    ]
    for field in ("national_review", "registration", "provider_acceptance"):
        charity.set_readiness(db, PROJECT, {field: "Fictional review reference"})
    assert charity.set_readiness(db, PROJECT, {"settlements_enabled": True})[
        "practice_checkout_enabled"
    ]


def test_unverified_provider_never_exposes_or_confirms_a_receipt(db: sqlite3.Connection) -> None:
    gift = charity.checkout(db, PROJECT, KEY)
    db.execute("UPDATE charity_provider_payments SET currency='USD'")
    with pytest.raises(charity.UnverifiedPayment):
        charity.gift_receipt(db, PROJECT, KEY)
    with pytest.raises(charity.UnverifiedPayment):
        charity.simulate_checkout(db, PROJECT, KEY, "paid")
    with pytest.raises(charity.UnverifiedPayment):
        charity.confirm_payment(db, gift["reference"])
    assert db.execute("SELECT status FROM charity_provider_payments").fetchone()[0] == "open"
    assert charity.statement(db, PROJECT)["gift_count"] == 0

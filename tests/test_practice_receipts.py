import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from werkzeug.test import Client

from citizienshares.accounts import BASE, COOKIE
from citizienshares.map_server import create_app
from citizienshares.offer_repository import OfferRepository

RECEIPTS = BASE + "/practice-receipts"
HEADERS = {"Origin": "http://localhost", "X-CSRF-Protection": "1"}
RESIDENT = {"username": "HazelHill", "password": "a fictional village passphrase"}
ORDER = {
    "project_id": "mill-roof",
    "offer_id": "mill-roof-ordinary",
    "version": 1,
    "units": 5,
    "confirmation_key": "fictional-practice-order-1",
}


@pytest.fixture
def volume(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    mount = tmp_path / "volume"
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(mount))
    for override in (
        "CITIZENSHARES_DATA_DIR",
        "CITIZENSHARES_DB_PATH",
        "CITIZENSHARES_ORGANIZER_PASSWORD",
    ):
        monkeypatch.delenv(override, raising=False)
    return mount / "citizenshares"


def register(username: str = RESIDENT["username"]) -> Client:
    client = Client(create_app())
    response = client.post(
        BASE + "/register", json=RESIDENT | {"username": username}, headers=HEADERS
    )
    assert response.status_code == 201
    return client


def test_receipt_uses_reviewed_terms_even_after_an_offer_revision(
    volume: Path, tmp_path: Path
) -> None:
    resident = register()
    source = resident.get("/api/v1/projects/mill-roof/offer").get_json()
    terms = tmp_path / "offers" / "mill-roof"
    terms.mkdir(parents=True)
    for version in range(1, source["version"] + 1):
        archived = resident.get(f"/api/v1/projects/mill-roof/offer/versions/{version}").get_json()
        (terms / f"{version}.json").write_text(json.dumps(archived))
    revision = source["version"] + 1
    (terms / f"{revision}.json").write_text(
        json.dumps(source | {"version": revision, "unit_price_minor": 2000})
    )
    catalog = tmp_path / "projects.json"
    catalog.write_text(json.dumps([{"id": "mill-roof", "offer_version": revision}]))
    OfferRepository(volume / "offers.sqlite3", catalog, terms.parent)
    assert resident.get("/api/v1/projects/mill-roof/offer").get_json()["version"] == revision

    before = datetime.now(UTC).replace(microsecond=0)
    confirmation = resident.post(RECEIPTS, headers=HEADERS, json=ORDER)
    assert confirmation.status_code == 201 and confirmation.cache_control.no_store
    receipt = confirmation.get_json()["receipt"]
    assert receipt["reference"] and "confirmation_key" not in receipt
    assert {field: receipt[field] for field in ("project_id", "offer_id", "version", "units")} == {
        field: ORDER[field] for field in ("project_id", "offer_id", "version", "units")
    }
    assert (
        receipt["project_name"],
        receipt["unit_price_minor"],
        receipt["amount_minor"],
        receipt["currency"],
    ) == ("Mill roof solar", 2500, 12500, "EUR")
    confirmed = datetime.fromisoformat(receipt["confirmed_at"])
    deadline = datetime.fromisoformat(receipt["withdrawal_deadline"])
    assert before <= confirmed <= datetime.now(UTC)
    assert deadline - confirmed == timedelta(days=4)
    changed = resident.post(RECEIPTS, headers=HEADERS, json=ORDER | {"version": revision})
    assert changed.status_code == 409
    assert resident.get(RECEIPTS).get_json() == {"receipts": [receipt]}
    assert resident.get(BASE + "/practice-investments").get_json() == {"investments": []}


@pytest.mark.parametrize(("project", "price"), [("mill-roof", 2500), ("village-grocery", 2000)])
def test_one_share_from_the_current_offer_creates_a_private_practice_receipt(
    volume: Path, project: str, price: int
) -> None:
    resident = register()
    offer = resident.get(f"/api/v1/projects/{project}/offer").get_json()
    order = {
        "project_id": project,
        "offer_id": offer["offer_id"],
        "version": offer["version"],
        "units": 1,
        "confirmation_key": str(uuid4()),
    }
    assert resident.post(RECEIPTS, headers=HEADERS, json=order | {"units": 0}).status_code == 400
    response = resident.post(RECEIPTS, headers=HEADERS, json=order)
    assert response.status_code == 201
    receipt = response.get_json()["receipt"]
    assert (receipt["units"], receipt["amount_minor"], receipt["version"]) == (
        1,
        price,
        offer["version"],
    )
    assert resident.get(RECEIPTS).get_json()["receipts"] == [receipt]


@pytest.mark.parametrize("restore_backup", [False, True], ids=["restart", "restored-volume"])
def test_account_project_and_private_receipt_survive_app_recreation(
    volume: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, restore_backup: bool
) -> None:
    owner = register()
    other = register("WillowBrook")
    project = {
        "request_id": str(uuid4()),
        "name": "Fictional orchard packing room",
        "category": "logistics",
        "village": "Willow Village",
        "purpose": "Give growers a shared place to pack fruit.",
        "operations": "Growers could book packing tables by the hour.",
        "benefit": "Local farms could prepare deliveries closer to home.",
        "latitude": 52.01,
        "longitude": 12.81,
    }
    publication = owner.post(BASE + "/projects", headers=HEADERS, json=project)
    assert publication.status_code == 201
    project_id = publication.get_json()["id"]
    donations = f"{BASE}/projects/{project_id}/donations"
    assert owner.put(donations, headers=HEADERS, json={"active": True}).status_code == 200
    receipt = owner.post(RECEIPTS, headers=HEADERS, json=ORDER).get_json()["receipt"]
    assert other.get(RECEIPTS).get_json() == {"receipts": []}
    # A browser retry identifier is private to the resident who supplied it.
    separate = other.post(RECEIPTS, headers=HEADERS, json=ORDER)
    assert (
        separate.status_code == 201
        and separate.get_json()["receipt"]["reference"] != receipt["reference"]
    )

    if restore_backup:
        snapshot = tmp_path / "backup"
        snapshot.mkdir()
        restored = tmp_path / "restored-volume" / "citizenshares"
        restored.mkdir(parents=True)
        for filename in ("accounts.sqlite3", "offers.sqlite3"):
            with (
                closing(
                    sqlite3.connect((volume / filename).as_uri() + "?mode=ro", uri=True)
                ) as live,
                closing(sqlite3.connect(snapshot / filename)) as backup,
                closing(sqlite3.connect(restored / filename)) as target,
            ):
                live.backup(backup)
                backup.backup(target)
        volume.rename(tmp_path / "original-data")
        monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(restored.parent))
        volume = restored

    fresh = Client(create_app())
    assert fresh.get(RECEIPTS).status_code == 401
    assert fresh.post(BASE + "/login", json=RESIDENT, headers=HEADERS).status_code == 200
    assert fresh.get(BASE + "/projects").get_json()["projects"] == [
        {"id": project_id, "name": project["name"], "donations_active": True}
    ]
    assert (
        fresh.get("/api/v1/projects/" + project_id).get_json()["submitted_by"]
        == RESIDENT["username"]
    )
    assert fresh.get(RECEIPTS).get_json() == {"receipts": [receipt]}
    replay = fresh.post(RECEIPTS, headers=HEADERS, json=ORDER)
    assert replay.status_code == 200 and replay.get_json() == {"receipt": receipt}
    next_order = {**ORDER, "units": 6, "confirmation_key": str(uuid4())}
    newer = fresh.post(RECEIPTS, headers=HEADERS, json=next_order).get_json()["receipt"]
    assert fresh.get(RECEIPTS).get_json() == {"receipts": [newer, receipt]}
    assert (volume / "accounts.sqlite3").is_file() and (volume / "offers.sqlite3").is_file()


def test_confirmation_requires_a_resident_and_matching_offer_inputs(volume: Path) -> None:
    guest = Client(create_app())
    assert guest.post(RECEIPTS, headers=HEADERS, json=ORDER).status_code == 401
    owner = register()
    assert owner.post(RECEIPTS, json=ORDER).status_code == 403
    assert (
        owner.post(
            RECEIPTS, headers=HEADERS | {"Origin": "https://outside.example"}, json=ORDER
        ).status_code
        == 403
    )
    for changes in (
        {"units": True},
        {"units": 3},
        {"units": 4001},
        {"version": False},
        {"confirmation_key": ""},
        {"unit_price_minor": 1},
        {"user_id": 2},
    ):
        assert owner.post(RECEIPTS, headers=HEADERS, json=ORDER | changes).status_code == 400
    for changes in ({"project_id": "missing"}, {"offer_id": "another-offer"}, {"version": 100}):
        assert owner.post(RECEIPTS, headers=HEADERS, json=ORDER | changes).status_code == 404
    assert owner.get(RECEIPTS).get_json() == {"receipts": []}


def test_simultaneous_retries_create_one_receipt(volume: Path) -> None:
    owner = register()
    session = owner.get_cookie(COOKIE, path=BASE)
    assert session is not None
    app = create_app()

    def confirm(_: int) -> tuple[int, str]:
        client = Client(app)
        client.set_cookie(COOKIE, session.value, path=BASE)
        response = client.post(RECEIPTS, headers=HEADERS, json=ORDER)
        return response.status_code, response.get_json()["receipt"]["reference"]

    with ThreadPoolExecutor(max_workers=4) as workers:
        outcomes = list(workers.map(confirm, range(8)))
    assert sorted(status for status, _ in outcomes) == [200] * 7 + [201]
    receipts = owner.get(RECEIPTS).get_json()["receipts"]
    assert len(receipts) == 1 and {ref for _, ref in outcomes} == {receipts[0]["reference"]}


def test_legacy_receipt_withdrawal_survives_restart_and_retries(
    volume: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = register()
    receipt = owner.post(RECEIPTS, json=ORDER, headers=HEADERS).get_json()["receipt"]
    assert receipt["withdrawn_at"] is None
    # Version 3 stored confirmed receipts before withdrawal history existed.
    with closing(sqlite3.connect(volume / "accounts.sqlite3")) as db, db:
        db.execute("DROP TABLE practice_withdrawals")
        db.execute("PRAGMA user_version = 3")
    assert owner.get(RECEIPTS).get_json() == {"receipts": [receipt]}
    url = f"{RECEIPTS}/{receipt['reference']}/withdraw"
    deadline = datetime.fromisoformat(receipt["withdrawal_deadline"])
    last_second = deadline - timedelta(seconds=1)
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: last_second.timestamp())

    response = owner.post(url, json={}, headers=HEADERS)
    assert response.status_code == 200 and response.cache_control.no_store
    withdrawn = response.get_json()["receipt"]
    assert datetime.fromisoformat(withdrawn["withdrawn_at"]) == last_second
    assert withdrawn == receipt | {"withdrawn_at": withdrawn["withdrawn_at"]}

    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: deadline.timestamp() + 1)
    fresh = Client(create_app())
    assert fresh.post(BASE + "/login", json=RESIDENT, headers=HEADERS).status_code == 200
    for path, body in ((url, {}), (RECEIPTS, ORDER)):
        replay = fresh.post(path, json=body, headers=HEADERS)
        assert replay.status_code == 200 and replay.get_json() == {"receipt": withdrawn}
    assert fresh.get(RECEIPTS).get_json() == {"receipts": [withdrawn]}


def test_unwithdrawn_receipt_cannot_be_withdrawn_at_or_after_deadline(
    volume: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = register()
    receipt = owner.post(RECEIPTS, json=ORDER, headers=HEADERS).get_json()["receipt"]
    url = f"{RECEIPTS}/{receipt['reference']}/withdraw"
    deadline = datetime.fromisoformat(receipt["withdrawal_deadline"]).timestamp()
    for instant in (deadline, deadline + 1):
        monkeypatch.setattr("citizienshares.accounts.time.time", lambda now=instant: now)
        assert owner.post(url, json={}, headers=HEADERS).status_code == 409
    assert owner.get(RECEIPTS).get_json() == {"receipts": [receipt]}


def test_withdrawal_requires_the_receipt_owner_and_same_origin(volume: Path) -> None:
    owner = register()
    receipt = owner.post(RECEIPTS, json=ORDER, headers=HEADERS).get_json()["receipt"]
    url = f"{RECEIPTS}/{receipt['reference']}/withdraw"
    guest = Client(create_app())
    assert guest.post(url, json={}, headers=HEADERS).status_code == 401
    other = register("WillowBrook")
    denied = other.post(url, json={}, headers=HEADERS)
    unknown = other.post(f"{RECEIPTS}/CS-{uuid4().hex}/withdraw", json={}, headers=HEADERS)
    assert denied.status_code == unknown.status_code == 404
    assert denied.get_json() == unknown.get_json()
    assert owner.post(url, json={}).status_code == 403
    foreign = HEADERS | {"Origin": "https://outside.example"}
    assert owner.post(url, json={}, headers=foreign).status_code == 403
    assert owner.get(RECEIPTS).get_json() == {"receipts": [receipt]}


def test_switching_accounts_invalidates_the_previously_reviewed_confirmation(volume: Path) -> None:
    browser = register()
    reviewed_by = browser.get(BASE).get_json()["user"]["username"]
    second_resident = RESIDENT | {"username": "RowanHill"}
    register(second_resident["username"])
    assert browser.post(BASE + "/login", json=second_resident, headers=HEADERS).status_code == 200

    stale = browser.post(RECEIPTS, json=ORDER, headers=HEADERS | {"X-Draft-Owner": reviewed_by})
    assert stale.status_code == 409
    assert browser.get(RECEIPTS).get_json() == {"receipts": []}
    assert browser.post(BASE + "/login", json=RESIDENT, headers=HEADERS).status_code == 200
    assert browser.get(RECEIPTS).get_json() == {"receipts": []}
    matched = browser.post(RECEIPTS, json=ORDER, headers=HEADERS | {"X-Draft-Owner": reviewed_by})
    assert matched.status_code == 201

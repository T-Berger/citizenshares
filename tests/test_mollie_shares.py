import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from werkzeug.test import Client

from citizienshares import accounts, mollie_shares
from citizienshares.map_server import create_app

BASE = accounts.BASE + "/mollie-share-checkouts"
HEADERS = {"X-CSRF-Protection": "1", "Origin": "http://localhost"}
SELECTION = {
    "project_id": "mill-roof",
    "offer_id": "mill-roof-ordinary",
    "version": 3,
    "units": 3,
    "confirmation_key": "fictional-retry-001",
}
NOW = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp())
CHECKOUT = "https://www.mollie.com/checkout/select-method/example"


@pytest.fixture(autouse=True)
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "test_example")
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: NOW)
    return tmp_path / "accounts.sqlite3"


def resident(name: str = "BirchResident") -> Client:
    client = Client(create_app())
    registered = client.post(
        accounts.BASE + "/register",
        json={"username": name, "password": "a fictional resident passphrase"},
        headers=HEADERS,
    )
    assert registered.status_code == 201
    return client


def setup_provider(
    monkeypatch: pytest.MonkeyPatch, respond: Callable[[httpx.Request], httpx.Response]
) -> None:
    client_class = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kw: client_class(transport=httpx.MockTransport(respond), **kw),
    )


def test_payment_follows_server_offer_and_private_provider_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, other = resident(), resident("OtherResident")
    sent: list[httpx.Request] = []
    payment: dict[str, object] = {}

    def respond(req: httpx.Request) -> httpx.Response:
        sent.append(req)
        assert req.headers["Authorization"] == "Bearer test_example"
        if req.method == "POST":
            assert str(req.url) == mollie_shares.PAYMENTS
            data = json.loads(req.content)
            assert data["amount"] == {"currency": "EUR", "value": "75.00"}
            ref = data["metadata"]["share_test"]
            assert ref == req.headers["Idempotency-Key"]
            assert (
                data["redirectUrl"]
                == f"http://localhost/projects/mill-roof/offer?mollie_share={ref}"
            )
            assert "BirchResident" not in str(data)
            payment.update(
                resource="payment",
                id="tr_Solar1",
                profileId="pfl_Demo",
                mode="test",
                amount=data["amount"],
                metadata=data["metadata"],
                status="open",
                _links={"checkout": {"href": CHECKOUT}},
            )
            return httpx.Response(201, json=payment)
        assert req.method == "GET" and str(req.url) == mollie_shares.PAYMENTS + "/tr_Solar1"
        return httpx.Response(200, json=payment)

    setup_provider(monkeypatch, respond)
    created = owner.post(BASE, json=SELECTION, headers=HEADERS)
    assert created.status_code == 201 and created.cache_control.no_store
    view = created.get_json()["checkout"]
    assert (
        view["amount_minor"] == 7500
        and view["status"] == "open"
        and view["checkout_url"] == CHECKOUT
    )
    path = BASE + "/" + view["reference"]
    assert Client(create_app()).get(path).status_code == 401
    assert other.get(path).status_code == 404
    assert len(sent) == 1
    assert owner.post(BASE, json=SELECTION, headers=HEADERS).get_json()["checkout"] == view
    assert owner.post(BASE, json=SELECTION | {"units": 4}, headers=HEADERS).status_code == 409
    assert [r.method for r in sent] == ["POST", "GET"]
    # Claims in a return URL cannot change provider status.
    assert owner.get(path + "?status=paid").get_json()["checkout"]["status"] == "open"
    for status in ("pending", "authorized", "paid", "expired", "canceled", "failed"):
        payment["status"] = status
        assert owner.get(path).get_json()["checkout"] == view | {
            "status": status,
            "checkout_url": None,
        }
    assert owner.get(accounts.BASE + "/practice-receipts").get_json()["receipts"] == []
    assert owner.get(accounts.BASE + "/holdings").get_json()["holdings"] == []


def test_rejects_invalid_inputs_and_credentials_before_any_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected(_: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid checkout should not contact provider")

    setup_provider(monkeypatch, unexpected)
    owner = resident()
    assert Client(create_app()).post(BASE, json=SELECTION, headers=HEADERS).status_code == 401
    assert owner.post(BASE, json=SELECTION).status_code == 403
    for fields in (
        {"units": False},
        {"units": 0},
        {"units": 4_001},
        {"amount_minor": 1},
        {"status": "paid"},
        {"currency": "USD"},
        {"confirmation_key": ""},
    ):
        assert owner.post(BASE, json=SELECTION | fields, headers=HEADERS).status_code == 400
    for fields in ({"version": 1}, {"offer_id": "different"}):
        assert owner.post(BASE, json=SELECTION | fields, headers=HEADERS).status_code == 409
    assert (
        owner.post(BASE, json=SELECTION | {"project_id": "missing"}, headers=HEADERS).status_code
        == 404
    )
    for key in ("live_example", "", "test_", "profile_example"):
        monkeypatch.setenv("MOLLIE_TEST_API_KEY", key)
        assert owner.post(BASE, json=SELECTION, headers=HEADERS).status_code == 503
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "test_example")
    # Keep the session valid past the published offer deadline.
    monkeypatch.setattr(
        "citizienshares.accounts.time.time",
        lambda: int(datetime(2027, 3, 2, tzinfo=UTC).timestamp()),
    )
    current = resident("LaterResident")
    assert current.post(BASE, json=SELECTION, headers=HEADERS).status_code == 409


def test_binds_provider_profile_reference_amount_and_checkout_destination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = resident()
    payment: dict[str, object] = {
        "resource": "payment",
        "id": "tr_Solar2",
        "profileId": "pfl_Hill",
        "mode": "test",
    }
    mismatch: dict[str, object] = {}

    def respond(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            order = json.loads(req.content)
            payment.update(
                amount=order["amount"],
                metadata=order["metadata"],
                status="open",
                _links={"checkout": {"href": CHECKOUT}},
            )
        return httpx.Response(200, json=payment | mismatch)

    setup_provider(monkeypatch, respond)
    for href in (
        "https://lookalike.example/checkout/test",
        "https://www.mollie.com.evil.example/test",
        "http://www.mollie.com/checkout/test",
        "https://www.mollie.com@fake.example/checkout/",
    ):
        mismatch["_links"] = {"checkout": {"href": href}}
        assert owner.post(BASE, json=SELECTION, headers=HEADERS).status_code == 502
    mismatch.clear()
    ref = owner.post(BASE, json=SELECTION, headers=HEADERS).get_json()["checkout"]["reference"]
    path = BASE + "/" + ref
    for changed in (
        {"mode": "live"},
        {"id": "tr_Other"},
        {"profileId": "pfl_Other"},
        {"metadata": {"share_test": "Other"}},
        {"amount": {"currency": "EUR", "value": "0.01"}},
        {"amount": {"currency": "USD", "value": "75.00"}},
        {"status": "invented"},
    ):
        mismatch.update(changed)
        response = owner.get(path)
        assert response.status_code == 502 and "checkout" not in response.get_json()
        mismatch.clear()


def test_ambiguous_attempt_reuses_one_key_and_expires_safely(
    monkeypatch: pytest.MonkeyPatch, store: Path
) -> None:
    owner = resident()
    attempts: list[tuple[str, str]] = []

    def timeout(req: httpx.Request) -> httpx.Response:
        attempts.append((req.headers["Idempotency-Key"], json.loads(req.content)["redirectUrl"]))
        raise httpx.ReadTimeout("mock timeout")

    setup_provider(monkeypatch, timeout)
    for _ in range(2):
        assert owner.post(BASE, json=SELECTION, headers=HEADERS).status_code == 502
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    with closing(sqlite3.connect(store)) as db:
        assert db.execute("SELECT COUNT(*) FROM mollie_share_checkouts").fetchone()[0] == 1
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: NOW + 3600)
    assert owner.post(BASE, json=SELECTION, headers=HEADERS).status_code == 409
    assert len(attempts) == 2


def test_hosted_test_prices_each_published_offer_from_its_current_terms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = resident()
    expected: dict[str, str] = {}

    def respond(req: httpx.Request) -> httpx.Response:
        data = json.loads(req.content)
        assert data["amount"] == expected
        return httpx.Response(
            201,
            json={
                "resource": "payment",
                "mode": "test",
                "profileId": "pfl_Merchant",
                "id": "tr_" + data["metadata"]["share_test"][3:],
                "metadata": data["metadata"],
                "amount": data["amount"],
                "status": "open",
                "_links": {"checkout": {"href": CHECKOUT}},
            },
        )

    setup_provider(monkeypatch, respond)
    offers = owner.get("/api/v1/offers").get_json()
    checked = []
    for offer in offers:
        if not mollie_shares.offer_is_open(offer, NOW):
            continue
        units = offer["minimum_units"]
        total = units * offer["unit_price_minor"]
        expected = {"currency": "EUR", "value": f"{total // 100}.{total % 100:02d}"}
        data = {k: offer[k] for k in ("project_id", "offer_id", "version")}
        key = "share-price-check-" + offer["project_id"]
        response = owner.post(
            BASE, headers=HEADERS, json={**data, "confirmation_key": key, "units": units}
        )
        assert response.status_code == 201
        view = response.get_json()["checkout"]
        assert (view["project_id"], view["amount_minor"]) == (offer["project_id"], total)
        checked.append(offer["project_id"])
    assert {"mill-roof", "village-grocery"} <= set(checked)


def test_concurrent_workers_bind_one_provider_payment(
    store: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    owner = resident()
    session = owner.get_cookie(accounts.COOKIE, path=accounts.BASE)
    assert session is not None
    clients = [Client(create_app()) for _ in range(2)]
    for client in clients:
        client.set_cookie(accounts.COOKIE, session.value, path=accounts.BASE)
    simultaneous = Barrier(2, timeout=8)

    def respond(req: httpx.Request) -> httpx.Response:
        data = json.loads(req.content)
        simultaneous.wait()
        return httpx.Response(
            201,
            json={
                "resource": "payment",
                "id": "tr_Same",
                "profileId": "pfl_Merchant",
                "mode": "test",
                "metadata": data["metadata"],
                "amount": data["amount"],
                "status": "open",
                "_links": {"checkout": {"href": CHECKOUT}},
            },
        )

    setup_provider(monkeypatch, respond)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda c: c.post(BASE, json=SELECTION, headers=HEADERS), clients))
    assert [r.status_code for r in responses] == [201, 201]
    assert responses[0].get_json() == responses[1].get_json()
    with closing(sqlite3.connect(store)) as db:
        assert db.execute("SELECT payment_id FROM mollie_share_checkouts").fetchall() == [
            ("tr_Same",)
        ]


def test_share_checkout_recognizes_only_the_exact_disabled_methods_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = resident()
    detail = (
        "No payment methods are enabled for this profile. Enable one in your profile settings page."
    )
    status = 422
    provider_body: object = {"detail": detail, "extra": "private-provider-context"}

    def respond(request: httpx.Request) -> httpx.Response:
        if isinstance(provider_body, bytes):
            return httpx.Response(status, content=provider_body)
        return httpx.Response(status, json=provider_body)

    setup_provider(monkeypatch, respond)

    def checkout() -> tuple[int, dict[str, str]]:
        response = client.post(BASE, json=SELECTION, headers=HEADERS)
        assert response.cache_control.no_store
        assert b"private-provider-context" not in response.data
        assert b"test_example" not in response.data
        body: dict[str, str] = response.get_json()
        return response.status_code, body

    http_status, rejected = checkout()
    assert http_status == 503 and rejected["code"] == "no_payment_methods_enabled"
    assert "enable a payment method in Mollie's profile settings" in rejected["error"]
    status = 401
    http_status, generic = checkout()
    assert http_status == 502 and "code" not in generic and generic["error"] != rejected["error"]
    status = 422
    unexpected_bodies: tuple[object, ...] = (
        {"detail": detail + " private-provider-context"},
        {"error": detail},
        [],
        b"bad json",
    )
    for unexpected in unexpected_bodies:
        provider_body = unexpected
        assert checkout() == (502, generic)

    # Refreshing an existing payment, including through a retried POST, must retain its key.
    with accounts.account_database() as db:
        reference = db.execute("SELECT reference FROM mollie_share_checkouts").fetchone()[0]
        db.execute("UPDATE mollie_share_checkouts SET payment_id='tr_Existing',profile='pfl_Demo'")
    provider_body = {"detail": detail}
    assert checkout() == (503, {"error": rejected["error"]})
    refreshed = client.get(BASE + "/" + reference)
    assert refreshed.status_code == 503 and refreshed.get_json() == {"error": rejected["error"]}

import json
from pathlib import Path

import httpx
import pytest
from werkzeug.test import Client

from citizienshares import charity, donations, map_server
from citizienshares.accounts import account_database

TEST_LINK = "https://payment-links.mollie.com/payment/example"
TEST_CHECKOUT = "https://www.mollie.com/checkout/select-method/example"
NO_METHODS = (
    "No payment methods are enabled for this profile. Enable one in your profile settings page."
)


def app_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Client:
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    return Client(map_server.create_app())


def mock_mollie(monkeypatch: pytest.MonkeyPatch, *responses: httpx.Response) -> list[httpx.Request]:
    requests: list[httpx.Request] = []

    def handle(transport: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        response = responses[len(requests)]
        requests.append(request)
        return response

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "test_example")
    return requests


def test_missing_link_methods_open_the_same_test_donation_in_standard_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    amount = {"currency": "EUR", "value": "5.00"}
    requests = mock_mollie(
        monkeypatch,
        httpx.Response(422, json={"detail": NO_METHODS}),
        httpx.Response(
            201,
            json={
                "mode": "test",
                "amount": amount,
                "_links": {"checkout": {"href": TEST_CHECKOUT}},
            },
        ),
    )
    response = app_client(tmp_path, monkeypatch).post(
        donations.CHECKOUT_PATH,
        headers={"X-CSRF-Protection": "1", "Host": "untrusted.example"},
    )

    assert response.status_code == 201
    assert response.json == {"mode": "test", "checkout_url": TEST_CHECKOUT}
    assert [(r.method, str(r.url)) for r in requests] == [
        ("POST", "https://api.mollie.com/v2/payment-links"),
        ("POST", "https://api.mollie.com/v2/payments"),
    ]
    assert requests[1].headers["Authorization"] == "Bearer test_example"
    assert json.loads(requests[1].content) == {
        "description": "Village hall roof repair (test donation)",
        "amount": amount,
        "redirectUrl": "https://citizenshares-production.up.railway.app/donate",
    }


@pytest.mark.parametrize("detail", [NO_METHODS, "No suitable payment methods found."])
def test_missing_methods_on_both_endpoints_report_the_profile_blocker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, detail: str
) -> None:
    requests = mock_mollie(
        monkeypatch,
        httpx.Response(422, json={"detail": NO_METHODS}),
        httpx.Response(422, json={"detail": detail}),
    )
    response = app_client(tmp_path, monkeypatch).post(
        donations.CHECKOUT_PATH, headers={"X-CSRF-Protection": "1"}
    )
    assert response.status_code == 503
    assert response.json == {
        "error": "Mollie has no payment method available for this €5 test donation."
    }
    assert len(requests) == 2


@pytest.mark.parametrize(
    ("status", "detail"), [(422, "Invalid amount."), (503, NO_METHODS), (401, "Unauthorized.")]
)
def test_other_link_errors_do_not_create_another_payment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int, detail: str
) -> None:
    requests = mock_mollie(monkeypatch, httpx.Response(status, json={"detail": detail}))
    response = app_client(tmp_path, monkeypatch).post(
        donations.CHECKOUT_PATH, headers={"X-CSRF-Protection": "1"}
    )
    assert response.status_code == 502
    assert len(requests) == 1


@pytest.mark.parametrize(
    ("mode", "amount", "checkout"),
    [
        ("live", "5.00", TEST_CHECKOUT),
        ("test", "50.00", TEST_CHECKOUT),
        ("test", "5.00", "https://www.mollie.com.example/checkout/test"),
        ("test", "5.00", "https://www.mollie.com/outside-checkout"),
        ("test", "5.00", "http://www.mollie.com/checkout/test"),
    ],
)
def test_unsafe_standard_checkout_is_never_returned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, amount: str, checkout: str
) -> None:
    mock_mollie(
        monkeypatch,
        httpx.Response(422, json={"detail": NO_METHODS}),
        httpx.Response(
            201,
            json={
                "mode": mode,
                "amount": {"currency": "EUR", "value": amount},
                "_links": {"checkout": {"href": checkout}},
            },
        ),
    )
    response = app_client(tmp_path, monkeypatch).post(
        donations.CHECKOUT_PATH, headers={"X-CSRF-Protection": "1"}
    )
    assert response.status_code == 502
    assert b"checkout_url" not in response.data


def test_donation_page_explains_the_test_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = app_client(tmp_path, monkeypatch)

    page = client.get("/donate")

    assert page.status_code == 200
    assert page.cache_control.no_store
    assert b"No real money is collected" in page.data
    assert b"/donate.js" in page.data


@pytest.mark.parametrize("path", ["/donate", "/donate.html"])
def test_donation_page_features_the_named_practice_appeal(
    path: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MOLLIE_TEST_API_KEY", raising=False)
    monkeypatch.delenv("CITIZENSHARES_DISABLE_SAMPLE_APPEALS", raising=False)
    client = app_client(tmp_path, monkeypatch)
    page = client.get(path).get_data(as_text=True)

    assert page.index('id="practice"') < page.index('id="mollie-title"')
    assert "Feldheim Neighbour Aid Association" in page
    appeal = "/projects/mill-roof/appeal"
    assert f'href="{appeal}">Open the €5 practice appeal</a>' in page
    assert client.get(appeal).status_code == 200
    assert "<dd>Village Hall Repair Fund</dd>" in page
    assert 'id="test-donation-form" hidden' in page
    assert 'href="/offers/compare?mollie_test=1"' in page


@pytest.mark.parametrize("setting", ["paused", "inactive", "not_ready"])
def test_practice_link_respects_appeal_availability_independently_of_mollie(
    setting: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "test_example")
    monkeypatch.delenv("CITIZENSHARES_DISABLE_SAMPLE_APPEALS", raising=False)
    client = app_client(tmp_path, monkeypatch)
    if setting == "paused":
        monkeypatch.setenv("CITIZENSHARES_DISABLE_SAMPLE_APPEALS", "1")
    else:
        with account_database() as db:
            if setting == "inactive":
                charity.set_appeal_active(db, {"id": "mill-roof"}, False)
            else:
                charity.set_readiness(db, "mill-roof", {"settlements_enabled": False})

    page = client.get("/donate").text
    assert 'id="practice"' in page
    assert '<p class="donation-lead">The on-site practice appeal is currently unavailable.' in page
    assert 'href="/projects/mill-roof/appeal"' not in page
    assert '<form id="test-donation-form">' in page
    assert "test_example" not in page


def test_donation_page_disables_hosted_checkout_for_a_non_test_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "live_example")
    client = app_client(tmp_path, monkeypatch)
    page = client.get("/donate").text

    assert (
        '<p class="donation-notice">Hosted Mollie test checkout is currently unavailable.' in page
    )
    assert '<form id="test-donation-form" hidden>' in page
    assert "live_example" not in page


def test_web_checkout_creates_a_fixed_test_link_and_returns_it_safely(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "test_example")
    client = app_client(tmp_path, monkeypatch)
    calls: list[str] = []

    def create_link(http_client: httpx.Client, api_key: str) -> str:
        calls.append(api_key)
        return TEST_LINK

    monkeypatch.setattr(donations, "create_test_link", create_link)
    response = client.post(donations.CHECKOUT_PATH, headers={"X-CSRF-Protection": "1"})

    assert response.status_code == 201
    assert response.json == {"mode": "test", "checkout_url": TEST_LINK}
    assert response.headers["Cache-Control"] == "no-store"
    assert calls == ["test_example"]


def test_checkout_requires_csrf_header_without_calling_mollie(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "test_example")
    client = app_client(tmp_path, monkeypatch)

    def unexpected_call(*args: object) -> str:
        raise AssertionError("Mollie must not be called without the CSRF header")

    monkeypatch.setattr(donations, "create_test_link", unexpected_call)
    response = client.post(donations.CHECKOUT_PATH)

    assert response.status_code == 403


def test_checkout_stays_unavailable_without_server_test_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MOLLIE_TEST_API_KEY", raising=False)
    client = app_client(tmp_path, monkeypatch)
    response = client.post(donations.CHECKOUT_PATH, headers={"X-CSRF-Protection": "1"})

    assert response.status_code == 503
    assert b"Mollie test checkout is not configured yet" in response.data
    assert b"MOLLIE_TEST_API_KEY" not in response.data


def test_checkout_route_rejects_get(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = app_client(tmp_path, monkeypatch)
    response = client.get(donations.CHECKOUT_PATH)

    assert response.status_code == 405
    assert response.headers["Allow"] == "POST"

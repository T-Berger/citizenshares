from pathlib import Path

import httpx
import pytest
from werkzeug.test import Client

from citizienshares import donations, map_server

TEST_LINK = "https://payment-links.mollie.com/payment/example"


def app_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Client:
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    return Client(map_server.create_app())


def test_donation_page_explains_the_test_mode_and_displayed_share_minimum(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = app_client(tmp_path, monkeypatch)

    page = client.get("/donate")

    assert page.status_code == 200
    assert b"No real money is collected" in page.data
    assert b"minimum amounts for fictional practice share subscriptions" in page.data
    assert b"/donate.js" in page.data


@pytest.mark.parametrize("path", ["/donate", "/donate.html"])
def test_donation_page_links_only_to_published_practice_appeal(
    path: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MOLLIE_TEST_API_KEY", raising=False)
    monkeypatch.delenv("CITIZENSHARES_DISABLE_SAMPLE_APPEALS", raising=False)
    client = app_client(tmp_path, monkeypatch)
    appeal = "/projects/mill-roof/appeal"
    page = client.get(path).get_data(as_text=True)

    assert f'href="{appeal}">Try the €5 practice checkout</a>' in page
    assert "Feldheim Neighbour Aid Association (fictional)" in page
    assert "Fictional Village Hall Repair Fund" in page
    assert b"Start practice checkout" in client.get(appeal).data

    monkeypatch.setenv("CITIZENSHARES_DISABLE_SAMPLE_APPEALS", "1")
    page = client.get(path).get_data(as_text=True)

    assert appeal not in page
    assert "Feldheim Neighbour Aid Association" not in page
    assert 'id="test-donation-form"' in page
    assert client.get(appeal).status_code == 404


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
    assert b"MOLLIE_TEST_API_KEY" in response.data


def test_checkout_route_rejects_get(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = app_client(tmp_path, monkeypatch)
    response = client.get(donations.CHECKOUT_PATH)

    assert response.status_code == 405
    assert response.headers["Allow"] == "POST"

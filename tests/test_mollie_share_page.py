import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from werkzeug.test import Client

from citizienshares import mollie_share_page, mollie_shares
from citizienshares.accounts import account_database
from citizienshares.map_server import create_app

SOLAR = "/projects/mill-roof/offer"
TEST_PAGE = SOLAR + "?mollie_test=1"


def test_hosted_share_checkout_requires_opt_in_and_current_open_terms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.setattr(mollie_shares, "offer_is_open", lambda offer, now=None: True)
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "live_invalid")
    client = Client(create_app())
    assert "Hosted test checkout is unavailable" in client.get(TEST_PAGE).text
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "test_ExampleOnly")
    assert "/mollie-share.js" not in client.get(SOLAR).text
    active = client.get(TEST_PAGE)
    assert active.status_code == 200 and active.cache_control.no_store
    assert 'data-available="true"' in active.text and 'data-price="2500"' in active.text
    assert 'href="/offers/compare?mollie_test=1"' in active.text
    assert 'data-price="2000"' in client.get("/projects/heat-loop/offer?mollie_test=1").text
    assert "The selected terms have changed" in client.get(TEST_PAGE + "&version=2").text
    assert (
        "no published offer eligible"
        in client.get("/projects/cloughjordan-community-farm/offer?mollie_test=1").text
    )
    with account_database() as db:
        db.execute("INSERT INTO practice_closings VALUES ('mill-roof', 3, '{}')")
    assert "already closed" in client.get(TEST_PAGE).text
    ref = "MS-" + "1" * 32
    returned = client.get(SOLAR + "?mollie_share=" + ref + "&status=paid")
    assert f'data-reference="{ref}"' in returned.text and 'data-available="false"' in returned.text
    assert "paid" not in returned.text.lower()
    assert "reference is invalid" in client.get(SOLAR + "?mollie_share=bogus").text


def test_project_pages_link_only_to_their_current_eligible_offer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    residents = tmp_path / "residents"
    catalog = tmp_path / "catalog.sqlite3"
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(residents))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(catalog))
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "test_ExampleOnly")
    monkeypatch.setattr(mollie_shares, "offer_is_open", lambda offer, now=None: True)

    def unexpected_request(*args: object, **kwargs: object) -> None:
        pytest.fail("Reading a public project must not contact a payment provider")

    monkeypatch.setattr("httpx.Client.send", unexpected_request)
    client = Client(create_app())
    for project, version, price in (("heat-loop", 2, "€20.00"), ("mill-roof", 3, "€25.00")):
        page = client.get(f"/projects/{project}")
        assert page.status_code == 200 and page.cache_control.no_store
        assert f'href="/projects/{project}/offer?mollie_test=1&amp;version={version}"' in page.text
        assert (
            f'href="/projects/{project}/offer?version={version}">Read the share offer' in page.text
        )
        assert 'aria-describedby="project-share-price">Buy test shares' in page.text
        assert (
            f"Practice offer · <strong>{price}</strong> per share · Minimum 1 share ({price})"
            in page.text
        )
        assert "test_ExampleOnly" not in page.text

    # An organizer's other eligible terms should be displayed with their own minimum.
    with closing(sqlite3.connect(catalog)) as db:
        db.execute("""UPDATE offer_versions SET record=json_set(record, '$.minimum_units', 3)
                      WHERE project_id='heat-loop' AND version=2""")
        db.commit()
    assert "Minimum 3 shares (€60.00)" in client.get("/projects/heat-loop").text
    for project in client.get("/projects.json").get_json():
        if "offer_version" not in project:
            page = client.get("/projects/" + project["id"])
            assert 'id="project-share-price"' not in page.text
            assert 'id="share-offer"' not in page.text and 'id="buy-test-shares"' not in page.text
    assert not residents.exists()
    assert "mollie_test" not in client.get("/api/v1/projects/heat-loop").text

    with account_database() as db:
        db.execute("INSERT INTO practice_closings VALUES ('heat-loop', 2, '{}')")
    closed = client.get("/projects/heat-loop")
    assert "Buy test shares" not in closed.text
    assert "<strong>€20.00</strong> per share · Minimum 3 shares (€60.00)" in closed.text
    assert "Buy test shares" in client.get("/projects/mill-roof").text
    assert "already closed" in client.get("/projects/heat-loop/offer?mollie_test=1").text
    with account_database() as db:
        assert db.execute("SELECT COUNT(*) FROM mollie_share_checkouts").fetchone()[0] == 0


def test_unavailable_checkout_leaves_project_public(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "catalog.sqlite3"))
    monkeypatch.setattr(mollie_shares, "offer_is_open", lambda offer, now=None: True)
    client = Client(create_app())
    for key in ("", "live_ExampleOnly"):
        monkeypatch.setenv("MOLLIE_TEST_API_KEY", key)
        page = client.get("/projects/heat-loop")
        assert page.status_code == 200 and "Buy test shares" not in page.text
        assert "<strong>€20.00</strong> per share · Minimum 1 share (€20.00)" in page.text
        assert 'href="/projects/heat-loop/offer?version=2">Read the share offer' in page.text
    monkeypatch.setenv("MOLLIE_TEST_API_KEY", "test_ExampleOnly")

    def unavailable(project: str, version: int) -> bool:
        raise sqlite3.OperationalError("test database unavailable")

    monkeypatch.setattr(mollie_share_page, "_closing_record_exists", unavailable)
    page = client.get("/projects/heat-loop")
    assert page.status_code == 200 and "Buy test shares" not in page.text
    checkout = client.get("/projects/heat-loop/offer?mollie_test=1")
    assert 'data-available="false"' in checkout.text and "temporarily unavailable" in checkout.text
    monkeypatch.setattr(mollie_shares, "offer_is_open", lambda offer, now=None: False)
    expired = client.get("/projects/heat-loop")
    assert "Buy test shares" not in expired.text
    assert "<strong>€20.00</strong> per share · Minimum 1 share (€20.00)" in expired.text
    assert (
        "outside its subscription period"
        in client.get("/projects/heat-loop/offer?mollie_test=1").text
    )

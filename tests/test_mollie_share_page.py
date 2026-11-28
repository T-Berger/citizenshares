from pathlib import Path

import pytest
from werkzeug.test import Client

from citizienshares import mollie_shares
from citizienshares.accounts import account_database
from citizienshares.map_server import create_app

SOLAR = "/projects/mill-roof/offer"
TEST_PAGE = SOLAR + "?mollie_test=1"


def test_hosted_share_checkout_requires_opt_in_and_current_open_terms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.setattr(mollie_shares, "offer_is_open", lambda offer: True)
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

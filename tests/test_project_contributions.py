from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from test_project_demand import HEADERS, publish, resident
from werkzeug.test import Client
from werkzeug.wrappers import Response

from citizienshares.accounts import BASE
from citizienshares.map_server import create_app

CHAIRS = {"kind": "equipment", "title": "Chairs for the trial", "unit": "chairs", "target": "20"}


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Client, str]:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "catalog.sqlite3"))
    organizer = resident("CafeHost")
    project_id = publish(organizer, "Square café trial")
    return organizer, f"{BASE}/projects/{project_id}/contributions"


def totals(response: Response, request_id: str) -> tuple[str, str, str, str]:
    assert response.status_code == 200, response.get_data(as_text=True)
    request = next(item for item in response.get_json()["requests"] if item["id"] == request_id)
    return request["pledged"], request["received"], request["pending"], request["uncovered"]


def test_chair_pledges_partial_delivery_and_withdrawal(project: tuple[Client, str]) -> None:
    owner, url = project
    lender, neighbor, guest = resident("ChairLender"), resident("CafeHelper"), Client(create_app())
    request_id = str(uuid4())
    chairs = {**CHAIRS, "request_id": request_id}
    for _ in range(2):
        listing = owner.post(url, json=chairs, headers=HEADERS)
        assert totals(listing, request_id) == ("0", "0", "0", "20")
        assert len(listing.get_json()["requests"]) == 1
    assert owner.post(url, json=chairs | {"target": "25"}, headers=HEADERS).status_code == 409
    pledge = f"{url}/{request_id}/pledge"
    received = f"{url}/{request_id}/received/ChairLender"
    offer = {"quantity": "12", "revision": 0}
    delivery = {"quantity": "5", "revision": 1}
    for _ in range(2):
        result = lender.put(pledge, json=offer, headers=HEADERS)
        assert totals(result, request_id) == ("12", "0", "12", "8")
        assert result.get_json()["requests"][0]["my_pledge"] == {
            "pledged": "12",
            "received": "0",
            "revision": 1,
        }
    assert lender.put(received, json=delivery, headers=HEADERS).status_code == 403
    for _ in range(2):
        result = owner.put(received, json=delivery, headers=HEADERS)
        assert totals(result, request_id) == ("12", "5", "7", "8")
        assert result.get_json()["requests"][0]["pledges"] == [
            {"username": "ChairLender", "pledged": "12", "received": "5", "revision": 2}
        ]
    for viewer in (lender, neighbor, guest):
        visible = viewer.get(url)
        assert visible.cache_control.no_store
        assert totals(visible, request_id) == ("12", "5", "7", "8")
        item = visible.get_json()["requests"][0]
        assert "pledges" not in item
        if viewer is guest:
            assert "my_pledge" not in item
        if viewer is not lender:
            assert "ChairLender" not in visible.get_data(as_text=True)
    assert neighbor.get(url).get_json()["requests"][0]["my_pledge"] == {
        "pledged": "0",
        "received": "0",
        "revision": 0,
    }

    # An earlier page must not undo an accepted delivery or overwrite a newer pledge.
    assert (
        lender.put(pledge, json={"quantity": "10", "revision": 1}, headers=HEADERS).status_code
        == 409
    )
    for invalid in ("4", "13"):
        assert (
            owner.put(
                received, json={"quantity": invalid, "revision": 2}, headers=HEADERS
            ).status_code
            == 409
        )
    assert (
        lender.put(pledge, json={"quantity": "4", "revision": 2}, headers=HEADERS).status_code
        == 409
    )
    revised = lender.put(pledge, json={"quantity": "9", "revision": 2}, headers=HEADERS)
    assert totals(revised, request_id) == ("9", "5", "4", "11")
    assert lender.put(pledge, json=offer, headers=HEADERS).status_code == 409
    withdrawal = {"quantity": "5", "revision": 3}
    for _ in range(2):
        assert totals(lender.put(pledge, json=withdrawal, headers=HEADERS), request_id) == (
            "5",
            "5",
            "0",
            "15",
        )
    assert totals(Client(create_app()).get(url), request_id) == ("5", "5", "0", "15")


def test_fractional_contributions_keep_their_units_and_revisions(
    project: tuple[Client, str],
) -> None:
    owner, url = project
    helper = resident("TrialHelper")
    hours, flour = str(uuid4()), str(uuid4())
    for request_id, kind, title, unit, target in (
        (hours, "time", "Baking lessons", "hours", "2.50"),
        (flour, "materials", "Flour for the café", "kg", "1.30"),
    ):
        payload = {
            "request_id": request_id,
            "kind": kind,
            "title": title,
            "unit": unit,
            "target": target,
        }
        assert owner.post(url, json=payload, headers=HEADERS).status_code == 200
    hours_url = f"{url}/{hours}/pledge"
    flour_url = f"{url}/{flour}/pledge"
    for amount in ("0.001", "-1", "1e0", True):
        assert (
            helper.put(
                hours_url, json={"quantity": amount, "revision": 0}, headers=HEADERS
            ).status_code
            == 400
        )
    assert (
        helper.put(hours_url, json={"quantity": "1", "revision": 2}, headers=HEADERS).status_code
        == 409
    )
    assert totals(
        helper.put(hours_url, json={"quantity": "1.25", "revision": 0}, headers=HEADERS), hours
    ) == ("1.25", "0", "1.25", "1.25")
    assert totals(
        helper.put(flour_url, json={"quantity": "0.30", "revision": 0}, headers=HEADERS), flour
    ) == ("0.3", "0", "0.3", "1")
    arrived = owner.put(
        f"{url}/{flour}/received/TrialHelper",
        json={"quantity": "0.10", "revision": 1},
        headers=HEADERS,
    )
    assert totals(arrived, flour) == ("0.3", "0.1", "0.2", "1")
    assert totals(arrived, hours) == ("1.25", "0", "1.25", "1.25")
    withdraw = {"quantity": "0", "revision": 1}
    assert totals(helper.put(hours_url, json=withdraw, headers=HEADERS), hours) == (
        "0",
        "0",
        "0",
        "2.5",
    )
    assert (
        helper.put(hours_url, json={"quantity": "1", "revision": 0}, headers=HEADERS).status_code
        == 409
    )


def test_contributions_require_resident_project_and_scoped_permissions(
    project: tuple[Client, str],
) -> None:
    owner, url = project
    other, guest = resident("OtherOrganizer"), Client(create_app())
    other_url = f"{BASE}/projects/{publish(other, 'Fictional café annex')}/contributions"
    request_id = str(uuid4())
    chairs = {**CHAIRS, "request_id": request_id}
    assert guest.get(f"{BASE}/projects/mill-roof/contributions").status_code == 404
    assert guest.post(url, json=chairs, headers=HEADERS).status_code == 401
    assert other.post(url, json=chairs, headers=HEADERS).status_code == 403
    assert owner.post(url, json=chairs).status_code == 403
    for changes in ({"kind": "gift"}, {"target": "0"}, {"unit": "  "}, {"request_id": "chair"}):
        assert owner.post(url, json=chairs | changes, headers=HEADERS).status_code == 400
    assert owner.post(url, json=chairs, headers=HEADERS).status_code == 200
    offer = {"quantity": "1", "revision": 0}
    pledge = f"{url}/{request_id}/pledge"
    assert guest.put(pledge, json=offer, headers=HEADERS).status_code == 401
    assert (
        other.put(
            pledge, json=offer, headers=HEADERS | {"Origin": "https://elsewhere.example"}
        ).status_code
        == 403
    )
    assert (
        other.put(pledge, json=offer | {"username": "CafeHost"}, headers=HEADERS).status_code == 400
    )
    assert (
        other.put(f"{other_url}/{request_id}/pledge", json=offer, headers=HEADERS).status_code
        == 404
    )
    assert (
        other.put(
            f"{other_url}/{request_id}/received/CafeHost", json=offer, headers=HEADERS
        ).status_code
        == 404
    )
    assert other.get(other_url).get_json()["requests"] == []
    assert totals(guest.get(url), request_id) == ("0", "0", "0", "20")


def test_competing_pledges_cannot_overfill_the_request(project: tuple[Client, str]) -> None:
    owner, url = project
    request_id = str(uuid4())
    assert (
        owner.post(url, json=CHAIRS | {"request_id": request_id}, headers=HEADERS).status_code
        == 200
    )
    neighbors = [resident("ChairNeighborA"), resident("ChairNeighborB")]
    start = Barrier(2)

    def pledge(client: Client) -> int:
        start.wait(timeout=10)
        result = client.put(
            f"{url}/{request_id}/pledge", json={"quantity": "12", "revision": 0}, headers=HEADERS
        )
        return result.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(pledge, neighbors)) == [200, 409]
    assert totals(owner.get(url), request_id) == ("12", "0", "12", "8")

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
from threading import Barrier

import pytest
from test_project_demand import HEADERS, START, publish, resident
from werkzeug.test import Client
from werkzeug.wrappers import Response

from citizienshares.accounts import BASE, COOKIE
from citizienshares.map_server import create_app

TRIAL = {
    "expected_turnout": 20,
    "actual_turnout": 17,
    "budget_minor": 10000,
    "actual_cost_minor": 10001,
    "next_steps": "  Open again with a smaller breakfast menu.  ",
    "revision": 0,
}


@pytest.fixture
def cafe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Client, str]:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "catalog.sqlite3"))
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: START)
    owner = resident("CafeHost")
    return owner, f"{BASE}/projects/{publish(owner, 'Alder Hollow café')}/trial-report"


def report(response: Response) -> dict[str, object]:
    assert response.status_code == 200, response.get_data(as_text=True)
    result: dict[str, object] = response.get_json()["report"]
    return result


def test_owner_publishes_and_corrects_one_report_visible_to_neighbors(
    cafe: tuple[Client, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, url = cafe
    neighbor, guest = resident("CafeNeighbor"), Client(create_app())
    other = f"{BASE}/projects/{publish(neighbor, 'Baker street kitchen')}/trial-report"
    assert guest.get(url).get_json() == {"report": None, "can_manage": False, "viewer": None}
    assert owner.get(url).get_json() == {"report": None, "can_manage": True, "viewer": "CafeHost"}
    first = report(owner.put(url, json=TRIAL, headers=HEADERS))
    assert first == {
        **TRIAL,
        "next_steps": "Open again with a smaller breakfast menu.",
        "revision": 1,
        "currency": "EUR",
        "turnout_variance": -3,
        "cost_variance_minor": 1,
        "published_at": first["published_at"],
        "updated_at": first["published_at"],
    }
    assert datetime.fromisoformat(str(first["published_at"])).timestamp() == START
    for reader in (guest, neighbor):
        response = reader.get(url)
        assert response.cache_control.no_store and response.get_json()["can_manage"] is False
        assert report(response) == first
        assert reader.head(url).status_code == 200
    assert neighbor.get(other).get_json()["report"] is None
    assert neighbor.put(url, json=TRIAL | {"revision": 1}, headers=HEADERS).status_code == 403

    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: START + 300)
    assert report(owner.put(url, json=TRIAL, headers=HEADERS)) == first
    correction = TRIAL | {"actual_turnout": 22, "actual_cost_minor": 9999, "revision": 1}
    second = report(owner.put(url, json=correction, headers=HEADERS))
    assert (second["turnout_variance"], second["cost_variance_minor"]) == (2, -1)
    assert second["actual_cost_minor"] == 9999 and second["revision"] == 2
    assert second["published_at"] == first["published_at"]
    assert datetime.fromisoformat(str(second["updated_at"])).timestamp() == START + 300
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: START + 600)
    assert report(owner.put(url, json=correction, headers=HEADERS)) == second
    assert owner.put(url, json=TRIAL, headers=HEADERS).status_code == 409
    assert owner.put(url, json=correction | {"revision": 3}, headers=HEADERS).status_code == 409
    assert report(Client(create_app()).get(url)) == second
    assert owner.put(other, json=correction, headers=HEADERS).status_code == 403
    assert guest.get(other).get_json()["report"] is None


def test_report_bounds_and_exact_zero_comparisons(cafe: tuple[Client, str]) -> None:
    owner, url = cafe
    guest, neighbor = Client(create_app()), resident("OtherCafeHost")
    assert guest.get(f"{BASE}/projects/mill-roof/trial-report").status_code == 404
    assert guest.get(f"{BASE}/projects/missing/trial-report").status_code == 404
    assert guest.put(url, json=TRIAL, headers=HEADERS).status_code == 401
    assert neighbor.put(url, json=TRIAL, headers=HEADERS).status_code == 403
    assert owner.put(url, json=TRIAL).status_code == 403
    assert (
        owner.put(
            url, json=TRIAL, headers=HEADERS | {"Origin": "https://elsewhere.example"}
        ).status_code
        == 403
    )
    assert (
        owner.put(url, json=TRIAL, headers=HEADERS | {"X-Draft-Owner": "OtherCafeHost"}).status_code
        == 409
    )
    for changes in (
        {"expected_turnout": -1},
        {"actual_turnout": True},
        {"budget_minor": 0.01},
        {"actual_cost_minor": "100"},
        {"actual_cost_minor": 2**53},
        {"next_steps": "  "},
        {"next_steps": "x" * 1501},
        {"revision": False},
        {"revision": -1},
        {"currency": "USD"},
    ):
        assert owner.put(url, json=TRIAL | changes, headers=HEADERS).status_code == 400
    assert owner.put(url, json={"next_steps": "Open again."}, headers=HEADERS).status_code == 400
    assert owner.put(url, json=TRIAL | {"revision": 1}, headers=HEADERS).status_code == 409
    assert guest.get(url).get_json()["report"] is None
    zero = TRIAL | {
        "expected_turnout": 0,
        "actual_turnout": 0,
        "budget_minor": 0,
        "actual_cost_minor": 0,
    }
    empty_trial = report(owner.put(url, json=zero, headers=HEADERS))
    assert empty_trial["turnout_variance"] == 0 and empty_trial["cost_variance_minor"] == 0
    # Two adjacent large cent amounts still differ by precisely a cent.
    maximum = 2**53 - 1
    last_cent = zero | {"budget_minor": maximum, "actual_cost_minor": maximum - 1, "revision": 1}
    exact = report(owner.put(url, json=last_cent, headers=HEADERS))
    assert exact["cost_variance_minor"] == -1 and exact["budget_minor"] == maximum


def test_conflicting_simultaneous_edits_preserve_the_winning_report(
    cafe: tuple[Client, str],
) -> None:
    owner, url = cafe
    assert report(owner.put(url, json=TRIAL, headers=HEADERS))["revision"] == 1
    cookie = owner.get_cookie(COOKIE, path=BASE)
    assert cookie is not None
    start = Barrier(2)

    def correct(next_steps: str) -> tuple[int, str]:
        client = Client(create_app())
        client.set_cookie(COOKIE, cookie.value, path=BASE)
        start.wait(timeout=10)
        result = client.put(
            url, headers=HEADERS, json=TRIAL | {"revision": 1, "next_steps": next_steps}
        )
        return result.status_code, next_steps

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = dict(pool.map(correct, ["Try lunch on Friday.", "Try brunch on Sunday."]))
    assert outcomes.keys() == {200, 409}
    saved = report(owner.get(url))
    assert saved["next_steps"] == outcomes[200] and saved["revision"] == 2


@pytest.mark.parametrize("previous_version", [11, 12])
def test_upgrade_from_either_branch_preserves_existing_data(
    cafe: tuple[Client, str], tmp_path: Path, previous_version: int
) -> None:
    owner, url = cafe
    guest = Client(create_app())
    appeal = "/api/v1/projects/mill-roof/appeal"
    key = {"key": "fictional-upgrade-rehearsal-receipt-001"}
    assert guest.post(appeal + "/checkout", json=key, headers=HEADERS).status_code == 200
    paid = guest.post(appeal + "/pay", json=key, headers=HEADERS).get_json()["gift"]
    assert paid["status"] == "paid"
    previous_report = None
    missing_tables: tuple[str, ...]
    if previous_version == 11:
        missing_tables = (
            "project_trial_reports",
            "contribution_pledges",
            "contribution_requests",
            "demand_interests",
            "demand_checks",
        )
    else:
        previous_report = report(owner.put(url, json=TRIAL, headers=HEADERS))
        missing_tables = ("mollie_share_checkouts", "practice_public_investors")
    path = tmp_path / "accounts.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        for table in missing_tables:
            db.execute(f"DROP TABLE {table}")
        db.execute(f"PRAGMA user_version = {previous_version}")

    assert guest.get(url).get_json()["report"] == previous_report
    assert owner.get(url).get_json()["can_manage"] is True
    assert report(owner.put(url, json=TRIAL, headers=HEADERS))["revision"] == 1
    assert guest.post(appeal + "/receipt", json=key, headers=HEADERS).get_json()["gift"] == paid
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (13,)
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        assert tables.issuperset(missing_tables)

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from werkzeug.test import Client

from citizienshares import practice_closing, practice_payments
from citizienshares.accounts import BASE, account_database
from citizienshares.map_server import PACKAGE, create_app
from citizienshares.offer_repository import OfferRepository

HEADERS = {"X-CSRF-Protection": "1", "Origin": "http://localhost"}
SETTINGS = BASE + "/investor-visibility"


@pytest.mark.parametrize("decision", ["successful", "unsuccessful"])
def test_current_offer_profiles_require_valid_participation_and_project_consent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision: str
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CITIZENSHARES_ORGANIZER_PASSWORD", raising=False)
    now = datetime.now(UTC)
    catalog = []
    for project in ("mill-roof", "village-grocery"):
        directory = tmp_path / "offers" / project
        directory.mkdir(parents=True)
        template = json.loads((PACKAGE / "offers" / project / "1.json").read_text())
        for version in (1, 2):
            terms = template | {
                "version": version,
                "published_on": (now.date() - timedelta(days=2)).isoformat(),
                "closes_on": now.date().isoformat(),
                "minimum_raise_minor": template["unit_price_minor"],
                "minimum_units": 1,
            }
            (directory / f"{version}.json").write_text(json.dumps(terms))
        catalog.append({"id": project, "offer_version": 2})
    listings = tmp_path / "projects.json"
    listings.write_text(json.dumps(catalog))
    repo = OfferRepository(tmp_path / "offers.db", listings, tmp_path / "offers")
    app = create_app(repository=repo)
    guest, alder, birch, cedar = (Client(app) for _ in range(4))
    for client, name in ((alder, "Alder"), (birch, "Birch"), (cedar, "Cedar")):
        assert (
            client.post(
                BASE + "/register",
                json={"username": name, "password": "fictional village passphrase"},
                headers=HEADERS,
            ).status_code
            == 201
        )

    def confirm(client: Client, project: str = "mill-roof", version: int = 2) -> str:
        terms = repo.offer(project, str(version))
        assert terms
        response = client.post(
            BASE + "/practice-receipts",
            headers=HEADERS,
            json={
                "offer_id": terms["offer_id"],
                "project_id": project,
                "version": version,
                "units": 1,
                "confirmation_key": uuid4().hex,
            },
        )
        assert response.status_code == 201
        return str(response.get_json()["receipt"]["reference"])

    def profiles(project: str = "mill-roof") -> list[dict[str, str]]:
        response = guest.get(f"/api/v1/projects/{project}/reporting")
        assert response.status_code == 200 and response.cache_control.no_store
        return list(response.get_json()["current_offer"]["public_investors"])

    def share(client: Client, public: bool) -> None:
        response = client.put(SETTINGS + "/mill-roof", json={"public": public}, headers=HEADERS)
        assert response.status_code == 200 and response.get_json() == {
            "project_id": "mill-roof",
            "public": public,
        }

    assert guest.get(SETTINGS).status_code == 401
    assert (
        guest.put(SETTINGS + "/mill-roof", json={"public": True}, headers=HEADERS).status_code
        == 401
    )
    assert (
        alder.put(SETTINGS + "/mill-roof", json={"public": True}, headers=HEADERS).status_code
        == 409
    )
    funded = confirm(alder)
    confirm(alder, "village-grocery")
    first, second = confirm(birch), confirm(birch)
    confirm(cedar, version=1)
    outside = confirm(cedar)
    with account_database() as db:
        db.execute(
            "UPDATE practice_receipts SET confirmed_at=? WHERE reference=?",
            ((now + timedelta(days=1)).isoformat(), outside),
        )
        # Existing commitments survive an upgrade but no preferences are created.
        db.execute("DROP TABLE practice_public_investors")
        db.execute("PRAGMA user_version = 9")
    assert profiles() == []
    assert all(p["public"] is False for p in alder.get(SETTINGS).get_json()["projects"])
    assert alder.put(SETTINGS + "/mill-roof", json={"public": True}).status_code == 403
    for data in ({"public": 1}, {"username": "Alder", "public": True}):
        assert alder.put(SETTINGS + "/mill-roof", json=data, headers=HEADERS).status_code == 400
    conflicting = HEADERS | {"X-Draft-Owner": "Birch"}
    assert (
        alder.put(SETTINGS + "/mill-roof", json={"public": True}, headers=conflicting).status_code
        == 409
    )
    share(birch, True)
    share(cedar, True)
    assert profiles() == [{"username": "Birch"}]
    share(alder, True)
    assert profiles() == [{"username": "Alder"}, {"username": "Birch"}]
    assert profiles("village-grocery") == []
    with patch("citizienshares.practice_reporting.datetime", wraps=datetime) as clock:
        clock.now.return_value = now + timedelta(days=1)
        assert profiles() == [{"username": "Alder"}, {"username": "Birch"}]
        clock.now.return_value = now - timedelta(days=3)
        assert profiles() == []
    assert (
        birch.post(
            f"{BASE}/practice-receipts/{first}/withdraw", json={}, headers=HEADERS
        ).status_code
        == 200
    )
    assert profiles() == [{"username": "Alder"}, {"username": "Birch"}]
    assert (
        birch.post(
            f"{BASE}/practice-receipts/{second}/withdraw", json={}, headers=HEADERS
        ).status_code
        == 200
    )
    assert profiles() == [{"username": "Alder"}]
    share(birch, False)
    share(alder, False)
    assert profiles() == []
    share(alder, True)
    confirm(birch)
    share(birch, True)

    with account_database() as db:
        if decision == "successful":
            practice_payments.record_payment(
                db,
                event_id="canopy-payment",
                payment_id="canopy-cleared",
                reference=funded,
                amount_minor=2500,
                currency="EUR",
                kind="cleared",
            )
        result, code = practice_closing.close_offer(
            db,
            repo,
            {"project_id": "mill-roof", "version": 2, "decision": decision},
            int((now + timedelta(days=5)).timestamp()),
        )
        assert code == 201, result
    assert profiles() == ([{"username": "Alder"}] if decision == "successful" else [])
    share(alder, False)
    assert profiles() == []

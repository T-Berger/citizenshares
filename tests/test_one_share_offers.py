import json
from pathlib import Path
from shutil import copytree

import pytest
from werkzeug.test import Client

from citizienshares import map_server
from citizienshares.accounts import BASE
from citizienshares.map_server import MAP_ASSETS, create_app

SAVED_ESTIMATES = BASE + "/practice-investments"
HEADERS = {"X-CSRF-Protection": "1"}


def test_populated_volume_keeps_the_old_purchase_terms_and_saved_estimate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    volume = tmp_path / "volume"
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(volume))
    for name in (
        "CITIZENSHARES_DB_PATH",
        "CITIZENSHARES_DATA_DIR",
        "CITIZENSHARES_ORGANIZER_PASSWORD",
    ):
        monkeypatch.delenv(name, raising=False)
    user = {"username": "FictionalAlder", "password": "a long fictional passphrase"}

    # Seed the same mounted databases that both releases would open on Railway.
    previous_assets = copytree(MAP_ASSETS, tmp_path / "previous_assets")
    catalog = previous_assets / "projects.json"
    projects = json.loads(catalog.read_text())
    for project in projects:
        if project["id"] in ("mill-roof", "village-grocery"):
            project["offer_version"] = 1
    catalog.write_text(json.dumps(projects))
    with monkeypatch.context() as previous:
        previous.setattr(map_server, "MAP_ASSETS", previous_assets)
        old = Client(create_app())
        assert old.post(BASE + "/register", json=user, headers=HEADERS).status_code == 201
        result = old.put(
            SAVED_ESTIMATES + "/mill-roof", json={"version": 1, "units": 4}, headers=HEADERS
        )
        assert result.status_code == 200
        saved = result.get_json()["investments"][0]
        old_terms = {
            key: old.get(f"/api/v1/projects/{key}/offer").get_json()
            for key in ("mill-roof", "village-grocery")
        }
    assert (volume / "citizenshares" / "offers.sqlite3").is_file()
    assert (volume / "citizenshares" / "accounts.sqlite3").is_file()

    current = Client(create_app())
    assert current.post(BASE + "/login", json=user, headers=HEADERS).status_code == 200
    assert current.get(SAVED_ESTIMATES).get_json() == {"investments": [saved]}
    assert (saved["version"], saved["units"], saved["amount_minor"]) == (1, 4, 10_000)
    for project_id, price, version in (("mill-roof", 2500, 3), ("village-grocery", 2000, 2)):
        api = f"/api/v1/projects/{project_id}/offer"
        offer = current.get(api).get_json()
        assert (offer["version"], offer["minimum_units"], offer["unit_price_minor"]) == (
            version,
            1,
            price,
        )
        assert current.get(api + "/versions/1").get_json() == old_terms[project_id]
        provider = f"/projects/{project_id}/offer/provider"
        handoff = {"offer_id": offer["offer_id"], "units": 1}
        assert current.get(provider, query_string=handoff | {"version": 1}).status_code == 400
        quote = current.get(provider, query_string=handoff | {"version": version})
        assert quote.status_code == 200 and f">€{price // 100}.00</output>" in quote.get_data(
            as_text=True
        )
        result = current.put(
            SAVED_ESTIMATES + "/" + project_id,
            json={"version": version, "units": 1},
            headers=HEADERS,
        )
        assert result.status_code == 200
        estimate = next(
            row for row in result.get_json()["investments"] if row["project_id"] == project_id
        )
        assert (estimate["units"], estimate["amount_minor"]) == (1, price)

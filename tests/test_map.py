import json
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

import httpx


def test_catalog_covers_the_directory_categories_and_village_use_cases() -> None:
    assets = files("citizienshares").joinpath("village_map")
    categories = json.loads(assets.joinpath("categories.json").read_text(encoding="utf-8"))
    projects = json.loads(assets.joinpath("projects.json").read_text(encoding="utf-8"))
    by_id = {project["id"]: project for project in projects}

    assert [(category["id"], category["label"]) for category in categories] == [
        ("energy", "Energetic Projects"),
        ("retail", "Retail"),
        ("agriculture", "Farm/Agricultural"),
        ("maritime", "Marine/Maritime"),
        ("logistics", "Logistics"),
        ("parking", "Monetized Parking"),
        ("social-events", "Social/Events"),
    ]
    assert {project["category"] for project in projects} == {
        category["id"] for category in categories
    }
    assert len(by_id) == len(projects)
    for category_id, project_ids in {
        "energy": ("mill-roof", "heat-loop", "home-renovations", "solar-farm"),
        "retail": ("village-grocery", "cafe-bakery", "shop-to-let"),
        "agriculture": ("community-greenhouse", "local-farm"),
        "maritime": ("boat-workshop",),
        "logistics": ("shared-mobility", "village-warehouse"),
        "parking": ("fee-parking",),
        "social-events": ("fieldlink", "shared-workshop", "events-hall"),
    }.items():
        for project_id in project_ids:
            assert by_id[project_id]["category"] == category_id
    assert by_id["home-renovations"]["geometry"]["type"] == "Polygon"


@contextmanager
def local_app(command: str, directory: Path) -> Iterator[httpx.Client]:
    with subprocess.Popen(
        ["citizenshares", command, "--port", "0"],
        cwd=directory,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            assert process.stdout is not None
            address = process.stdout.readline().strip()
            assert urlsplit(address).hostname == "127.0.0.1"
            with httpx.Client(base_url=address, trust_env=False) as client:
                yield client
        finally:
            process.terminate()


def test_map_serves_packaged_assets_from_another_directory(tmp_path: Path) -> None:
    (tmp_path / "private.txt").write_text("outside the map")
    with local_app("map", tmp_path) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert "text/html" in page.headers["content-type"]
        for asset in (
            "map.js",
            "map.css",
            "categories.json",
            "projects.json",
            "vendor/leaflet.js",
            "vendor/leaflet.css",
            "offer.js",
            "offer.css",
        ):
            assert client.get(f"/{asset}").is_success
        assert client.get("/private.txt").status_code == 404
        assert client.get("/sandbox.py").status_code == 404


def test_serve_resolves_each_advertised_offer_and_its_version(tmp_path: Path) -> None:
    with local_app("serve", tmp_path) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        projects = client.get("/projects.json").json()
        published = [project for project in projects if "offer_version" in project]
        assert any(project["id"] == "mill-roof" for project in published)
        for project in published:
            page = f"/projects/{project['id']}/offer"
            assert client.get(page).is_success
            api = "/api/v1" + page
            response = client.get(api)
            assert response.status_code == 200
            offer = response.json()
            assert offer["project_id"] == project["id"]
            assert offer["version"] == project["offer_version"]
            for version in range(1, offer["version"] + 1):
                archived = client.get(f"{api}/versions/{version}")
                assert archived.is_success
                assert archived.json()["version"] == version
                if version == offer["version"]:
                    assert archived.content == response.content
            assert "application/json" in response.headers["content-type"]
            head = client.head(api)
            assert head.status_code == 200
            assert not head.content
            assert head.headers["content-length"] == str(len(response.content))

        solar = client.get("/api/v1/projects/mill-roof/offer/versions/1").json()
        assert solar["currency"] == "EUR"
        assert solar["minimum_units"] == 4
        assert solar["unit_price_minor"] == 2500
        assert (solar["minimum_raise_minor"], solar["target_minor"]) == (6_000_000, 10_000_000)
        assert date.fromisoformat(solar["published_on"]) < date.fromisoformat(solar["closes_on"])
        for path in (
            "/api/v1/projects/heat-loop/offer",
            "/api/v1/projects/unknown/offer",
            "/api/v1/projects/mill-roof/offer/versions/99999",
        ):
            missing = client.get(path)
            assert missing.status_code == 404
            assert missing.json()["error"]

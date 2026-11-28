import json
import subprocess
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


def test_map_serves_packaged_assets_from_another_directory(tmp_path: Path) -> None:
    (tmp_path / "private.txt").write_text("outside the map")
    with subprocess.Popen(
        ["citizenshares", "map", "--port", "0"],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            assert process.stdout is not None
            address = process.stdout.readline().strip()
            assert urlsplit(address).hostname == "127.0.0.1"
            with httpx.Client(base_url=address, trust_env=False) as client:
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
                ):
                    assert client.get(f"/{asset}").is_success
                assert client.get("/private.txt").status_code == 404
                assert client.get("/sandbox.py").status_code == 404
        finally:
            process.terminate()

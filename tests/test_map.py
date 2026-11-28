import json
import subprocess
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

import httpx


def test_catalog_covers_the_village_use_cases_with_stable_ids() -> None:
    catalog = files("citizienshares").joinpath("village_map", "projects.json")
    projects = json.loads(catalog.read_text(encoding="utf-8"))
    by_id = {project["id"]: project for project in projects}

    assert len(by_id) == len(projects)
    assert {
        "mill-roof",
        "heat-loop",
        "fieldlink",
        "village-grocery",
        "cafe-bakery",
        "shared-workshop",
        "shared-mobility",
        "community-greenhouse",
        "home-renovations",
        "local-farm",
    } <= by_id.keys()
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
                    "projects.json",
                    "vendor/leaflet.js",
                    "vendor/leaflet.css",
                ):
                    assert client.get(f"/{asset}").is_success
                assert client.get("/private.txt").status_code == 404
                assert client.get("/sandbox.py").status_code == 404
        finally:
            process.terminate()

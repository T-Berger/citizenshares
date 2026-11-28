import json
import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest
from werkzeug.test import Client

from citizienshares import map_server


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
        ("school", "Schools"),
    ]
    assert {project["category"] for project in projects} == {
        category["id"] for category in categories
    }
    assert len(by_id) == len(projects)
    assert all(project["country"].strip() for project in projects)
    for category_id, project_ids in {
        "energy": ("mill-roof", "heat-loop", "home-renovations", "solar-farm"),
        "retail": ("village-grocery", "cafe-bakery", "shop-to-let"),
        "agriculture": ("community-greenhouse", "local-farm"),
        "maritime": ("boat-workshop",),
        "logistics": ("shared-mobility", "village-warehouse"),
        "parking": ("fee-parking",),
        "social-events": ("fieldlink", "shared-workshop", "events-hall"),
        "school": ("school-library",),
    }.items():
        for project_id in project_ids:
            assert by_id[project_id]["category"] == category_id
            assert by_id[project_id]["village"] == "Feldheim"
            assert by_id[project_id]["region"] == "Brandenburg"
            assert by_id[project_id]["country"] == "Germany"
    assert by_id["home-renovations"]["geometry"]["type"] == "Polygon"
    for project_id, town, region, country in (
        ("harbour-gear-library", "Husum", "Schleswig-Holstein", "Germany"),
        ("market-delivery-rounds", "Lüneburg", "Lower Saxony", "Germany"),
        ("touring-repair-cafe", "Bamberg", "Bavaria", "Germany"),
        ("cloughjordan-community-farm", "Cloughjordan", "County Tipperary", "Ireland"),
        ("orchard-lane-cold-store", "Cloughjordan", "County Tipperary", "Ireland"),
        ("exelby-green-dragon", "Exelby", "North Yorkshire", "United Kingdom"),
        ("lesbury-community-shop", "Lesbury", "Northumberland", "United Kingdom"),
        ("barlissen-village-heat", "Barlissen", "Lower Saxony", "Germany"),
        ("valley-cycle-lockers", "Farchant", "Bavaria", "Germany"),
        ("farchant-village-shop", "Farchant", "Bavaria", "Germany"),
        ("fish-crate-wash", "Concarneau", "Bretagne", "France"),
        ("travelling-fruit-press", "Figeac", "Occitanie", "France"),
        ("salvaged-timber-exchange", "Sélestat", "Grand Est", "France"),
    ):
        project = by_id[project_id]
        place = (project["village"], project["region"], project["country"])
        assert place == (town, region, country)
        assert project["geometry"]["type"] == "Point"


def test_original_documented_projects_show_historical_funding_and_sources(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    client = Client(map_server.create_app())
    catalog = {p["id"]: p for p in client.get("/projects.json").get_json()}
    for project_id, amount in (
        ("cloughjordan-community-farm", "€15,000"),
        ("farchant-village-shop", "€200"),
        ("barlissen-village-heat", "€10,000"),
        ("exelby-green-dragon", "£300,000"),
        ("lesbury-community-shop", "£44,300"),
    ):
        entry = catalog[project_id]
        assert entry["source"] == "public_reference"
        assert amount in entry["detail"]
        note = client.get(f"/api/v1/projects/{project_id}").get_json()["source_note"]
        assert entry["source_note"] == note
        assert amount in note["fact"]
        assert note["additional_title"].strip()
        assert note["additional_url"].startswith("https://")
        assert note["additional_url"] != note["url"]


def test_public_grants_link_to_their_open_records_separately_from_share_capital(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    client = Client(map_server.create_app())
    catalog = {project["id"]: project for project in client.get("/projects.json").get_json()}
    for project_id, amount, publisher, record, license_name, license_url in (
        (
            "cloughjordan-community-farm",
            "€126,040",
            "European Commission, CORDIS",
            "https://cordis.europa.eu/project/id/101157354",
            "European Commission reuse notice",
            "https://data.europa.eu/eli/dec/2011/833/oj",
        ),
        (
            "lesbury-community-shop",
            "£19,365",
            "The Royal Countryside Fund",
            "https://grantnav.threesixtygiving.org/grant/360G-RoyalCountrysideFundPCF-01414",
            "CC BY 4.0",
            "https://creativecommons.org/licenses/by/4.0/",
        ),
    ):
        project = client.get(f"/api/v1/projects/{project_id}").get_json()
        note = project["source_note"]
        grant = note["open_data"]
        assert catalog[project_id]["source_note"] == note
        assert grant["publisher"] == publisher and grant["url"] == record
        assert grant["license"] == license_name and grant["license_url"] == license_url
        assert grant["title"] and amount in grant["fact"]
        assert note["url"] != record
        assert catalog[project_id].get("reported_investment") == project.get("reported_investment")

    assert "reported_investment" not in catalog["cloughjordan-community-farm"]
    shares = catalog["lesbury-community-shop"]["reported_investment"]
    assert (shares["label"], shares["currency"], shares["amount_minor"]) == (
        "Community shares sold",
        "GBP",
        4_430_000,
    )
    lesbury = catalog["lesbury-community-shop"]["source_note"]
    assert "£44,300" in lesbury["fact"]
    assert "£19,365" in lesbury["open_data"]["fact"]


def test_french_proposals_use_town_hall_reference_coordinates() -> None:
    catalog = files("citizienshares").joinpath("village_map/projects.json")
    projects = {p["id"]: p for p in json.loads(catalog.read_text(encoding="utf-8"))}
    # The mairie points in the French administrative geography API, in GeoJSON order.
    for project_id, coordinates in (
        ("fish-crate-wash", [-3.9195, 47.8709]),
        ("travelling-fruit-press", [2.0348, 44.61]),
        ("salvaged-timber-exchange", [7.4541, 48.2592]),
    ):
        project = projects[project_id]
        assert project["location_precision"] == "town"
        assert project["geometry"] == {"type": "Point", "coordinates": coordinates}
        assert "offer_version" not in project


@pytest.mark.parametrize(
    ("project_id", "town", "region", "coordinates", "source_host", "funding_facts"),
    [
        (
            "selestat-centrales-villageoises",
            "Sélestat",
            "Grand Est",
            [7.4541, 48.2592],
            "www.centralsace.centralesvillageoises.fr",
            ("€50", "€60,000", "€100,000", "€327,000"),
        ),
        (
            "figeac-enr",
            "Béduer",
            "Occitanie",
            [1.9487, 44.5813],
            "energie-partagee.org",
            ("€15,802", "€79,109"),
        ),
        (
            "beganne-begawatts",
            "Béganne",
            "Bretagne",
            [-2.2394, 47.5957],
            "energie-partagee.org",
            ("€1.4 million", "€11,275,926"),
        ),
        (
            "grand-gueret-solar",
            "Guéret",
            "Nouvelle-Aquitaine",
            [1.8715, 46.1694],
            "lendosphere.com",
            ("€200,000", "5.5%"),
        ),
        (
            "hennebont-ping-center-solar",
            "Hennebont",
            "Bretagne",
            [-3.2752, 47.806],
            "lendosphere.com",
            ("€75,000", "6.5%", "€7,450", "10 lenders", "28 November 2026"),
        ),
        (
            "montbizot-agrimontbigaz",
            "Montbizot",
            "Pays de la Loire",
            [0.1829, 48.1454],
            "lendosphere.com",
            ("€400,000", "7.5%"),
        ),
        (
            "les-pressoirs-de-la-tille",
            "Til-Châtel",
            "Bourgogne-Franche-Comté",
            [5.1752, 47.5156],
            "miimosa.com",
            ("€2,300", "€3,000", "€8,000"),
        ),
        (
            "comme-trois-pommes",
            "Nouvoitou",
            "Bretagne",
            [-1.5462, 48.042],
            "miimosa.com",
            ("€4,747", "€5,000"),
        ),
        (
            "la-base-puymeras",
            "Puyméras",
            "Provence-Alpes-Côte d'Azur",
            [5.1282, 44.2707],
            "miimosa.com",
            ("€6,625", "€6,500"),
        ),
        (
            "montanges-farm-creamery",
            "Montanges",
            "Auvergne-Rhône-Alpes",
            [5.8011, 46.165],
            "miimosa.com",
            ("€8,450", "€9,000"),
        ),
        (
            "bouglainval-le-juliette",
            "Bouglainval",
            "Centre-Val de Loire",
            [1.5049, 48.5654],
            "miimosa.com",
            ("€30,000", "€90,000"),
        ),
        (
            "etrechy-juine-et-renarde-solar",
            "Étréchy",
            "Île-de-France",
            [2.1903, 48.4936],
            "energie-partagee.org",
            ("€157,795", "€4 million"),
        ),
        (
            "laura-comptoir-antan",
            "Saint-Hilaire-du-Harcouët",
            "Normandie",
            [-1.0919, 48.5771],
            "miimosa.com",
            ("€15,000", "€80,000"),
        ),
        (
            "big-luck-marquette",
            "Marquette-lez-Lille",
            "Hauts-de-France",
            [3.0643, 50.6767],
            "miimosa.com",
            ("€23,715", "€30,000"),
        ),
        (
            "conca-doru-grain-mill",
            "Patrimonio",
            "Corse",
            [9.362, 42.6972],
            "miimosa.com",
            ("€12,128", "€20,000"),
        ),
        (
            "sainte-rose-wind-farm",
            "Sainte-Rose",
            "Guadeloupe",
            [-61.6984, 16.3332],
            "lendosphere.com",
            ("€500,000", "€250,000"),
        ),
        (
            "le-lorrain-maison-du-cacao",
            "Le Lorrain",
            "Martinique",
            [-61.0556, 14.8327],
            "miimosa.com",
            ("€9,030", "€15,000"),
        ),
        (
            "saint-paul-cambaie-solar",
            "Saint-Paul",
            "La Réunion",
            [55.2696, -21.0097],
            "lendosphere.com",
            ("€210,100", "€210,000"),
        ),
        (
            "macouria-miellerie",
            "Macouria",
            "Guyane",
            [-52.4742, 5.0139],
            "miimosa.com",
            ("€10,510", "€10,000"),
        ),
        (
            "mamoudzou-yes-we-can-nette",
            "Mamoudzou",
            "Mayotte",
            [45.2324, -12.7807],
            "www.kisskissbankbank.com",
            ("€5,040", "€5,000"),
        ),
        (
            "brabant-en-argonne-honey-mixer",
            "Brabant-en-Argonne",
            "Grand Est",
            [5.1364, 49.1235],
            "miimosa.com",
            ("€2,070", "€2,000", "€5,000"),
        ),
        (
            "flavigny-la-vie-buissonniere",
            "Flavigny-sur-Ozerain",
            "Bourgogne-Franche-Comté",
            [4.5313, 47.5119],
            "miimosa.com",
            ("€4,985", "€4,200", "€6,200"),
        ),
        (
            "massiac-moulin-grand-hydro",
            "Massiac",
            "Auvergne-Rhône-Alpes",
            [3.1998, 45.2502],
            "lendosphere.com",
            ("€1.3 million", "€300,000", "5.5%"),
        ),
        (
            "orgon-domaine-arcana-dryer",
            "Orgon",
            "Provence-Alpes-Côte d'Azur",
            [5.0403, 43.7905],
            "miimosa.com",
            ("€2,178", "€3,500", "€2,000", "€10,300"),
        ),
        (
            "aleria-sheep-creamery",
            "Aléria",
            "Corse",
            [9.5132, 42.1149],
            "miimosa.com",
            ("€2,900", "€2,700"),
        ),
        (
            "saint-andre-ty-fournil",
            "Saint-André-des-Eaux",
            "Pays de la Loire",
            [-2.3106, 47.3136],
            "miimosa.com",
            ("€8,825", "€5,000", "€10,000"),
        ),
        (
            "verrieres-cabasses-solar",
            "Verrières",
            "Occitanie",
            [3.0583, 44.2017],
            "miimosa.com",
            ("€10,000", "€5,000"),
        ),
        (
            "bessac-solar-park",
            "Bessac",
            "Nouvelle-Aquitaine",
            [-0.0193, 45.4298],
            "lendosphere.com",
            ("€280,000", "56 lenders", "7%"),
        ),
        (
            "cidrerie-mousse-orchard",
            "Franqueville-Saint-Pierre",
            "Normandie",
            [1.1727, 49.4029],
            "miimosa.com",
            ("€6,840", "€6,000"),
        ),
        (
            "monteaux-ferme-de-la-digue",
            "Monteaux",
            "Centre-Val de Loire",
            [1.1126, 47.4855],
            "miimosa.com",
            ("€3,530", "€5,000", "€10,000"),
        ),
        (
            "houlle-market-garden-greenhouse",
            "Houlle",
            "Hauts-de-France",
            [2.1738, 50.7965],
            "miimosa.com",
            ("€3,580", "€3,000"),
        ),
        (
            "saint-maur-altermarche",
            "Saint-Maur-des-Fossés",
            "Île-de-France",
            [2.4853, 48.8029],
            "miimosa.com",
            ("€11,075", "€10,000", "€5,500"),
        ),
        (
            "petit-bourg-ethic-zed",
            "Petit-Bourg",
            "Guadeloupe",
            [-61.5904, 16.1915],
            "miimosa.com",
            ("€4,930", "€6,000"),
        ),
        (
            "fort-de-france-balata",
            "Fort-de-France",
            "Martinique",
            [-61.0695, 14.6072],
            "www.fondation-patrimoine.org",
            ("€45,011", "€60,000", "€500,000"),
        ),
        (
            "saint-benoit-takamaka-dairy",
            "Saint-Benoît",
            "La Réunion",
            [55.7126, -21.034],
            "miimosa.com",
            ("€6,165", "€5,000", "€3,000", "€12,140"),
        ),
        (
            "matoury-brasserie-guyanaise",
            "Matoury",
            "Guyane",
            [-52.3314, 4.8506],
            "miimosa.com",
            ("€10,000", "€20,000", "€20,520"),
        ),
        (
            "dzaoudzi-saint-michel",
            "Dzaoudzi",
            "Mayotte",
            [45.2725, -12.7883],
            "www.fondation-patrimoine.org",
            ("€7,850", "€20,000", "€350,000"),
        ),
    ],
)
def test_french_documented_projects_cite_funding_and_use_town_hall_pins(
    project_id: str,
    town: str,
    region: str,
    coordinates: list[float],
    source_host: str,
    funding_facts: tuple[str, ...],
) -> None:
    catalog = files("citizienshares").joinpath("village_map/projects.json")
    projects = {p["id"]: p for p in json.loads(catalog.read_text(encoding="utf-8"))}
    project = projects[project_id]
    assert project["source"] == "public_reference" and "offer_version" not in project
    assert (project["village"], project["region"], project["country"]) == (town, region, "France")
    assert project["location_precision"] == "town"
    assert project["geometry"] == {"type": "Point", "coordinates": coordinates}
    source = project["source_note"]
    assert town in source["location_note"]
    assert urlsplit(source["url"]).hostname == source_host
    for fact in funding_facts:
        assert fact in source["fact"]


@contextmanager
def local_app(command: str, directory: Path) -> Iterator[httpx.Client]:
    with subprocess.Popen(
        [sys.executable, "-m", "citizienshares.sandbox", command, "--port", "0"],
        cwd=directory,
        env={**os.environ, "CITIZENSHARES_DB_PATH": str(directory / "offers.sqlite3")},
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
            "vendor/accessible-autocomplete/accessible-autocomplete.min.js",
            "vendor/accessible-autocomplete/accessible-autocomplete.min.css",
            "vendor/accessible-autocomplete/LICENSE.txt",
            "offer.js",
            "offer.css",
            "offer-format.js",
            "compare.js",
            "compare.css",
        ):
            assert client.get(f"/{asset}").is_success
        assert client.get("/private.txt").status_code == 404
        assert client.get("/sandbox.py").status_code == 404


def test_persistent_database_is_private_across_app_restarts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "index.html").write_text("Village directory")
    (tmp_path / "solar-chain").mkdir()
    (tmp_path / "solar-chain" / "index.html").write_text("Mill roof solar contracts")
    (tmp_path / "compare.html").write_text("Compare offers")
    (tmp_path / "guide.html").write_text("Project guide")
    (tmp_path / "legal-guide.html").write_text("Legal startup guide")
    (tmp_path / "account.html").write_text("Resident account")
    (tmp_path / "cooperatives.html").write_text("Cooperative workspace")
    (tmp_path / "waitlist.html").write_text("Launch waitlist")
    (tmp_path / "ideas.html").write_text("Village ideas")
    (tmp_path / "proposal-planner.html").write_text("Proposal planner")
    (tmp_path / "new-project.html").write_text("Add a project")
    (tmp_path / "donate.html").write_text("Test donation")
    (tmp_path / "categories.json").write_text("[]")
    (tmp_path / "projects.json").write_text("[]")
    monkeypatch.setattr(map_server, "MAP_ASSETS", tmp_path)
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    client = Client(map_server.create_app())
    created = client.post(
        "/api/v1/account/register",
        headers={"X-CSRF-Protection": "1"},
        json={"username": "test_neighbor", "password": "an invented test password"},
    )
    assert created.status_code == 201
    assert (tmp_path / "offers.sqlite3").is_file()
    # Even if an organizer saves a backup or exported handoff inside the asset root,
    # only declared package resources may be published.
    (tmp_path / "registrar-handoff.json").write_text('{"fixture": "private"}')
    (tmp_path / "accounts-backup.sqlite3").write_bytes(b"fixture")
    client = Client(map_server.create_app())
    for private_path in ("/registrar-handoff.json", "/accounts-backup.sqlite3"):
        assert client.get(private_path).status_code == 404
    assert client.get("/api/v1/offers").json == []
    assert client.get("/offers.sqlite3").status_code == 404
    assert (tmp_path / "accounts.sqlite3").is_file()
    assert client.get("/accounts.sqlite3").status_code == 404


def test_serve_resolves_each_advertised_offer_and_its_version(tmp_path: Path) -> None:
    with local_app("serve", tmp_path) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        projects = client.get("/projects.json").json()
        published = [project for project in projects if "offer_version" in project]
        assert {"Feldheim", "Farchant", "Cloughjordan"} <= {p["village"] for p in published}
        comparison = client.get("/offers/compare")
        assert comparison.status_code == 200
        assert "text/html" in comparison.headers["content-type"]
        collection = client.get("/api/v1/offers")
        assert collection.status_code == 200
        offers = collection.json()
        assert [offer["project_id"] for offer in offers] == [project["id"] for project in published]
        assert {"mill-roof", "village-grocery"} <= {offer["project_id"] for offer in offers}
        assert client.post("/api/v1/offers", json={}).status_code == 405
        for project, listed_offer in zip(published, offers, strict=True):
            page = f"/projects/{project['id']}/offer"
            assert client.get(page).is_success
            api = "/api/v1" + page
            response = client.get(api)
            assert response.status_code == 200
            offer = response.json()
            assert offer == listed_offer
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
            "/api/v1/projects/harbour-gear-library/offer",
            "/api/v1/projects/unknown/offer",
            "/api/v1/projects/mill-roof/offer/versions/99999",
        ):
            missing = client.get(path)
            assert missing.status_code == 404
            assert missing.json()["error"]

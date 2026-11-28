import json
from html import escape
from importlib.resources import files
from pathlib import Path

import pytest
from werkzeug.test import Client
from werkzeug.wrappers import Request, Response

from citizienshares.map_server import create_app
from citizienshares.offer_demo import handle_offer_demo
from citizienshares.offer_repository import OfferRepository

BASE = "/projects/mill-roof/offer"
PROVIDER = BASE + "/provider"
REFERENCE = {"offer_id": "mill-roof-ordinary", "version": "1"}


def test_documents_and_simulator_keep_the_archived_terms_after_revision(tmp_path: Path) -> None:
    catalog = tmp_path / "projects.json"
    terms_dir = tmp_path / "offers" / "mill-roof"
    terms_dir.mkdir(parents=True)
    original = files("citizienshares").joinpath("offers", "mill-roof", "1.json").read_bytes()
    (terms_dir / "1.json").write_bytes(original)
    catalog.write_text(json.dumps([{"id": "mill-roof", "offer_version": 1}]))
    database = tmp_path / "offers.sqlite3"
    offers = OfferRepository(database, catalog, terms_dir.parent)

    @Request.application
    def app(request: Request) -> Response:
        response = handle_offer_demo(request, offers)
        assert response is not None
        return response

    client = Client(app)
    paths = [BASE + "/versions/1/specimen", BASE + "/versions/1/risks"]
    before = [client.get(path).get_data(as_text=True) for path in paths]
    first = json.loads(original)
    second = {
        **first,
        "version": 2,
        "published_on": "2026-09-03",
        "risk": "A fictional <roof> inspection changed the downside.",
        "unit_price_minor": 1500,
        "minimum_units": 2,
    }
    (terms_dir / "2.json").write_text(json.dumps(second))
    catalog.write_text(json.dumps([{"id": "mill-roof", "offer_version": 2}]))
    OfferRepository(database, catalog, terms_dir.parent)
    assert offers.offer("mill-roof") == second

    for page, path in zip(before, paths, strict=True):
        assert client.get(path).get_data(as_text=True) == page
        assert escape(first["risk"]) in page
        assert first["offer_id"] in page and first["published_on"] in page
        current = client.get(path.replace("/versions/1/", "/versions/2/")).get_data(as_text=True)
        assert escape(second["risk"]) in current
        assert second["risk"] not in current
        assert second["published_on"] in current

    before_demo = database.read_bytes()
    review = client.get(PROVIDER, query_string={**REFERENCE, "units": "5"}).get_data(as_text=True)
    assert "€25.00" in review and ">€125.00</output>" in review
    assert 'data-price-minor="2500"' in review
    assert "Review updated total" in review
    assert "Cancel and return to the offer" in review
    assert 'href="/projects/mill-roof/offer?version=1"' in review
    updated = client.get(PROVIDER, query_string={**REFERENCE, "units": "6"}).get_data(as_text=True)
    assert ">€150.00</output>" in updated and "€125.00" not in updated
    receipt = client.get(
        PROVIDER, query_string={**REFERENCE, "step": "complete", "units": "6"}
    ).get_data(as_text=True)
    assert "Rehearsal completed" in receipt and "€150.00" in receipt
    assert "No subscription, payment or shares have been created" in receipt
    assert database.read_bytes() == before_demo


def test_demo_routes_through_public_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    client = Client(create_app())
    contracts = client.get("/projects/mill-roof/contracts")
    assert contracts.status_code == 200 and b"/solar-chain/demo.js" in contracts.data
    assert client.get("/solar-chain/chain.js").status_code == 200
    assert client.get("/projects/village-grocery/contracts").status_code == 404
    published = client.get("/api/v1/offers").get_json()
    for offer in published:
        base = f"/projects/{offer['project_id']}/offer"
        for kind in ("specimen", "risks"):
            route = f"{base}/versions/{offer['version']}/{kind}"
            assert client.get(route).status_code == 200
            assert client.head(route).data == b""
        query = {"offer_id": offer["offer_id"], "version": offer["version"]}
        assert client.get(f"{base}/provider", query_string=query).status_code == 200

    for query in (
        {"offer_id": REFERENCE["offer_id"]},
        {**REFERENCE, "version": "1.0"},
        {**REFERENCE, "version": ["1", "2"]},
        {**REFERENCE, "units": "-1"},
        {**REFERENCE, "units": "3"},
        {**REFERENCE, "units": "4001"},
        {**REFERENCE, "step": "complete"},
        {**REFERENCE, "step": "unexpected"},
    ):
        assert client.get(PROVIDER, query_string=query).status_code == 400
    for query in ({**REFERENCE, "offer_id": "wrong-id"}, {**REFERENCE, "version": "99999"}):
        assert client.get(PROVIDER, query_string=query).status_code == 404
    assert client.get(BASE + "/versions/99999/specimen").status_code == 404
    assert client.post(PROVIDER, data=REFERENCE).status_code == 405

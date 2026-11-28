import json
import re
from pathlib import Path

import pytest
from werkzeug.test import Client

from citizienshares.map_server import create_app


def test_navigation_connects_the_public_pages_and_organizer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.delenv("CITIZENSHARES_ORGANIZER_PASSWORD", raising=False)
    client = Client(create_app(local_organizer=True))
    for path in (
        "/",
        "/projects/mill-roof",
        "/projects/new",
        "/projects/mill-roof/offer?version=1",
        "/offers/compare",
        "/guide",
        "/account",
        "/ideas",
        "/waitlist",
        "/cooperatives",
        "/admin/offers/new",
    ):
        page = client.get(path, environ_base={"REMOTE_ADDR": "127.0.0.1"})
        assert page.status_code == 200
        html = page.get_data(as_text=True)
        assert '<nav class="site-nav" aria-label="Main navigation">' in html
        assert '<nav aria-label="Footer navigation">' in html
        for target in (
            "/#projects",
            "/#map",
            "/offers/compare",
            "/ideas",
            "/account",
            "/guide",
            "/pitch-deck.html",
            "/waitlist",
            "/cooperatives",
        ):
            assert f'href="{target}"' in html
        content, _, footer = html.partition('<footer class="site-footer">')
        assert 'href="/donate"' not in content
        assert 'href="/donate"' in footer
    home = client.get("/").get_data(as_text=True)
    assert 'id="projects"' in home and 'id="map"' in home
    assert 'href="/pitch-deck.html">View the pitch deck</a>' in home
    assert 'aria-label="Practice funding"' in home
    assert 'href="/donate#practice"' in home
    assert 'href="/waitlist">Join the launch waitlist</a>' in home
    assert 'href="/cooperatives" aria-current="page"' in client.get("/cooperatives").text
    assert "Try a payment" not in home
    guide = client.get("/guide").get_data(as_text=True)
    assert 'id="voice-input"' in guide and 'id="speak-answer"' in guide
    assert "only the transcript is sent to the project guide" in guide
    deck = client.get("/pitch-deck.html")
    assert deck.status_code == 200 and deck.mimetype == "text/html"
    assert 'id="title-introduction"' in deck.get_data(as_text=True)
    demo_paths = re.findall(r'(?:href|src|srcset)="(feature-gifs/[^"]+\.gif)"', deck.text)
    funding_slide = deck.text.partition('id="project-funding"')[2].partition("</section>")[0]
    assert 'href="/offers/compare">Compare practice share prices</a>' in funding_slide
    assert 'href="/donate#practice">Try a €5 practice donation</a>' in funding_slide
    assert re.search(r'<img\b[^>]*\bsrc="feature-gifs/project-to-mollie\.gif"', funding_slide)
    for mobile_asset in ("project-to-mollie-mobile.gif", "project-to-mollie-mobile-still.gif"):
        assert f'srcset="feature-gifs/{mobile_asset}"' in funding_slide
    for path in demo_paths:
        recording = client.get("/" + path)
        assert recording.status_code == 200 and recording.mimetype == "image/gif"
        assert recording.data.startswith((b"GIF87a", b"GIF89a"))
    assert client.get("/village-panorama.jpg").status_code == 404


def test_directory_serves_its_featured_profile_and_documentary_photos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    client = Client(create_app())
    home = client.get("/").text
    assert 'href="/projects/exelby-green-dragon"' in home
    assert 'src="/directory-feature.webp"' in home
    assert client.get("/projects/exelby-green-dragon").status_code == 200
    for path in ("/directory-feature.webp", "/directory-cloughjordan-community-farm.webp"):
        asset = client.get(path)
        assert asset.status_code == 200 and asset.mimetype == "image/webp", path
        assert asset.data[:4] == b"RIFF" and asset.data[8:12] == b"WEBP", path


def test_proposal_planner_is_linked_and_serves_its_public_assets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path / "accounts"))
    client = Client(create_app())
    assert 'href="/ideas/plan"' in client.get("/").text

    page = client.get("/ideas/plan")
    assert page.status_code == 200 and page.mimetype == "text/html"
    html_asset = client.get("/proposal-planner.html")
    assert html_asset.status_code == 200 and html_asset.data == page.data
    for path, mime_types in (
        ("/proposal-planner.css", {"text/css"}),
        ("/proposal-planner.js", {"text/javascript", "application/javascript"}),
        ("/proposal-workshop.webp", {"image/webp"}),
    ):
        asset = client.get(path)
        assert asset.status_code == 200 and asset.mimetype in mime_types, path
        assert asset.data.strip(), path

    for bookmark in ("/village-square", "/village-square.html"):
        redirect = client.get(bookmark)
        assert redirect.status_code == 308 and redirect.location == "/ideas/plan", bookmark
    for retired in (
        "/village-square.css",
        "/village-square.js",
        "/village-square-art.js",
        "/village-square-preview.webp",
    ):
        assert client.get(retired).status_code == 404, retired

    # Visiting the planner alone must not create a resident record or publish an idea.
    assert not (tmp_path / "accounts").exists()
    assert client.get("/api/v1/account/ideas").get_json()["ideas"] == []


def test_every_catalog_project_has_a_public_profile(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path / "accounts"))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "catalog.sqlite3"))
    client = Client(create_app())
    projects = client.get("/projects.json").json
    category_list = client.get("/categories.json").json
    assert isinstance(projects, list) and isinstance(category_list, list)
    categories = {entry["id"]: entry["label"] for entry in category_list}
    for project in projects:
        path = "/projects/" + project["id"]
        page = client.get(path)
        assert page.status_code == 200
        assert page.mimetype == "text/html"
        response = client.get("/api/v1" + path)
        assert response.status_code == 200
        data = response.json
        assert isinstance(data, dict)
        assert data["name"] == project["name"]
        assert data["geometry"] == project["geometry"]
        assert data["category_label"] == categories[project["category"]]
        assert data["source"] == project["source"]
        if project["source"] == "public_reference":
            assert data["source_note"]["url"].startswith("https://")
            assert data["source_note"]["fact"].strip()
            assert "offer_version" not in project
        else:
            assert project["source"] == "concept"
        profile = data["profile"]
        for field in ("purpose", "operations", "benefit", "risk", "metric", "participation"):
            assert isinstance(profile[field], str) and profile[field].strip()
        assert len(profile["milestones"]) == len(set(profile["milestones"])) == 3
        if project["source"] == "concept":
            assert project["next_step"] == profile["milestones"][0]
        records = [data]
        if "offer_version" in project:
            offer = client.get("/api/v1" + path + "/offer").get_json()
            assert offer["version"] == project["offer_version"]
            records.append(offer)
        assert not re.search(r"\b(?:fictional|demo)\b", json.dumps(records), re.I), path
    assert client.get("/projects/unknown-project").status_code == 404
    assert client.get("/api/v1/projects/unknown-project").status_code == 404
    assert not (tmp_path / "accounts").exists()


def test_account_and_saved_project_flow_through_the_app(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    client = Client(create_app())
    assert client.get("/account").status_code == 200
    api = "/api/v1/account"
    assert client.get(api).json == {"user": None, "saved_projects": []}
    headers = {"X-CSRF-Protection": "1"}
    credentials = {"username": "test_resident", "password": "example only passphrase"}
    assert client.post(api + "/register", json=credentials, headers=headers).status_code == 201
    saved = client.put(api + "/saved/local-farm", json={}, headers=headers)
    assert saved.status_code == 200
    assert isinstance(saved.json, dict) and saved.json["saved_projects"] == ["local-farm"]
    assert client.post(api + "/logout", json={}, headers=headers).json == {
        "user": None,
        "saved_projects": [],
    }
    other_process = Client(create_app())
    assert other_process.get(api).json == {"user": None, "saved_projects": []}
    state = other_process.post(api + "/login", json=credentials, headers=headers)
    assert state.status_code == 200
    assert isinstance(state.json, dict) and state.json["saved_projects"] == ["local-farm"]

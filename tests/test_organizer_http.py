from pathlib import Path
from secrets import token_urlsafe

import pytest
from werkzeug.test import Client

from citizienshares.map_server import create_app

LOCAL_PEER = {"REMOTE_ADDR": "127.0.0.1"}
REMOTE_PEER = {"REMOTE_ADDR": "192.0.2.15"}
FORM = "/admin/offers/new"
CONTEXT = "/admin/offers/context"
PUBLISH = "/admin/offers"
OFFER_API = "/api/v1/projects/cafe-bakery/offer"


@pytest.fixture(autouse=True)
def isolated_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CITIZENSHARES_ORGANIZER_PASSWORD", raising=False)


def cafe_offer() -> dict[str, str]:
    return {
        "project_id": "cafe-bakery",
        "issuer": "Fictional Village Café Company",
        "signatory": "Aster Linden, fictional director",
        "share_class": "Ordinary shares",
        "published_on": "2026-09-01",
        "closes_on": "2026-10-31",
        "unit_price": "10.29",
        "minimum_units": "3",
        "minimum_raise": "15000.5",
        "target": "20000.99",
        "revenue_model": "Sell bread and lunches to village households.",
        "use_of_proceeds": "Install bakery ovens.",
        "fees": "The issuer pays the installation and administration costs.",
        "missed_minimum": "The offer lapses and the subscriptions are returned.",
        "risk": "Too few lunch orders could leave the company unable to pay its costs.",
        "voting": "Each share carries one vote.",
        "dividends": "Dividends depend on profits and a shareholder decision.",
        "dilution": "New shares could reduce a holder's percentage of the company.",
        "transfer": "Transfers need a buyer and issuer approval.",
        "milestones": "Inspect the ovens.\n\n  Record weekly sales.  ",
    }


def test_disabled_and_local_only_access() -> None:
    public = Client(create_app())
    for path in (FORM, CONTEXT, "/admin/admin.html", "/admin/admin.js"):
        assert public.get(path, environ_base=LOCAL_PEER).status_code == 404
    assert public.post(PUBLISH, environ_base=LOCAL_PEER, json=cafe_offer()).status_code == 404
    assert FORM not in public.get("/").get_data(as_text=True)

    local = Client(create_app(local_organizer=True))
    assert local.get(FORM, environ_base=LOCAL_PEER).status_code == 200
    assert FORM in local.get("/").get_data(as_text=True)
    assert local.get(CONTEXT, environ_base=REMOTE_PEER).status_code == 404
    assert (
        local.get(CONTEXT, base_url="http://village.example", environ_base=LOCAL_PEER).status_code
        == 404
    )
    assert local.get(PUBLISH, environ_base=LOCAL_PEER).status_code == 405


def test_https_organizer_authentication_and_csrf(monkeypatch: pytest.MonkeyPatch) -> None:
    password = token_urlsafe()
    monkeypatch.setenv("CITIZENSHARES_ORGANIZER_PASSWORD", password)
    client = Client(create_app())
    https = "https://village.example"
    auth = ("organizer", password)
    challenge = client.get(CONTEXT, base_url=https, environ_base=REMOTE_PEER)
    assert challenge.status_code == 401
    assert challenge.headers["WWW-Authenticate"].startswith("Basic ")
    assert (
        client.get(
            CONTEXT, base_url=https, environ_base=REMOTE_PEER, auth=("organizer", password + "x")
        ).status_code
        == 401
    )
    assert (
        client.get(
            CONTEXT, base_url="http://village.example", environ_base=REMOTE_PEER, auth=auth
        ).status_code
        == 403
    )

    context = client.get(CONTEXT, base_url=https, environ_base=REMOTE_PEER, auth=auth)
    assert context.status_code == 200
    assert context.cache_control.no_store
    cookie = context.headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=Strict" in cookie
    token = context.get_json()["csrf_token"]
    for headers in (
        {"Origin": https},
        {"X-CSRF-Token": token},
        {"Origin": "https://other.example", "X-CSRF-Token": token},
        {"Origin": https, "X-CSRF-Token": token_urlsafe(32)},
    ):
        rejected = client.post(
            PUBLISH,
            base_url=https,
            environ_base=REMOTE_PEER,
            auth=auth,
            headers=headers,
            json=cafe_offer(),
        )
        assert rejected.status_code == 403
    assert client.get(OFFER_API).status_code == 404
    accepted = client.post(
        PUBLISH,
        base_url=https,
        environ_base=REMOTE_PEER,
        auth=auth,
        headers={"Origin": https, "X-CSRF-Token": token},
        json=cafe_offer(),
    )
    assert accepted.status_code == 201


def test_publish_persists_across_public_views_and_rejects_replacement() -> None:
    organizer = Client(create_app(local_organizer=True))
    context = organizer.get(CONTEXT, environ_base=LOCAL_PEER).get_json()
    assert {"id": "cafe-bakery", "name": "Village café & bakery"} in context["projects"]
    assert "mill-roof" not in {p["id"] for p in context["projects"]}
    headers = {"Origin": "http://localhost", "X-CSRF-Token": context["csrf_token"]}
    terms = cafe_offer()

    for patch in ({"unit_price": "10.291"}, {"target": "1"}, {"project_id": "missing"}):
        invalid = organizer.post(
            PUBLISH, environ_base=LOCAL_PEER, headers=headers, json={**terms, **patch}
        )
        assert invalid.status_code == 400
        assert invalid.get_json()["error"]
    oversized = organizer.post(
        PUBLISH, environ_base=LOCAL_PEER, headers=headers, json={**terms, "risk": "x" * 131072}
    )
    assert oversized.status_code == 413
    assert organizer.get(OFFER_API).status_code == 404

    result = organizer.post(PUBLISH, environ_base=LOCAL_PEER, headers=headers, json=terms)
    assert result.status_code == 201
    offer_url = "/projects/cafe-bakery/offer?version=1"
    assert result.headers["Location"] == result.get_json()["offer_url"] == offer_url
    compare_url = result.get_json()["compare_url"]
    assert compare_url == "/offers/compare?project=cafe-bakery"
    assert "cafe-bakery" not in {
        p["id"] for p in organizer.get(CONTEXT, environ_base=LOCAL_PEER).get_json()["projects"]
    }
    conflict = organizer.post(
        PUBLISH, environ_base=LOCAL_PEER, headers=headers, json={**terms, "unit_price": "999"}
    )
    assert conflict.status_code == 409
    assert conflict.get_json()["error"]

    for client in (organizer, Client(create_app())):
        assert client.get(offer_url).status_code == 200
        assert client.get(compare_url).status_code == 200
        current = client.get(OFFER_API).get_json()
        assert client.get(f"{OFFER_API}/versions/1").get_json() == current
        assert current["unit_price_minor"] == 1029
        assert current["minimum_raise_minor"] == 1_500_050
        assert current["target_minor"] == 2_000_099
        assert current["minimum_units"] == 3
        assert current["milestones"] == ["Inspect the ovens.", "Record weekly sales."]
        assert [
            o for o in client.get("/api/v1/offers").get_json() if o["project_id"] == "cafe-bakery"
        ] == [current]
        project = next(
            p for p in client.get("/projects.json").get_json() if p["id"] == "cafe-bakery"
        )
        assert (
            project["offer_version"]
            == client.get("/api/v1/projects/cafe-bakery").get_json()["offer_version"]
            == 1
        )
        for path in ("/projects.json", "/api/v1/offers", OFFER_API, f"{OFFER_API}/versions/1"):
            assert client.post(path, json=terms).status_code == 405


def test_public_reference_projects_link_to_sources_and_cannot_receive_offers() -> None:
    client = Client(create_app(local_organizer=True))
    context = client.get(CONTEXT, environ_base=LOCAL_PEER).get_json()
    eligible = {project["id"] for project in context["projects"]}
    projects = client.get("/projects.json").get_json()
    references = [p for p in projects if p.get("source") == "public_reference"]
    assert {"Exelby", "Lesbury"} <= {p["village"] for p in references}

    headers = {"Origin": "http://localhost", "X-CSRF-Token": context["csrf_token"]}
    for reference in references:
        project_id = reference["id"]
        assert project_id not in eligible and "offer_version" not in reference
        api_path = "/api/v1/projects/" + project_id
        profile = client.get(api_path).get_json()
        source = profile["source_note"]
        assert source["url"].startswith("https://")
        assert all(
            source[field].strip() for field in ("title", "publisher", "fact", "location_note")
        )
        result = client.post(
            PUBLISH,
            environ_base=LOCAL_PEER,
            headers=headers,
            json={**cafe_offer(), "project_id": project_id},
        )
        assert result.status_code == 400
        assert "public reference" in result.get_json()["error"].lower()
        assert client.get(f"{api_path}/offer").status_code == 404
        assert client.get(f"/projects/{project_id}/offer").status_code == 404
        assert client.get(f"{api_path}/offer/versions/1").status_code == 404


def test_organizer_changes_donations_independently_of_share_offers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organizer = Client(create_app(local_organizer=True))
    context = organizer.get(CONTEXT, environ_base=LOCAL_PEER).get_json()
    settings = {project["id"]: project["active"] for project in context["donation_projects"]}
    directory = organizer.get("/projects.json").get_json()
    assert settings.keys() == {p["id"] for p in directory if p.get("source") != "public_reference"}
    assert settings["mill-roof"] and not settings["village-grocery"]
    headers = {"Origin": "http://localhost", "X-CSRF-Token": context["csrf_token"]}
    endpoint = "/admin/projects/village-grocery/donations"
    assert Client(create_app()).put(endpoint, json={"active": True}).status_code == 404
    assert (
        organizer.put(endpoint, environ_base=LOCAL_PEER, json={"active": True}).status_code == 403
    )
    for invalid in ("true", 1, None):
        assert (
            organizer.put(
                endpoint, environ_base=LOCAL_PEER, headers=headers, json={"active": invalid}
            ).status_code
            == 400
        )
    for active in (True, True, False):
        response = organizer.put(
            endpoint, environ_base=LOCAL_PEER, headers=headers, json={"active": active}
        )
        assert response.status_code == 200 and response.get_json() == {"active": active}
        updated = (
            Client(create_app(local_organizer=True))
            .get(CONTEXT, environ_base=LOCAL_PEER)
            .get_json()
        )
        assert {p["id"]: p["active"] for p in updated["donation_projects"]} == {
            **settings,
            "village-grocery": active,
        }
    reference = next(p["id"] for p in directory if p.get("source") == "public_reference")
    for project_id in (reference, "missing"):
        assert (
            organizer.put(
                f"/admin/projects/{project_id}/donations",
                environ_base=LOCAL_PEER,
                headers=headers,
                json={"active": True},
            ).status_code
            == 404
        )
    monkeypatch.setenv("CITIZENSHARES_DISABLE_SAMPLE_APPEALS", "1")
    assert organizer.get(CONTEXT, environ_base=LOCAL_PEER).get_json()["donations_paused"]

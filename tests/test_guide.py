import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from werkzeug.test import Client
from werkzeug.wrappers import Request, Response

from citizienshares import guide
from citizienshares.offer_repository import OfferRepository

ENDPOINT = "/api/v1/guide"
LOCAL = {"REMOTE_ADDR": "127.0.0.1"}
PACKAGE = Path(guide.__file__).parent


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Client:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("CITIZENSHARES_GUIDE_HOSTED", raising=False)
    guide._paid_questions.clear()
    repository = OfferRepository(
        tmp_path / "catalog.sqlite3", PACKAGE / "village_map/projects.json", PACKAGE / "offers"
    )

    @Request.application
    def app(request: Request) -> Response:
        response = guide.handle_guide(request, repository, local_preview=True)
        return response if response is not None else Response(status=404)

    return Client(app)


def ask(api: Client, question: str) -> dict[str, Any]:
    response = api.post(ENDPOINT, json={"question": question}, environ_base=LOCAL)
    assert response.status_code == 200
    assert isinstance(response.json, dict) and set(response.json) == {"answer", "mode", "sources"}
    return response.json


def mock_model(
    monkeypatch: pytest.MonkeyPatch, handler: Callable[[httpx.Request], httpx.Response]
) -> None:
    http_client = httpx.Client
    transport = httpx.MockTransport(handler)
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder-no-network")
    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: http_client(transport=transport, **kwargs)
    )


def completed(*output: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, json={"status": "completed", "output": list(output)})


def tool_call(name: str, call_id: str, args: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function_call",
        "call_id": call_id,
        "name": name,
        "arguments": json.dumps(args),
    }


def answer(text: str, sources: list[str]) -> dict[str, Any]:
    result = json.dumps({"answer": text, "source_ids": sources})
    return {
        "type": "message",
        "role": "assistant",
        "content": [{"type": "output_text", "text": result}],
    }


def test_local_modes_use_current_catalog_and_versioned_evidence(api: Client) -> None:
    comparison = ask(api, "Compare Mill roof solar and Village grocery")
    assert (
        comparison["mode"] == "local"
        and "€20" in comparison["answer"]
        and "€25" in comparison["answer"]
    )
    assert [s["url"] for s in comparison["sources"]] == [
        "/projects/mill-roof/offer?version=3",
        "/projects/village-grocery/offer?version=2",
    ]
    assert "1 share at €25" in comparison["answer"] and "1 share at €20" in comparison["answer"]
    single = ask(api, "Which projects can I try with one share?")
    assert {s["url"] for s in single["sources"]} == {
        "/projects/mill-roof/offer?version=3",
        "/projects/heat-loop/offer?version=2",
        "/projects/fieldlink/offer?version=2",
        "/projects/village-grocery/offer?version=2",
        "/projects/shared-workshop/offer?version=2",
    }
    village = ask(api, "Find projects in Cloughjordan")
    assert {s["url"] for s in village["sources"]} == {
        "/projects/cloughjordan-community-farm",
        "/projects/orchard-lane-cold-store",
    }
    lockers = ask(api, "What is the minimum for Valley cycle lockers?")
    assert "1 share at €12" in lockers["answer"]
    assert [s["url"] for s in lockers["sources"]] == [
        "/projects/valley-cycle-lockers/offer?version=2"
    ]
    archived = ask(api, "What is the minimum for Lesbury Community Shop?")
    assert "24 April 2023" in archived["answer"] and "no shares" in archived["answer"]
    assert [s["url"] for s in archived["sources"]] == ["/projects/lesbury-community-shop"]
    risks = ask(api, "What could go wrong with Mill roof solar?")
    assert "roof defect" in risks["answer"].lower() and len(risks["sources"]) == 1
    farms = ask(api, "Find agriculture projects in Feldheim")
    assert {s["url"] for s in farms["sources"]} == {
        "/projects/community-greenhouse",
        "/projects/local-farm",
    }
    solar_farm = ask(api, "What is the minimum for Community solar farm?")
    assert "1 share at €20" in solar_farm["answer"]
    assert solar_farm["sources"][0]["url"] == "/projects/solar-farm/offer?version=2"
    missing = ask(api, "Lunar tramway on Jupiter")
    assert "No matching" in missing["answer"] and missing["sources"][0]["url"] == "/#projects"


def test_guide_discovers_projects_across_regions(api: Client) -> None:
    results = ask(api, "Find projects in Brandenburg and Bavaria")
    assert "Feldheim, Brandenburg" in results["answer"] and "Bamberg, Bavaria" in results["answer"]
    delivery = ask(api, "Find logistics projects in Lower Saxony")
    assert [s["url"] for s in delivery["sources"]] == ["/projects/market-delivery-rounds"]
    assert "Lüneburg, Lower Saxony" in delivery["answer"]
    missing = ask(api, "Find agriculture projects in Schleswig-Holstein")
    assert "No matching" in missing["answer"]


def test_guide_scopes_towns_regions_and_sectors_to_the_requested_countries(api: Client) -> None:
    farms = ask(api, "Find agriculture projects in France and Germany")
    assert {source["url"] for source in farms["sources"]} == {
        "/projects/travelling-fruit-press",
        "/projects/montbizot-agrimontbigaz",
        "/projects/community-greenhouse",
    }
    assert "Figeac, Occitanie, France" in farms["answer"]
    german = ask(api, "Find German projects")
    assert "Feldheim, Brandenburg, Germany" in german["answer"]
    assert "Schleswig-Holstein, Germany" in german["answer"]
    retail = ask(api, "Find retail projects in Selestat, Grand Est, France")
    assert [s["url"] for s in retail["sources"]] == ["/projects/salvaged-timber-exchange"]
    assert "Sélestat, Grand Est, France" in retail["answer"]
    missing = ask(api, "Find projects in Occitanie, Germany")
    assert "No matching" in missing["answer"]


def test_project_titles_can_contain_places_and_comparison_words(api: Client) -> None:
    comparison = ask(api, "Compare Village grocery and La Base village bakery and grocery")
    assert [source["url"] for source in comparison["sources"]] == [
        "/projects/village-grocery/offer?version=2",
        "/projects/la-base-puymeras",
    ]
    nearby = ask(api, "Find Figeac EnR in France")
    assert [source["url"] for source in nearby["sources"]] == ["/projects/figeac-enr"]
    assert "Béduer" in nearby["answer"]
    outside = ask(api, "Find Figeac EnR in Germany")
    assert "No matching" in outside["answer"]


def test_responses_api_replays_calls_without_storage_and_returns_verified_sources(
    api: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    question = "Find public village businesses"
    requests = []
    search = tool_call("search_projects", "call_search", {"query": "mill roof and village grocery"})
    terms = tool_call("read_offer_terms", "call_terms", {"project_ids": ["mill-roof"]})
    source_id = "offer:mill-roof:3"

    def exchange(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        requests.append(payload)
        assert str(request.url) == "https://api.openai.com/v1/responses"
        assert request.headers["authorization"] == "Bearer test-placeholder-no-network"
        assert payload["model"] == "gpt-4.1-mini" and payload["store"] is False
        assert payload["parallel_tool_calls"] is False and "previous_response_id" not in payload
        assert payload["text"]["format"]["strict"] is True
        assert {t["name"] for t in payload["tools"]} == {"search_projects", "read_offer_terms"}
        history = payload["input"]
        assert history[0] == {"role": "user", "content": question}
        if len(requests) == 1:
            assert payload["tool_choice"] == "required" and len(history) == 1
            return completed(search)
        if len(requests) == 2:
            assert payload["tool_choice"] == "auto" and history[1] == search
            assert (
                history[2]["type"] == "function_call_output"
                and history[2]["call_id"] == "call_search"
            )
            records = json.loads(history[2]["output"])["projects"]
            assert [p["project_id"] for p in records] == ["mill-roof", "village-grocery"]
            assert all((p["region"], p["country"]) == ("Brandenburg", "Germany") for p in records)
            return completed(terms)
        assert payload["tool_choice"] == "none" and history[3] == terms
        assert (
            history[4]["call_id"] == "call_terms" and history[4]["type"] == "function_call_output"
        )
        offer = json.loads(history[4]["output"])["offers"][0]
        assert (offer["village"], offer["region"]) == ("Feldheim", "Brandenburg")
        assert offer["country"] == "Germany"
        assert offer["minimum_subscription"] == "€25" and offer["source_id"] == source_id
        assert set(offer).isdisjoint({"url", "signatory"})
        return completed(answer("A roof defect could consume installation funds.", [source_id]))

    mock_model(monkeypatch, exchange)
    result = ask(api, question)
    assert len(requests) == 3
    assert result == {
        "answer": "A roof defect could consume installation funds.",
        "mode": "openai",
        "sources": [
            {
                "label": "Mill roof solar · offer version 3",
                "url": "/projects/mill-roof/offer?version=3",
            }
        ],
    }


@pytest.mark.parametrize(
    "failure",
    ["upstream", "unknown_tool", "invalid_args", "unknown_source", "raw_url", "no_lookup"],
)
def test_unavailable_or_ungrounded_models_fall_back(
    api: Client,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    def exchange(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if failure == "upstream":
            return httpx.Response(503, text="private upstream message")
        if failure == "unknown_tool":
            return completed(tool_call("publish_offer", "call_1", {}))
        if failure == "invalid_args":
            return completed(tool_call("read_offer_terms", "call_1", {"project_ids": [123]}))
        if failure == "no_lookup":
            return completed(answer("Unsupported conclusion.", ["directory"]))
        if len(payload["input"]) == 1:
            return completed(tool_call("search_projects", "call_1", {"query": "grocery"}))
        if failure == "raw_url":
            return completed(answer("See https://unverified.example.", ["project:village-grocery"]))
        return completed(answer("A made-up source.", ["offer:fake:10"]))

    mock_model(monkeypatch, exchange)
    result = ask(api, "Village grocery minimum subscription")
    assert result["mode"] == "local" and "€20" in result["answer"]
    assert "private upstream message" not in str(result)
    assert result["sources"][0]["url"] == "/projects/village-grocery/offer?version=2"


def test_hosted_opt_in_and_budgets(api: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def exchange(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(503)

    mock_model(monkeypatch, exchange)
    body = {"question": "Find solar projects"}
    host = "https://village.example"
    response = api.post(ENDPOINT, json=body, base_url=host, environ_base=LOCAL)
    assert isinstance(response.json, dict) and response.json["mode"] == "local" and not calls
    remote = {"REMOTE_ADDR": "192.0.2.20"}
    api.post(ENDPOINT, json=body, environ_base=remote, headers={"X-Forwarded-For": "127.0.0.1"})
    assert not calls
    monkeypatch.setenv("CITIZENSHARES_GUIDE_HOSTED", "1")
    monkeypatch.setattr(guide, "HOSTED_DAY_LIMIT", 1)
    assert api.post(ENDPOINT, json=body, base_url=host, environ_base=remote).status_code == 200
    limited = api.post(ENDPOINT, json=body, base_url=host, environ_base=remote)
    assert limited.status_code == 200 and isinstance(limited.json, dict)
    assert limited.json["mode"] == "local" and limited.json["sources"]
    assert len(calls) == 1
    monkeypatch.setattr(guide, "MINUTE_LIMIT", 1)
    limited = api.post(ENDPOINT, json=body, environ_base=LOCAL)
    assert limited.status_code == 200 and isinstance(limited.json, dict)
    assert limited.json["mode"] == "local" and limited.json["sources"]
    assert len(calls) == 1


def test_api_validation(api: Client) -> None:
    assert api.post("/different").status_code == 404
    assert api.get(ENDPOINT).status_code == 405
    assert api.post(ENDPOINT, data="text").status_code == 415
    assert (
        api.post(
            ENDPOINT, json={"question": "x"}, headers={"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    invalid_questions: tuple[object, ...] = (
        [],
        {},
        {"question": 2},
        {"question": " "},
        {"question": "x" * 801},
        {"question": "x", "id": 2},
    )
    for invalid in invalid_questions:
        assert api.post(ENDPOINT, json=invalid).status_code == 400
    assert api.post(ENDPOINT, json={"question": "x" * 16384}).status_code == 413


@pytest.mark.parametrize("outcome", ["valid", "profiles_only", "missing_minimum"])
def test_financial_comparison_requires_exact_minimums_and_both_versioned_offers(
    api: Client,
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    question = "Compare the minimum subscriptions and risks for Mill roof solar and Village grocery"
    source_ids = ["offer:mill-roof:3", "offer:village-grocery:2"]
    lookup = tool_call("read_offer_terms", "terms", {"project_ids": ["mill-roof"]})
    expected = (
        "Mill roof solar has a €25 minimum and a risk of expensive roof repairs. "
        "Village grocery has a €20 minimum and could lose money on spoiled stock."
    )
    payloads: list[dict[str, Any]] = []

    def exchange(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        payloads.append(payload)
        if len(payloads) == 1:
            assert payload["tool_choice"] == {"type": "function", "name": "read_offer_terms"}
            assert '["mill-roof", "village-grocery"]' in payload["instructions"]
            if outcome == "profiles_only":
                # Simulate the observed premature answer after only a project search.
                return completed(
                    tool_call("search_projects", "search", {"query": "mill roof and grocery"})
                )
            return completed(lookup)
        result = json.loads(payload["input"][2]["output"])
        retrieved = result.get("offers", []) + result["related_requested_offers"]
        assert [o["source_id"] for o in retrieved] == source_ids
        assert [o["minimum_subscription"] for o in retrieved] == ["€25", "€20"]
        if outcome == "profiles_only":
            return completed(
                answer(
                    "Minimums are unavailable.", ["project:mill-roof", "project:village-grocery"]
                )
            )
        if outcome == "missing_minimum":
            # Capital targets containing the minimum as a numeric prefix cannot pass validation.
            return completed(answer("The targets are €25,000 and €20,000.", source_ids))
        return completed(answer(expected, source_ids))

    mock_model(monkeypatch, exchange)
    response = ask(api, question)
    assert [s["url"] for s in response["sources"]] == [
        "/projects/mill-roof/offer?version=3",
        "/projects/village-grocery/offer?version=2",
    ]
    if outcome == "valid":
        assert len(payloads) == 2 and response["mode"] == "openai"
        assert response["answer"] == expected
    else:
        assert len(payloads) == 3 and response["mode"] == "local"
        for value in ("€20", "€25", "roof defect", "grocery"):
            assert value in response["answer"].lower()
        assert "unavailable" not in response["answer"]


def test_archived_guide_citations_still_resolve_after_single_share_update(tmp_path: Path) -> None:
    database = tmp_path / "catalog.sqlite3"
    catalog_file = PACKAGE / "village_map/projects.json"
    projects = json.loads(catalog_file.read_text())
    for project in projects:
        project.pop("region", None)
        project.pop("country", None)
        if project.get("offer_version"):
            project["offer_version"] = 1
    earlier_catalog = tmp_path / "earlier.json"
    earlier_catalog.write_text(json.dumps(projects))
    old = guide.PublicCatalog(OfferRepository(database, earlier_catalog, PACKAGE / "offers"))
    question = "Compare Mill roof solar and Village grocery"
    earlier = old.local_answer(question, old.offer_question(question))
    latest_repository = OfferRepository(database, catalog_file, PACKAGE / "offers")
    assert [s["url"] for s in earlier["sources"]] == [
        "/projects/mill-roof/offer?version=1",
        "/projects/village-grocery/offer?version=1",
    ]
    for project_id, old_units, old_minimum, latest in (
        ("mill-roof", 4, 100, 3),
        ("village-grocery", 3, 60, 2),
    ):
        original = latest_repository.offer(project_id, "1")
        assert original is not None and original["minimum_units"] == old_units
        assert f"€{old_minimum} minimum for {old_units} shares" in earlier["answer"]
        current = latest_repository.offer(project_id)
        assert (
            current is not None and current["version"] == latest and current["minimum_units"] == 1
        )

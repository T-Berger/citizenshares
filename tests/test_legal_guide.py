import json
from collections import deque
from pathlib import Path
from typing import Any

import httpx
import pytest
from werkzeug.test import Client

from citizienshares import guide
from citizienshares.map_server import create_app

ENDPOINT = "/api/v1/legal-guide"
HOST = "https://village.example"
PRIVACY = {"role": "founder", "question": "How should a startup handle GDPR and personal data?"}
INTAKE = "Which team will respond when a resident requests a copy of their data?"


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Client:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path / "accounts"))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "catalog.sqlite3"))
    monkeypatch.delenv("CITIZENSHARES_ORGANIZER_PASSWORD", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("CITIZENSHARES_GUIDE_HOSTED", raising=False)
    monkeypatch.setattr(guide, "_paid_questions", deque())
    return Client(create_app())


def ask(api: Client, body: dict[str, str]) -> dict[str, Any]:
    response = api.post(ENDPOINT, json=body, base_url=HOST)
    assert response.status_code == 200 and response.cache_control.no_store
    data = response.get_json()
    assert isinstance(data, dict)
    return data


def use_model(monkeypatch: pytest.MonkeyPatch, content: dict[str, str]) -> list[httpx.Request]:
    requests: list[httpx.Request] = []

    def exchange(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert str(request.url) == "https://api.openai.com/v1/responses"
        assert json.loads(request.content)["store"] is False
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "output": [{"type": "message", "role": "assistant", "content": [content]}],
            },
        )

    original = httpx.Client
    transport = httpx.MockTransport(exchange)
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder-no-network")
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: original(transport=transport, **kwargs))
    return requests


def test_legal_guide_is_reachable_from_project_guidance_and_authoring(api: Client) -> None:
    page = api.get("/legal-guide")
    assert page.status_code == 200 and page.mimetype == "text/html"
    for path in ("/guide", "/projects/new"):
        assert 'href="/legal-guide' in api.get(path).get_data(as_text=True)


def test_local_privacy_checklist_has_sourced_actions_for_each_role(api: Client) -> None:
    edpb = "https://www.edpb.europa.eu/sme/learn-the-basics/data-protection-basics_en"
    actions = []
    for role in ("organizer", "founder"):
        data = ask(api, {**PRIVACY, "role": role})
        assert data["mode"] == "local"
        privacy = [topic for topic in data["topics"] if topic["source"]["url"] == edpb]
        assert len(privacy) == 1
        topic = privacy[0]
        assert topic["source"]["label"]
        for field in ("title", "action", "question"):
            assert isinstance(topic[field], str) and topic[field].strip()
        actions.append(topic["action"])
    assert actions[0] != actions[1]


@pytest.mark.parametrize(
    "invalid",
    [
        {"question": "GDPR"},
        {"role": "investor", "question": "GDPR"},
        {"role": "founder", "question": " "},
        {**PRIVACY, "project_id": "village-grocery"},
    ],
)
def test_rejects_invalid_legal_intake(api: Client, invalid: dict[str, str]) -> None:
    response = api.post(ENDPOINT, json=invalid)
    assert response.status_code == 400 and response.cache_control.no_store


def test_hosted_ai_selects_reviewed_topics_only_with_opt_in_and_budget(
    api: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests = use_model(
        monkeypatch,
        {
            "type": "output_text",
            "text": json.dumps({"topic_ids": ["privacy"], "intake_question": INTAKE}),
        },
    )
    local = ask(api, PRIVACY)
    assert local["mode"] == "local" and "intake_question" not in local and not requests
    monkeypatch.setenv("CITIZENSHARES_GUIDE_HOSTED", "1")
    monkeypatch.setattr(guide, "HOSTED_DAY_LIMIT", 1)
    result = ask(api, PRIVACY)
    assert result["mode"] == "openai" and len(result["topics"]) == 1
    assert result["intake_question"] == INTAKE
    topic = result["topics"][0]
    assert topic in local["topics"]
    payload = json.loads(requests[0].content)
    assert "intake_question" in payload["text"]["format"]["schema"]["required"]
    model_input = json.loads(payload["input"])
    assert model_input["role"] == PRIVACY["role"] and model_input["question"] == PRIVACY["question"]
    assert topic["action"] in payload["instructions"]
    public = api.post("/api/v1/guide", json={"question": "Mill roof solar"}, base_url=HOST)
    assert isinstance(public.json, dict) and public.json["mode"] == "local"
    assert ask(api, PRIVACY) == local
    assert len(requests) == 1


def test_pasted_key_is_rejected_before_transmission(
    api: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests = use_model(monkeypatch, {"type": "refusal", "refusal": "Unexpected request"})
    monkeypatch.setenv("CITIZENSHARES_GUIDE_HOSTED", "1")
    key_example = "sk-" + "placeholder" * 4
    response = api.post(ENDPOINT, json={**PRIVACY, "question": f"My key is {key_example}"})
    assert response.status_code == 400 and not requests
    assert key_example not in response.get_data(as_text=True)


@pytest.mark.parametrize(
    "content",
    [
        {"type": "output_text", "text": "{invalid json"},
        {
            "type": "output_text",
            "text": json.dumps({"topic_ids": ["invented-topic"], "intake_question": INTAKE}),
        },
        {"type": "output_text", "text": '{"topic_ids":["privacy"]}'},
        {
            "type": "output_text",
            "text": json.dumps(
                {"topic_ids": ["privacy"], "intake_question": "Visit https://invented.example?"}
            ),
        },
        {"type": "refusal", "refusal": "Cannot select topics."},
    ],
)
def test_unusable_model_selection_returns_local_checklist(
    api: Client, monkeypatch: pytest.MonkeyPatch, content: dict[str, str]
) -> None:
    local = ask(api, PRIVACY)
    requests = use_model(monkeypatch, content)
    monkeypatch.setenv("CITIZENSHARES_GUIDE_HOSTED", "1")
    assert ask(api, PRIVACY) == local and len(requests) == 1

import json
from collections import deque
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import pytest
from werkzeug.test import Client

from citizienshares import guide
from citizienshares.map_server import create_app

ENDPOINT = "/api/v1/legal-guide"
HOST = "https://village.example"
PRIVACY = {
    "role": "founder",
    "jurisdiction": "germany",
    "question": "How should a startup handle GDPR and personal data?",
}
INTAKE = "Which team will respond when a resident requests a copy of their data?"
PLANNING = {
    "role": "organizer",
    "jurisdiction": "ireland",
    "workflow": "project_plan",
    "question": "What people, fees and permissions should we plan for a fictional village market?",
}
PLAN_TASKS = [
    {
        "milestone": "Confirm the proposed use of the market site",
        "owner": "Project organizer",
        "preparation": "Prepare a site sketch and list the proposed market dates.",
        "cost_to_check": "Ask the planning office about application fees and staff review time.",
    },
    {
        "milestone": "Estimate the ongoing market administration budget",
        "owner": "Treasurer",
        "preparation": "List the recurring permits and who will track their renewal.",
        "cost_to_check": "Check renewal fees and the cost of record keeping.",
    },
]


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


def test_guests_get_role_specific_privacy_actions_without_an_account(
    api: Client, tmp_path: Path
) -> None:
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
    assert not (tmp_path / "accounts").exists()


@pytest.mark.parametrize(
    ("code", "official_domain"),
    [
        ("undecided", "loc.gov"),
        ("france", "gouv.fr"),
        ("germany", "bund.de"),
        ("ireland", "cro.ie"),
        ("uk", "gov.uk"),
        ("other", "loc.gov"),
    ],
)
def test_jurisdiction_card_includes_local_action_and_public_sources(
    api: Client, code: str, official_domain: str
) -> None:
    response = ask(api, {**PRIVACY, "jurisdiction": code})
    card = response["jurisdiction"]
    assert all(
        isinstance(card[field], str) and card[field].strip()
        for field in ("title", "action", "question")
    )
    sources = card["sources"]
    assert all(source["label"] and source["url"].startswith("https://") for source in sources)
    hosts = {urlsplit(source["url"]).hostname for source in sources}
    assert any(
        host and (host == official_domain or host.endswith("." + official_domain)) for host in hosts
    )


def test_older_clients_get_the_undecided_jurisdiction(api: Client) -> None:
    legacy = {"role": "founder", "question": "Who regulates equity crowdfunding?"}
    result = ask(api, legacy)
    assert result == ask(api, {**legacy, "jurisdiction": "undecided"})
    assert all(
        urlsplit(topic["source"]["url"]).hostname == "guides.loc.gov" for topic in result["topics"]
    )


def test_scic_formation_is_a_french_planning_option(api: Client) -> None:
    body = {**PLANNING, "jurisdiction": "france", "question": "How would we form a SCIC?"}
    plan = ask(api, body)
    assert "legifrance.gouv.fr" in plan["topics"][0]["source"]["url"]
    assert "founding members" in plan["tasks"][0]["milestone"]
    assert all(
        "SCIC" not in row["title"]
        for row in ask(api, {**body, "jurisdiction": "germany"})["topics"]
    )
    guide_page = api.get("/legal-guide").get_data(as_text=True)
    assert 'id="french-solar-scic"' in guide_page and 'href="/cooperatives"' in guide_page


def test_uk_privacy_and_equity_cite_the_appropriate_uk_authorities(api: Client) -> None:
    result = ask(
        api,
        {
            **PRIVACY,
            "jurisdiction": "uk",
            "question": "Who oversees privacy and equity crowdfunding?",
        },
    )
    hosts = {urlsplit(topic["source"]["url"]).hostname for topic in result["topics"]}
    assert "ico.org.uk" in hosts and "www.fca.org.uk" in hosts
    assert all(host and host.endswith(".uk") for host in hosts)
    assert "ESMA" not in json.dumps(result["topics"])
    assert "ORIAS" not in json.dumps(result["topics"])


def test_organizer_can_prepare_a_project_brief_as_a_guest(api: Client) -> None:
    result = ask(api, {"role": "organizer", "question": "How do I start a village project?"})
    briefs = [topic for topic in result["topics"] if topic["title"] == "Prepare the project brief"]
    assert len(briefs) == 1 and briefs[0]["source"]["url"] == "/projects/new"


@pytest.mark.parametrize(
    "invalid",
    [
        {"question": "GDPR"},
        {"role": "investor", "question": "GDPR"},
        {"role": "founder", "question": " "},
        {**PRIVACY, "project_id": "village-grocery"},
        {**PRIVACY, "jurisdiction": "invented"},
        {**PRIVACY, "jurisdiction": None},
        {**PRIVACY, "jurisdiction": ["uk"]},
    ],
)
def test_rejects_invalid_legal_intake(api: Client, invalid: dict[str, object]) -> None:
    response = api.post(ENDPOINT, json=invalid)
    assert response.status_code == 400 and response.cache_control.no_store


def test_hosted_ai_selects_reviewed_topics_only_with_opt_in_and_budget(
    api: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = {**PRIVACY, "jurisdiction": "uk"}
    requests = use_model(
        monkeypatch,
        {
            "type": "output_text",
            "text": json.dumps({"topic_ids": ["privacy"], "intake_question": INTAKE}),
        },
    )
    local = ask(api, body)
    assert local["mode"] == "local" and "intake_question" not in local and not requests
    monkeypatch.setenv("CITIZENSHARES_GUIDE_HOSTED", "1")
    monkeypatch.setattr(guide, "HOSTED_DAY_LIMIT", 1)
    result = ask(api, body)
    assert result["mode"] == "openai" and len(result["topics"]) == 1
    assert result["intake_question"] == INTAKE
    topic = result["topics"][0]
    assert topic in local["topics"]
    payload = json.loads(requests[0].content)
    assert "intake_question" in payload["text"]["format"]["schema"]["required"]
    model_input = json.loads(payload["input"])
    assert model_input["role"] == body["role"] and model_input["question"] == body["question"]
    assert model_input["jurisdiction"] == "uk"
    assert topic["action"] in payload["instructions"]
    assert topic["source"]["label"] in payload["instructions"]
    assert urlsplit(topic["source"]["url"]).hostname == "ico.org.uk"
    public = api.post("/api/v1/guide", json={"question": "Mill roof solar"}, base_url=HOST)
    assert isinstance(public.json, dict) and public.json["mode"] == "local"
    assert ask(api, body) == local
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


def test_local_work_plan_adds_usable_tasks_only_to_the_organizer_workflow(api: Client) -> None:
    plan = ask(api, PLANNING)
    assert plan["mode"] == "local" and plan["jurisdiction"]["sources"] and plan["topics"]
    assert 2 <= len(plan["tasks"]) <= 3
    for task in plan["tasks"]:
        assert set(task) == {"milestone", "owner", "preparation", "cost_to_check"}
        assert all(isinstance(value, str) and value.strip() for value in task.values())
        assert len(task["milestone"]) <= 180
    legal_only = {key: value for key, value in PLANNING.items() if key != "workflow"}
    for role in ("organizer", "founder"):
        assert "tasks" not in ask(api, {**legal_only, "role": role})


def test_model_generates_the_project_tasks_in_one_call(
    api: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    meeting = "Who will confirm how the village market can use the proposed site?"
    content = {"topic_ids": ["project_plan"], "intake_question": meeting, "tasks": PLAN_TASKS}
    requests = use_model(monkeypatch, {"type": "output_text", "text": json.dumps(content)})
    monkeypatch.setenv("CITIZENSHARES_GUIDE_HOSTED", "1")
    result = ask(api, PLANNING)
    assert len(requests) == 1 and result["mode"] == "openai"
    assert result["tasks"] == PLAN_TASKS and result["intake_question"] == meeting
    payload = json.loads(requests[0].content)
    assert "tasks" in payload["text"]["format"]["schema"]["required"]
    model_input = json.loads(payload["input"])
    assert model_input["question"] == PLANNING["question"]
    assert model_input["jurisdiction"] == "ireland" and model_input["role"] == "organizer"


@pytest.mark.parametrize(
    "tasks",
    [
        PLAN_TASKS[:1],
        [PLAN_TASKS[0], {**PLAN_TASKS[1], "milestone": "A" * 181}],
        [PLAN_TASKS[0], {**PLAN_TASKS[1], "cost_to_check": ""}],
        [PLAN_TASKS[0], {**PLAN_TASKS[1], "cost_to_check": "Set aside €500 for a permit."}],
        [PLAN_TASKS[0], {**PLAN_TASKS[1], "owner": "A named individual"}],
    ],
)
def test_invalid_model_tasks_restore_the_complete_local_plan(
    api: Client, monkeypatch: pytest.MonkeyPatch, tasks: list[dict[str, str]]
) -> None:
    local = ask(api, PLANNING)
    model = {"topic_ids": ["project_plan"], "intake_question": "Who owns the site?", "tasks": tasks}
    requests = use_model(monkeypatch, {"type": "output_text", "text": json.dumps(model)})
    monkeypatch.setenv("CITIZENSHARES_GUIDE_HOSTED", "1")
    assert ask(api, PLANNING) == local and len(requests) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"workflow": "unsupported"},
        {"role": "founder"},
        {"project_id": "fictional-market"},
        {"milestones": ["Existing draft entry"]},
    ],
)
def test_invalid_workflow_requests_are_rejected_before_contacting_the_model(
    api: Client, monkeypatch: pytest.MonkeyPatch, changes: dict[str, object]
) -> None:
    requests = use_model(monkeypatch, {"type": "refusal", "refusal": "Unexpected request"})
    monkeypatch.setenv("CITIZENSHARES_GUIDE_HOSTED", "1")
    response = api.post(ENDPOINT, json={**PLANNING, **changes}, base_url=HOST)
    assert response.status_code == 400 and not requests

"""Administrative preparation for proposed projects, including unpriced costs to investigate."""

import re
from typing import NamedTuple

from .offer_repository import Record


class Task(NamedTuple):
    milestone: str
    owner: str
    preparation: str
    cost_to_check: str


_SETUP = {
    "scic": Task(
        "Convene the prospective founding members of the French cooperative.",
        "Project organizer",
        "Prepare a role list covering beneficiaries, employees or eligible producers, "
        "and a third member category. Record the contribution each group proposes.",
        "Estimate the time to confirm each group's participation and review the draft statutes.",
    ),
    "project_plan": Task(
        "Prepare a project brief and agree who can authorize the first expense.",
        "Project organizer",
        "Bring the site sketch, proposed first step, draft budget and evidence of site access.",
        "Get a one-off quote for preparing the plans and estimate the team's hours before review.",
    ),
    "entity": Task(
        "Confirm which organization will sign the project contracts.",
        "Project organizer",
        "Gather its governing documents, the proposed signer and the decision to authorize work.",
        "Ask for a setup quote for registration and legal review, including expected lead time.",
    ),
    "shares": Task(
        "Arrange a review of the proposed share terms before inviting residents to invest.",
        "Project organizer",
        "Prepare the price, voting rights, risks, proposed issuer and provider for review.",
        "Ask counsel and the proposed partner for setup fees and estimated review time.",
    ),
    "donations": Task(
        "Agree the purpose, recipient and shortfall terms for the donation appeal.",
        "Fundraising lead",
        "Bring the recipient's confirmation, a draft appeal and the plan if the target is missed.",
        "Ask about one-off onboarding or review fees and how long approval could take.",
    ),
    "payments": Task(
        "Walk through one payment and refund with the proposed provider.",
        "Treasurer",
        "Diagram the accounts, recipient and release conditions. List what confirms a refund.",
        "Request a setup quote and allow staff time to rehearse a failed payment and a refund.",
    ),
    "privacy": Task(
        "Decide which resident records the team needs and who can access them.",
        "Privacy lead",
        "List each record's purpose, access and retention period. Draft the notice for residents.",
        "Estimate the one-off cost and staff time to review the notice and set up access.",
    ),
}

_PLANNING_OFFICES = {
    "france": "mairie",
    "germany": "local building office (Bauamt)",
    "ireland": "city or county council's planning department",
    "uk": "local planning authority for the project's UK nation",
}

_ONGOING = {
    "donations": Task(
        "Schedule a regular check of gift receipts, refunds and spending against the appeal.",
        "Treasurer",
        "Assign someone to check the provider statement against charity records and report gaps.",
        "Estimate monthly transaction fees and staff time for receipts and reconciliation.",
    ),
    "shares": Task(
        "Plan how shareholders will receive notices and project reports.",
        "Project secretary",
        "Agree who maintains the ownership record and prepares meeting notices after allotment.",
        "Ask for annual register and reporting costs and estimate staff time per reporting cycle.",
    ),
    "privacy": Task(
        "Schedule a review of access permissions and retention dates.",
        "Privacy lead",
        "Assign a contact for resident requests and document who reviews or removes each record.",
        "Estimate recurring secure storage costs and staff time for requests and record reviews.",
    ),
}
_ROUTINE = Task(
    "Set a review date for recurring administration costs.",
    "Treasurer",
    "Make a calendar of bookkeeping, reporting and any insurance or permit renewals to confirm.",
    "Get annual quotes where relevant and estimate monthly staff hours for keeping records.",
)


def local_tasks(topic_ids: list[str], jurisdiction: str) -> list[dict[str, str]]:
    office = _PLANNING_OFFICES.get(jurisdiction, "local planning office for the proposed site")
    permits = Task(
        "Check the permissions needed for the proposed site and activity.",
        "Project organizer",
        f"Bring a site sketch, the owner's permission and the planned use to the {office}.",
        "Ask about one-off application and drawing fees and the time to a written response.",
    )
    tasks = [permits if name == "jurisdiction" else _SETUP[name] for name in topic_ids[:2]]
    recurring = next((_ONGOING[name] for name in topic_ids if name in _ONGOING), _ROUTINE)
    return [task._asdict() for task in [*tasks, recurring]]


# Role labels keep individual names out of task ownership fields.
_OWNERS = (
    "Project organizer",
    "Project lead",
    "Project coordinator",
    "Planning lead",
    "Treasurer",
    "Fundraising lead",
    "Privacy lead",
    "Project secretary",
    "Finance lead",
    "Operations lead",
    "Site lead",
    "Legal adviser",
    "Accountant",
    "Volunteer coordinator",
)
_LIMITS = {"milestone": 180, "owner": 50, "preparation": 300, "cost_to_check": 240}
TASK_SCHEMA: Record = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            name: (
                {"type": "string", "enum": list(_OWNERS)} if name == "owner" else {"type": "string"}
            )
            for name in _LIMITS
        },
        "required": list(_LIMITS),
        "additionalProperties": False,
    },
}
_BAD_TEXT = re.compile(
    r"https?://|www\.|[<>@]|\]\(|\bsk-[\w-]{10,}|"
    r"[$€£¥]\s*\d|\b(?:usd|eur|gbp)\s*\d|\d\s*(?:usd|eur|gbp|pounds?|euros?|dollars?)\b|"
    r"\b(?:approval|permission|permit) (?:was |is |has been )?(?:granted|secured|guaranteed)\b|"
    r"\b(?:has been|was|already) (?:approved|filed|registered|granted|issued)\b",
    re.IGNORECASE,
)


def validated_tasks(value: object) -> list[dict[str, str]]:
    if not isinstance(value, list) or not 2 <= len(value) <= 3:
        raise ValueError("Invalid number of project tasks")
    tasks: list[dict[str, str]] = []
    milestones = set()
    for item in value:
        if not isinstance(item, dict) or item.keys() != _LIMITS.keys():
            raise ValueError("Invalid project task fields")
        task = {}
        for field, limit in _LIMITS.items():
            text = item[field]
            if (
                not isinstance(text, str)
                or not 1 <= len(text.strip()) <= limit
                or not text.isprintable()
                or _BAD_TEXT.search(text)
            ):
                raise ValueError("Invalid project task text")
            task[field] = text.strip()
        if task["owner"] not in _OWNERS or any(c.isdigit() for c in task["cost_to_check"]):
            raise ValueError("Invalid project task owner or priced cost")
        milestone = task["milestone"].casefold()
        if milestone in milestones:
            raise ValueError("Duplicate project milestone")
        milestones.add(milestone)
        tasks.append(task)
    return tasks

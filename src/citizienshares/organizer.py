"""Browser access and form conversion for the fictional offer publisher."""

import re
from pathlib import Path
from secrets import compare_digest, token_urlsafe

from werkzeug.exceptions import MethodNotAllowed, NotFound, RequestEntityTooLarge
from werkzeug.utils import send_file
from werkzeug.wrappers import Request, Response

from . import charity
from .accounts import account_database
from .offer_repository import TEXT_FIELDS, OfferConflictError, OfferRepository
from .practice_desk import handle_desk
from .responses import json_response, page_response

COOKIE_NAME = "citizenshares_organizer_csrf"
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def organizer_access(request: Request, password: str | None, local: bool) -> Response | None:
    loopback = request.remote_addr in {"127.0.0.1", "::1"} and re.fullmatch(
        r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]+)?", request.host
    )
    if password:
        if not request.is_secure and not loopback:
            return Response("Open the organizer form over HTTPS.", status=403)
        login = request.authorization
        if (
            login is not None
            and login.type == "basic"
            and login.username == "organizer"
            and compare_digest((login.password or "").encode(), password.encode())
        ):
            return None
        return Response(
            "Organizer sign-in required.",
            status=401,
            headers={"WWW-Authenticate": 'Basic realm="CitizenShares organizers", charset="UTF-8"'},
        )
    if local and loopback:
        return None
    return Response("Organizer publishing is unavailable.", status=404)


def csrf_token(request: Request) -> str:
    saved = request.cookies.get(COOKIE_NAME, "")
    return saved if TOKEN.fullmatch(saved) else token_urlsafe(32)


def valid_submission(request: Request) -> bool:
    cookie = request.cookies.get(COOKIE_NAME, "")
    supplied = request.headers.get("X-CSRF-Token", "")
    return (
        request.headers.get("Origin") == request.host_url.rstrip("/")
        and bool(TOKEN.fullmatch(cookie) and TOKEN.fullmatch(supplied))
        and compare_digest(cookie, supplied)
    )


def form_terms(payload: object) -> tuple[str, dict[str, object]]:
    if not isinstance(payload, dict):
        raise ValueError("Send the completed offer form.")

    def value(field: str) -> str:
        raw = payload.get(field, "")
        if not isinstance(raw, str) or re.search(r"[\ud800-\udfff]", raw):
            raise ValueError(f"Enter text for {field.replace('_', ' ')}.")
        return raw.strip()

    terms: dict[str, object] = {
        field: value(field) for field in TEXT_FIELDS if field not in {"offer_id", "project_name"}
    }
    for field in ("published_on", "closes_on"):
        terms[field] = value(field)
    for field in ("unit_price", "minimum_raise", "target"):
        amount = value(field)
        if not re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,2})?", amount):
            raise ValueError(f"Enter {field.replace('_', ' ')} in euros with up to two decimals.")
        whole, _, fraction = amount.partition(".")
        terms[field + "_minor"] = int(whole) * 100 + int(fraction.ljust(2, "0"))
    units = value("minimum_units")
    if not re.fullmatch(r"[0-9]{1,16}", units):
        raise ValueError("Enter the minimum subscription as a whole number of shares.")
    terms["minimum_units"] = int(units)
    terms["milestones"] = [
        line.strip() for line in value("milestones").splitlines() if line.strip()
    ]
    return value("project_id"), terms


def handle_organizer(
    request: Request,
    repository: OfferRepository,
    assets: dict[str, Path],
    *,
    password: str | None,
    local: bool,
) -> Response:
    denied = organizer_access(request, password, local)
    if denied is not None:
        return denied
    path = request.path
    if path == "/admin/practice" or path.startswith("/admin/practice/"):
        return handle_desk(request, repository, assets, csrf_valid=valid_submission(request))
    if match := re.fullmatch(r"/admin/projects/([\w-]+)/donations", path):
        if request.method != "PUT":
            raise MethodNotAllowed(valid_methods=["PUT"])
        if not valid_submission(request):
            return json_response({"error": "Reopen the organizer form and try again."}, 403)
        if request.mimetype != "application/json":
            return json_response({"error": "Send the donation setting as JSON."}, 415)
        request.max_content_length = 1024
        try:
            data = request.get_json(silent=True)
        except RequestEntityTooLarge:
            return json_response({"error": "Donation setting is too large."}, 413)
        if (
            not isinstance(data, dict)
            or set(data) != {"active"}
            or type(data["active"]) is not bool
        ):
            return json_response({"error": "Set active to true or false."}, 400)
        project = repository.project_detail(match[1])
        if project is None or project.get("source") == "public_reference":
            return json_response({"error": "Choose a village project with a practice appeal."}, 404)
        with account_database() as db:
            db.execute("BEGIN IMMEDIATE")
            charity.set_appeal_active(db, project, data["active"])
        return json_response({"active": data["active"]})
    if path == "/admin/offers":
        if request.method != "POST":
            raise MethodNotAllowed(valid_methods=["POST"])
        if not valid_submission(request):
            return json_response({"error": "Reopen the organizer form and try again."}, 403)
        if request.mimetype != "application/json":
            return json_response({"error": "Send the offer form as JSON."}, 415)
        request.max_content_length = 128 * 1024
        try:
            project_id, terms = form_terms(request.get_json(silent=True))
            offer = repository.create_offer(project_id, terms)
        except RequestEntityTooLarge:
            return json_response({"error": "Shorten the offer text and try again."}, 413)
        except OfferConflictError as error:
            return json_response({"error": str(error)}, 409)
        except ValueError as error:
            return json_response({"error": str(error)}, 400)
        offer_url = f"/projects/{project_id}/offer?version={offer['version']}"
        response = json_response(
            {"offer_url": offer_url, "compare_url": f"/offers/compare?project={project_id}"},
            201,
        )
        response.headers["Location"] = offer_url
        return response
    if request.method not in {"GET", "HEAD"}:
        raise MethodNotAllowed(valid_methods=["GET", "HEAD"])
    if path == "/admin/offers/context":
        token = csrf_token(request)
        projects = [{"id": p["id"], "name": p["name"]} for p in repository.eligible_projects()]
        with account_database() as db:
            active_ids = charity.active_project_ids(db)
        donation_projects = [
            {"id": p["id"], "name": p["name"], "active": p["id"] in active_ids}
            for p in repository.projects()
            if p.get("source") != "public_reference"
        ]
        response = json_response(
            {
                "projects": projects,
                "donation_projects": donation_projects,
                "donations_paused": charity.appeals_paused(),
                "csrf_token": token,
            }
        )
        response.set_cookie(
            COOKIE_NAME,
            token,
            path="/admin",
            httponly=True,
            secure=request.is_secure,
            samesite="Strict",
        )
        return response
    file = assets.get("/admin/admin.html" if path == "/admin/offers/new" else path)
    if file is None:
        raise NotFound()
    if file.suffix == ".html":
        return page_response(file)
    return send_file(file, request.environ)

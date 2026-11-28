"""Serve the packaged village map and read-only fictional offers."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from werkzeug.exceptions import MethodNotAllowed, NotFound
from werkzeug.serving import make_server
from werkzeug.utils import redirect, send_file
from werkzeug.wrappers import Request, Response

from citizienshares import charity, practice_agreements, practice_reporting
from citizienshares.accounts import (
    USERNAME,
    account_database,
    account_database_path,
    handle_accounts,
)
from citizienshares.charity_web import handle_charity
from citizienshares.donations import donation_page, handle_test_checkout
from citizienshares.guide import handle_guide
from citizienshares.idea_share import handle_idea_share
from citizienshares.mollie_share_page import project_page, share_checkout_page
from citizienshares.offer_demo import handle_offer_demo
from citizienshares.offer_repository import OfferRepository, Record
from citizienshares.organizer import handle_organizer
from citizienshares.resident_profile_page import resident_profile_page
from citizienshares.resident_profiles import public_profile
from citizienshares.responses import LAYOUT, json_response, page_response
from citizienshares.waitlist import handle_waitlist

if TYPE_CHECKING:
    from _typeshed.wsgi import WSGIApplication

PACKAGE = Path(__file__).resolve().parent
MAP_ASSETS = PACKAGE / "village_map"
OFFER_API = re.compile(r"/api/v1/projects/([^/]+)/offer(?:/versions/([1-9][0-9]*))?")
OFFER_PAGE = re.compile(r"/projects/([^/]+)/offer")


def _add_appeal_links(projects: list[Record]) -> None:
    active = charity.DEFAULT_ACTIVE_PROJECTS
    # A first-time directory visitor can browse before anyone creates a local ledger.
    if account_database_path().exists():
        with account_database() as db:
            active = frozenset(charity.active_project_ids(db))
    for project in projects:
        if project.get("source") != "public_reference":
            if link := charity.appeal_link(project["id"], active):
                project["appeal"] = link


def offer_repository() -> OfferRepository:
    configured_path = os.environ.get("CITIZENSHARES_DB_PATH")
    return OfferRepository(
        Path(configured_path).expanduser()
        if configured_path
        else account_database_path().with_name("offers.sqlite3"),
        MAP_ASSETS / "projects.json",
        PACKAGE / "offers",
    )


def create_app(
    *,
    local_preview: bool = False,
    local_organizer: bool = False,
    repository: OfferRepository | None = None,
) -> WSGIApplication:
    password = os.environ.get("CITIZENSHARES_ORGANIZER_PASSWORD")
    organizer_enabled = bool(password or local_organizer)
    if organizer_enabled and not os.environ.get("CITIZENSHARES_DB_PATH") and not local_preview:
        raise ValueError(
            "Configure persistent storage for organizer offers with CITIZENSHARES_DB_PATH."
        )
    if repository is None:
        repository = offer_repository()
    # Exclude private SQLite files even when storage is configured under the static root.
    database_files = {
        Path(str(file) + suffix)
        for file in (repository.database, account_database_path())
        for suffix in ("", "-journal", "-shm", "-wal")
    }
    # Only package assets are public. A co-located backup or registrar export stays private.
    public_files: dict[str, Path] = {}
    for name in (PACKAGE / "web-assets.txt").read_text(encoding="utf-8").splitlines():
        asset = MAP_ASSETS / name
        resolved = asset.resolve()
        if (
            asset.is_file()
            and resolved == MAP_ASSETS.resolve() / name
            and resolved not in database_files
        ):
            public_files["/" + name] = resolved
    if "/index.html" not in public_files:
        raise FileNotFoundError("The village map is missing from this installation.")
    public_files["/"] = public_files["/index.html"]

    public_files["/account"] = public_files["/account.html"]
    public_files["/cooperatives"] = public_files["/cooperatives.html"]
    public_files["/waitlist"] = public_files["/waitlist.html"]
    public_files["/ideas"] = public_files["/ideas.html"]
    public_files["/ideas/plan"] = public_files["/proposal-planner.html"]
    public_files["/projects/new"] = public_files["/new-project.html"]
    public_files["/projects/mill-roof/contracts"] = public_files["/solar-chain/index.html"]
    public_files["/offers/compare"] = public_files["/compare.html"]
    public_files["/guide"] = public_files["/guide.html"]
    public_files["/legal-guide"] = public_files["/legal-guide.html"]
    public_files["/donate"] = public_files["/donate.html"]
    categories = json.loads((MAP_ASSETS / "categories.json").read_text(encoding="utf-8"))
    labels = {category["id"]: category["label"] for category in categories}
    category_ids = frozenset(labels)
    profiles = json.loads((PACKAGE / "project_profiles.json").read_text(encoding="utf-8"))
    portfolios = {
        "resident-9ea8dcf44f1842f6bf01105c0f628f4b": (
            LAYOUT / "lindenmarkt-portfolio.html"
        ).read_text(encoding="utf-8")
    }

    @Request.application
    def application(request: Request) -> Response:
        path = request.path
        if path.startswith("/admin/"):
            response = handle_organizer(
                request, repository, public_files, password=password, local=local_organizer
            )
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response
        gift = handle_charity(request, repository)
        if gift is not None:
            return gift
        guide = handle_guide(request, repository, local_preview=local_preview)
        if guide is not None:
            guide.headers["Cache-Control"] = "no-store"
            return guide
        account_response = handle_accounts(request, repository, category_ids)
        if account_response is not None:
            return account_response
        donation_response = handle_test_checkout(request)
        if donation_response is not None:
            return donation_response
        waitlist_response = handle_waitlist(request)
        if waitlist_response is not None:
            return waitlist_response
        if request.method not in {"GET", "HEAD"}:
            raise MethodNotAllowed(valid_methods=["GET", "HEAD"])

        if resident := re.fullmatch(r"(/api/v1)?/residents/([^/]+)", path):
            username = resident[2]
            profile = None
            if USERNAME.fullmatch(username):
                with account_database() as db:
                    db.execute("BEGIN")
                    profile = public_profile(db, repository, username)
            if profile is None:
                response = (
                    json_response({"error": "Public resident profile not found."}, 404)
                    if resident[1]
                    else NotFound("Public resident profile not found.").get_response(
                        request.environ
                    )
                )
            else:
                response = json_response(profile) if resident[1] else resident_profile_page(profile)
            response.cache_control.no_store = True
            return response

        idea_share = handle_idea_share(request)
        if idea_share is not None:
            return idea_share
        if path in {"/village-square", "/village-square.html"}:
            return redirect("/ideas/plan", code=308)
        demo = handle_offer_demo(request, repository)
        if demo is not None:
            return demo
        if path == "/api/v1/practice/project-proceeds":
            try:
                totals = practice_reporting.directory_proceeds(account_database_path(), repository)
            except (OSError, sqlite3.Error):
                return json_response({"error": "Practice closing totals are unavailable."}, 503)
            return json_response({"currency": "EUR", "projects": totals})
        if match := re.fullmatch(r"/api/v1/projects/([\w-]+)/reporting", path):
            with account_database() as db:
                db.execute("BEGIN")
                report, status = practice_reporting.public_reporting(db, repository, match[1])
                response = json_response(report, status)
                response.cache_control.no_store = True
                return response
        if match := re.fullmatch(r"(/api/v1)?/projects/([\w-]+)/agreement", path):
            if not repository.has_project(match[2]):
                raise NotFound()
            if not match[1]:
                return page_response(public_files["/agreement.html"])
            with account_database() as db:
                return json_response({"decisions": practice_agreements.timeline(db, match[2])})
        if path != "/projects/new" and (
            detail := re.fullmatch(r"(/api/v1)?/projects/([\w-]+)", path)
        ):
            project_id = detail[2]
            project = repository.project_detail(project_id)
            if project is not None:
                if detail[1] is None:
                    return project_page(
                        public_files["/project.html"],
                        project,
                        repository,
                        organizer_enabled=organizer_enabled,
                        portfolio=portfolios.get(project_id, ""),
                    )
                project["category_label"] = labels[project["category"]]
                if "profile" not in project:
                    project["profile"] = profiles[project_id]
                _add_appeal_links([project])
                return json_response(project)
        if path == "/healthz":
            return Response('{"status":"ok"}\n', mimetype="application/json")
        if path == "/projects.json":
            projects = repository.projects()
            for entry in projects:
                if entry.get("source") == "concept" and (
                    milestones := profiles.get(entry["id"], {}).get("milestones")
                ):
                    entry["next_step"] = milestones[0]
            _add_appeal_links(projects)
            return json_response(projects)
        if path == "/api/v1/offers":
            return json_response(repository.current_offers())
        if match := OFFER_API.fullmatch(path):
            offer = repository.offer(match[1], match[2])
            if offer is not None:
                return json_response(offer)
        if match := OFFER_PAGE.fullmatch(path):
            if request.args.get("mollie_test") == "1" or "mollie_share" in request.args:
                return share_checkout_page(request, repository, match[1])
            version = request.args.get("version")
            if repository.offer(match[1]) is not None or (
                version
                and re.fullmatch("[1-9][0-9]*", version)
                and repository.offer(match[1], version) is not None
            ):
                return page_response(public_files["/offer.html"])
        file = public_files.get(path)
        if file is not None and file.is_file():
            if file.name == "donate.html":
                return donation_page(file)
            if file.suffix == ".html":
                return page_response(file, organizer_enabled=organizer_enabled)
            return send_file(file, request.environ, as_attachment=file.suffix == ".pdf")
        if path == "/api" or path.startswith("/api/"):
            return json_response({"error": "Not found"}, status=404)
        raise NotFound()

    return application


def serve_map(port: int, *, organizer: bool = False) -> int:
    try:
        app = create_app(local_preview=True, local_organizer=organizer)
        with make_server("127.0.0.1", port, app, threaded=True) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"Could not serve the village map on port {port}: {error}", file=sys.stderr)
        return 1
    return 0

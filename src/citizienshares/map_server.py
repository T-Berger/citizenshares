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
from werkzeug.utils import send_file
from werkzeug.wrappers import Request, Response

from citizienshares.accounts import account_database_path, handle_accounts
from citizienshares.offer_repository import OfferRepository
from citizienshares.organizer import handle_organizer
from citizienshares.responses import json_response

if TYPE_CHECKING:
    from _typeshed.wsgi import WSGIApplication

PACKAGE = Path(__file__).resolve().parent
MAP_ASSETS = PACKAGE / "village_map"
OFFER_API = re.compile(r"/api/v1/projects/([^/]+)/offer(?:/versions/([1-9][0-9]*))?")
OFFER_PAGE = re.compile(r"/projects/([^/]+)/offer")


def create_app(*, local_preview: bool = False, local_organizer: bool = False) -> WSGIApplication:
    configured_path = os.environ.get("CITIZENSHARES_DB_PATH")
    database = Path(configured_path).expanduser() if configured_path else None
    if database is None and local_preview:
        database = account_database_path().with_name("offers.sqlite3")
    password = os.environ.get("CITIZENSHARES_ORGANIZER_PASSWORD")
    organizer_enabled = bool(password or local_organizer)
    if organizer_enabled and database is None:
        raise ValueError(
            "Configure persistent storage for organizer offers with CITIZENSHARES_DB_PATH."
        )
    repository = OfferRepository(
        database,
        MAP_ASSETS / "projects.json",
        PACKAGE / "offers",
    )
    # Exclude private SQLite files even when storage is configured under the static root.
    database_files = {
        Path(str(file) + suffix)
        for file in (repository.database, account_database_path())
        for suffix in ("", "-journal", "-shm", "-wal")
    }
    public_files = {
        "/" + asset.relative_to(MAP_ASSETS).as_posix(): asset.resolve()
        for asset in MAP_ASSETS.rglob("*")
        if asset.is_file()
        and asset.resolve().is_relative_to(MAP_ASSETS)
        and asset.resolve() not in database_files
    }
    if "/index.html" not in public_files:
        raise FileNotFoundError("The village map is missing from this installation.")
    public_files["/"] = public_files["/index.html"]

    public_files["/account"] = public_files["/account.html"]
    public_files["/ideas"] = public_files["/ideas.html"]
    public_files["/offers/compare"] = public_files["/compare.html"]
    directory_page = (
        public_files["/"]
        .read_text(encoding="utf-8")
        .replace(
            "<!-- organizer-link -->",
            '<a class="compare-link" href="/admin/offers/new">Create an offer</a>'
            if organizer_enabled
            else "",
        )
    )

    categories = json.loads((MAP_ASSETS / "categories.json").read_text(encoding="utf-8"))
    labels = {category["id"]: category["label"] for category in categories}
    profiles = json.loads((PACKAGE / "project_profiles.json").read_text(encoding="utf-8"))
    projects = repository.projects()
    project_ids = frozenset(project["id"] for project in projects)
    project_records = {}
    for project in projects:
        project_id = project["id"]
        page = f"/projects/{project_id}"
        public_files[page] = public_files["/project.html"]
        project_records["/api/v1" + page] = {
            **project,
            "category_label": labels[project["category"]],
            "profile": profiles[project_id],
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
        account_response = handle_accounts(request, project_ids, repository.offer)
        if account_response is not None:
            return account_response
        if request.method not in {"GET", "HEAD"}:
            raise MethodNotAllowed(valid_methods=["GET", "HEAD"])

        if path in {"/", "/index.html"}:
            return Response(directory_page, mimetype="text/html")
        if path in project_records:
            profile = project_records[path].copy()
            profile.pop("offer_version", None)
            if current := repository.offer(profile["id"]):
                profile["offer_version"] = current["version"]
            return json_response(profile)
        if path == "/healthz":
            return Response('{"status":"ok"}\n', mimetype="application/json")
        if path == "/projects.json":
            return json_response(repository.projects())
        if path == "/api/v1/offers":
            return json_response(repository.current_offers())
        if match := OFFER_API.fullmatch(path):
            offer = repository.offer(match[1], match[2])
            if offer is not None:
                return json_response(offer)
        if match := OFFER_PAGE.fullmatch(path):
            version = request.args.get("version")
            if repository.offer(match[1]) is not None or (
                version
                and re.fullmatch("[1-9][0-9]*", version)
                and repository.offer(match[1], version) is not None
            ):
                return send_file(public_files["/offer.html"], request.environ)
        file = public_files.get(path)
        if file is not None and file.is_file():
            return send_file(file, request.environ)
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

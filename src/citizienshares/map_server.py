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

from citizienshares.offer_repository import OfferRepository

if TYPE_CHECKING:
    from _typeshed.wsgi import WSGIApplication

PACKAGE = Path(__file__).resolve().parent
MAP_ASSETS = PACKAGE / "village_map"
OFFER_API = re.compile(r"/api/v1/projects/([^/]+)/offer(?:/versions/([1-9][0-9]*))?")
OFFER_PAGE = re.compile(r"/projects/([^/]+)/offer")


def json_response(data: object, status: int = 200) -> Response:
    return Response(
        json.dumps(data, ensure_ascii=False) + "\n", status, mimetype="application/json"
    )


def create_app() -> WSGIApplication:
    configured_path = os.environ.get("CITIZENSHARES_DB_PATH")
    repository = OfferRepository(
        Path(configured_path).expanduser() if configured_path else None,
        MAP_ASSETS / "projects.json",
        PACKAGE / "offers",
    )
    # The configured file and its SQLite journals can be inside the public asset directory.
    database_files = {
        Path(str(repository.database) + suffix) for suffix in ("", "-journal", "-shm", "-wal")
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

    public_files["/offers/compare"] = public_files["/compare.html"]

    @Request.application
    def application(request: Request) -> Response:
        if request.method not in {"GET", "HEAD"}:
            raise MethodNotAllowed(valid_methods=["GET", "HEAD"])

        path = request.path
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


def serve_map(port: int) -> int:
    try:
        with make_server("127.0.0.1", port, create_app(), threaded=True) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"Could not serve the village map on port {port}: {error}", file=sys.stderr)
        return 1
    return 0

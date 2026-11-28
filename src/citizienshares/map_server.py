"""Serve the packaged village map and read-only fictional offers."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from werkzeug.exceptions import MethodNotAllowed, NotFound
from werkzeug.serving import make_server
from werkzeug.utils import send_file
from werkzeug.wrappers import Request, Response

if TYPE_CHECKING:
    from _typeshed.wsgi import WSGIApplication

PACKAGE = Path(__file__).resolve().parent
MAP_ASSETS = PACKAGE / "village_map"


def create_app() -> WSGIApplication:
    public_files = {
        "/" + asset.relative_to(MAP_ASSETS).as_posix(): asset.resolve()
        for asset in MAP_ASSETS.rglob("*")
        if asset.is_file() and asset.resolve().is_relative_to(MAP_ASSETS)
    }
    if "/index.html" not in public_files:
        raise FileNotFoundError("The village map is missing from this installation.")
    public_files["/"] = public_files["/index.html"]

    catalog = json.loads((MAP_ASSETS / "projects.json").read_text(encoding="utf-8"))
    for project in catalog:
        if (current := project.get("offer_version")) is None:
            continue
        project_id = project["id"]
        page = f"/projects/{project_id}/offer"
        api = f"/api/v1{page}"
        public_files[page] = public_files["/offer.html"]
        for version in range(1, current + 1):
            record = PACKAGE / "offers" / project_id / f"{version}.json"
            public_files[f"{api}/versions/{version}"] = record
        public_files[api] = public_files[f"{api}/versions/{current}"]

    @Request.application
    def application(request: Request) -> Response:
        if request.method not in {"GET", "HEAD"}:
            raise MethodNotAllowed(valid_methods=["GET", "HEAD"])

        path = request.path
        if path == "/healthz":
            return Response('{"status":"ok"}\n', mimetype="application/json")
        file = public_files.get(path)
        if file is not None and file.is_file():
            return send_file(file, request.environ)
        if path == "/api" or path.startswith("/api/"):
            return Response('{"error":"Not found"}\n', status=404, mimetype="application/json")
        raise NotFound()

    return application


def serve_map(port: int) -> int:
    try:
        with make_server("127.0.0.1", port, create_app(), threaded=True) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        print(f"Could not serve the village map on port {port}: {error}", file=sys.stderr)
        return 1
    return 0

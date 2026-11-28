"""Serve the packaged village map and read-only fictional offers on localhost."""

import json
import sys
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

PACKAGE = Path(__file__).resolve().parent
MAP_ASSETS = PACKAGE / "village_map"


class VillageServer(ThreadingHTTPServer):
    def __init__(self, port: int) -> None:
        self.offer_files: dict[str, Path] = {}
        self.offer_pages: set[str] = set()
        catalog = json.loads((MAP_ASSETS / "projects.json").read_text(encoding="utf-8"))
        for project in catalog:
            if (current := project.get("offer_version")) is None:
                continue
            project_id = project["id"]
            page = f"/projects/{project_id}/offer"
            api = f"/api/v1{page}"
            self.offer_pages.add(page)
            for version in range(1, current + 1):
                record = PACKAGE / "offers" / project_id / f"{version}.json"
                self.offer_files[f"{api}/versions/{version}"] = record
            self.offer_files[api] = self.offer_files[f"{api}/versions/{current}"]
        handler = partial(VillageRequestHandler, directory=MAP_ASSETS)
        super().__init__(("127.0.0.1", port), handler)


class VillageRequestHandler(SimpleHTTPRequestHandler):
    server: VillageServer

    def json_response(self, body: bytes, status: HTTPStatus = HTTPStatus.OK) -> BytesIO:
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        return BytesIO(body)

    def send_head(self) -> BinaryIO | None:
        path = self.path.partition("?")[0]
        if path == "/healthz":
            return self.json_response(b'{"status":"ok"}\n')
        if path == "/api" or path.startswith("/api/"):
            record = self.server.offer_files.get(path)
            if record is not None and record.is_file():
                return self.json_response(record.read_bytes())
            return self.json_response(b'{"error":"Not found"}\n', HTTPStatus.NOT_FOUND)

        if path == "/":
            self.path = "/index.html"
        elif path in self.server.offer_pages:
            self.path = "/offer.html"
        asset = Path(self.translate_path(self.path)).resolve()
        if not asset.is_relative_to(MAP_ASSETS) or not asset.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return None
        return super().send_head()


def serve_map(port: int) -> int:
    if not (MAP_ASSETS / "index.html").is_file():
        print("The village map is missing from this installation.", file=sys.stderr)
        return 1

    try:
        with VillageServer(port) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        print(f"Could not serve the village map on port {port}: {error}", file=sys.stderr)
        return 1
    return 0

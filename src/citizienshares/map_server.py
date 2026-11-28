"""Serve the village map bundled in the Python package."""

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def serve_map(port: int) -> int:
    assets = Path(__file__).with_name("village_map")
    if not (assets / "index.html").is_file():
        print("The village map is missing from this installation.", file=sys.stderr)
        return 1

    handler = partial(SimpleHTTPRequestHandler, directory=assets)
    try:
        with ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        print(f"Could not serve the village map on port {port}: {error}", file=sys.stderr)
        return 1
    return 0

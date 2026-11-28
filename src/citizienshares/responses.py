"""HTTP responses shared by the catalog and organizer views."""

import json

from werkzeug.wrappers import Response


def json_response(data: object, status: int = 200) -> Response:
    return Response(
        json.dumps(data, ensure_ascii=False) + "\n", status, mimetype="application/json"
    )

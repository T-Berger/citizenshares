"""Organizer-only HTTP entry points for the local simulated payment provider."""

import re
import sqlite3
from pathlib import Path

from werkzeug.exceptions import MethodNotAllowed, NotFound, RequestEntityTooLarge
from werkzeug.wrappers import Request, Response

from .accounts import account_database
from .offer_repository import OfferRepository, Record
from .practice_settlement import operate
from .responses import json_response, page_response

BASE = "/admin/practice"


def handle_desk(
    request: Request, repository: OfferRepository, assets: dict[str, Path], *, csrf_valid: bool
) -> Response:
    if request.path == BASE:
        if request.method not in {"GET", "HEAD"}:
            raise MethodNotAllowed(valid_methods=["GET", "HEAD"])
        return page_response(assets["/admin/practice.html"])
    action = request.path.removeprefix(BASE + "/")
    reading = action in {"report", "snapshot", "allotments"}
    if not reading and action not in {"payment", "close", "return"}:
        raise NotFound()
    allowed = ("GET", "HEAD") if reading else ("POST",)
    if request.method not in allowed:
        raise MethodNotAllowed(valid_methods=list(allowed))
    data: Record = {}
    if reading:
        if action in {"snapshot", "allotments"}:
            versions = request.args.getlist("version")
            projects = request.args.getlist("project_id")
            if (
                len(projects) != 1
                or len(versions) != 1
                or not re.fullmatch(r"[1-9][0-9]{0,15}", versions[0])
            ):
                return json_response(
                    {"error": "Choose one project and a positive archived version."}, 400
                )
            data = {"project_id": projects[0], "version": int(versions[0])}
    else:
        if not csrf_valid:
            return json_response({"error": "Reload the organizer desk and try again."}, 403)
        if request.mimetype != "application/json":
            return json_response({"error": "Send the simulated instruction as JSON."}, 415)
        request.max_content_length = 8192
        try:
            payload = request.get_json(silent=True)
        except RequestEntityTooLarge:
            return json_response({"error": "The instruction is too large."}, 413)
        except RecursionError:
            payload = None
        if not isinstance(payload, dict):
            return json_response({"error": "Send the simulated instruction as a JSON object."}, 400)
        data = payload
    try:
        with account_database() as db:
            db.execute("BEGIN" if reading else "BEGIN IMMEDIATE")
            result, status = operate(db, repository, action, data)
    except ValueError as exc:
        return json_response({"error": str(exc)}, 400)
    except (sqlite3.DatabaseError, OSError):
        return json_response({"error": "The practice desk is temporarily unavailable."}, 503)
    response = json_response(result, status)
    if action == "allotments" and status == 200:
        response.headers["Content-Disposition"] = 'attachment; filename="practice-allotments.json"'
    return response

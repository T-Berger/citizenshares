"""Store opt-ins for one CitizenShares launch email and private withdrawal links."""

import argparse
import hashlib
import os
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlsplit

from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.wrappers import Request, Response

from .accounts import account_database
from .responses import json_response

JOIN = "/api/v1/waitlist"
WITHDRAW = JOIN + "/withdraw"
CODE = re.compile(r"[0-9a-f]{64}")
LOCAL = re.compile(r"[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+)*")
LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")
SCHEMA = """
CREATE TABLE IF NOT EXISTS launch_waitlist (
    code_hash BLOB NOT NULL PRIMARY KEY,
    email TEXT UNIQUE,
    consented_at INTEGER,
    consent_version TEXT,
    CHECK ((email IS NULL) = (consented_at IS NULL)),
    CHECK ((email IS NULL) = (consent_version IS NULL))
)
"""


def _email(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip(" ")
    local, _, domain = value.rpartition("@")
    if len(value) > 254 or len(local) > 64 or not LOCAL.fullmatch(local):
        return None
    labels = domain.split(".")
    if len(labels) < 2 or not all(LABEL.fullmatch(label) for label in labels):
        return None
    return value.lower()


def _reply(data: dict[str, str], status: int = 200) -> Response:
    response = json_response(data, status)
    response.cache_control.no_store = True
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def handle_waitlist(request: Request) -> Response | None:
    if request.path not in {JOIN, WITHDRAW}:
        return None
    if request.method != "POST":
        response = _reply({"error": "Use the waitlist form to submit a request."}, 405)
        response.allow = ["POST"]
        return response
    secure = request.is_secure or urlsplit(request.host_url).hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }
    origin = (
        "https://" + request.host.removesuffix(":443") if secure else request.host_url.rstrip("/")
    )
    if (
        request.headers.get("X-CSRF-Protection") != "1"
        or request.headers.get("Origin", origin) != origin
    ):
        return _reply({"error": "Submit the form on the CitizenShares waitlist page."}, 403)
    if request.mimetype != "application/json":
        return _reply({"error": "Send a JSON request."}, 415)
    request.max_content_length = 2048
    try:
        data = request.get_json(silent=True)
    except RequestEntityTooLarge:
        return _reply({"error": "The waitlist request is too large."}, 413)
    except RecursionError:
        data = None
    joining = request.path == JOIN
    fields = {"code", "email", "consent"} if joining else {"code"}
    if not isinstance(data, dict) or set(data) != fields:
        return _reply({"error": "The waitlist request is incomplete."}, 400)
    code = data["code"]
    if not isinstance(code, str) or not CODE.fullmatch(code):
        return _reply({"error": "A valid private removal code is required."}, 400)
    email = _email(data.get("email"))
    if joining and (not email or data["consent"] is not True):
        return _reply({"error": "Enter your email and consent to one launch notification."}, 400)
    code_hash = hashlib.sha256(code.encode("ascii")).digest()
    try:
        with account_database() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(SCHEMA)
            if joining:
                # A repeat request must never replace the original requester's removal code.
                inserted = db.execute(
                    "INSERT INTO launch_waitlist VALUES (?, ?, unixepoch(), 'launch-email-v1') "
                    "ON CONFLICT DO NOTHING",
                    (code_hash, email),
                )
                if inserted.rowcount == 0:
                    # A duplicate from a second browser must also stay inert after withdrawal.
                    db.execute(
                        "INSERT INTO launch_waitlist(code_hash) VALUES (?) ON CONFLICT DO NOTHING",
                        (code_hash,),
                    )
            else:
                # Keep only the random code hash so a replay cannot recreate a withdrawn opt-in.
                db.execute(
                    "UPDATE launch_waitlist SET email=NULL, consented_at=NULL, "
                    "consent_version=NULL WHERE code_hash=?",
                    (code_hash,),
                )
    except (OSError, sqlite3.Error):
        return _reply({"error": "The waitlist is temporarily unavailable. Please try again."}, 503)
    return _reply({"message": "Your request has been received."})


def export_contacts(output: Path) -> None:
    """Write the current opt-ins, one address per line, to a new private file."""
    with account_database() as db:
        db.execute("BEGIN")
        db.execute(SCHEMA)
        contacts = db.execute(
            "SELECT email FROM launch_waitlist WHERE email IS NOT NULL ORDER BY email"
        )
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
                for (email,) in contacts:
                    file.write(email + "\n")
        except BaseException:
            output.unlink()
            raise


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Manage CitizenShares launch notification opt-ins."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="Write current opt-ins to a new private file.")
    export.add_argument("output", type=Path, help="New output file, one email address per line.")
    args = parser.parse_args()
    try:
        export_contacts(args.output)
    except FileExistsError:
        print(
            "Choose a new output file. An existing file will not be overwritten.", file=sys.stderr
        )
        return 1
    except (OSError, sqlite3.Error):
        print(
            "Could not export the waitlist. Check the data and output directories.", file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

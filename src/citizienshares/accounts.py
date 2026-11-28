"""Resident accounts and private project bookmarks stored on the local volume."""

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import TypeGuard
from urllib.parse import urlsplit

from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.wrappers import Request, Response

from . import (
    charity,
    community,
    contributions,
    cooperatives,
    demand_checks,
    mollie_shares,
    participation,
    practice_agreements,
    practice_closing,
    practice_payments,
    practice_receipts,
    practice_register,
    practice_register_chain,
    practice_reporting,
    practice_settlement,
    project_suggestions,
    scic_workflow,
    trial_reports,
)
from .offer_repository import OfferRepository, ProjectConflictError

BASE = "/api/v1/account"
COOKIE = "citizenshares_session"
SESSION_SECONDS = 7 * 24 * 60 * 60
RATE_SECONDS = 10 * 60
BODY_LIMIT = 4096
USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{2,31}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
# Unknown users incur the same password-check cost as known users.
DUMMY_HASH = "scrypt:32768:8:1$unregistered$" + "0" * 128

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT COLLATE NOCASE NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash BLOB PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS saved (
    user_id INTEGER NOT NULL REFERENCES users(id),
    project TEXT NOT NULL, PRIMARY KEY (user_id, project)
);
CREATE TABLE IF NOT EXISTS attempts (
    bucket BLOB PRIMARY KEY, total INTEGER NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS attempts_expiry ON attempts(expires);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value BLOB NOT NULL);
INSERT OR IGNORE INTO settings VALUES ('rate_key', randomblob(32));
"""


def account_database_path() -> Path:
    configured = os.environ.get("CITIZENSHARES_DATA_DIR")
    volume = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
    if configured:
        directory = Path(configured).expanduser()
    elif volume:
        directory = Path(volume) / "citizenshares"
    else:
        directory = Path.home() / ".local/share/citizenshares"
    return (directory / "accounts.sqlite3").resolve()


@contextmanager
def account_database() -> Iterator[sqlite3.Connection]:
    path = account_database_path()
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version < 5:
            # Each migration can safely be retried when workers race on first use.
            db.executescript(
                "BEGIN IMMEDIATE;\n"
                + (SCHEMA if version == 0 else "")
                + (participation.SCHEMA if version < 2 else "")
                + (practice_receipts.SCHEMA if version < 3 else "")
                + (practice_receipts.WITHDRAWAL_SCHEMA if version < 4 else "")
                + practice_payments.SCHEMA
                + practice_closing.SCHEMA
                + practice_register.SCHEMA
                + practice_register_chain.SCHEMA
                + practice_agreements.SCHEMA
                + community.SCHEMA
                + charity.SCHEMA
                + "PRAGMA user_version = 5; COMMIT;"
            )
        if version < 6:
            db.executescript(
                "BEGIN IMMEDIATE;\n" + cooperatives.SCHEMA + "PRAGMA user_version = 6; COMMIT;"
            )
        if version < 7:
            db.executescript(
                "BEGIN IMMEDIATE;\n"
                + project_suggestions.SCHEMA
                + "PRAGMA user_version = 7; COMMIT;"
            )
        if version < 8:
            db.executescript(
                "BEGIN IMMEDIATE;\n" + scic_workflow.SCHEMA + "PRAGMA user_version = 8; COMMIT;"
            )
        if version < 13:
            # The two histories used versions 9 and 10 for different tables.
            # Install both sets of additive schemas for databases from either history.
            db.executescript(
                "BEGIN IMMEDIATE;\n"
                + mollie_shares.SCHEMA
                + practice_reporting.VISIBILITY_SCHEMA
                + charity.APPEAL_SCHEMA
                + demand_checks.SCHEMA
                + contributions.SCHEMA
                + trial_reports.SCHEMA
                + "PRAGMA user_version = 13; COMMIT;"
            )
        with db:
            yield db


def _json(data: dict[str, object], status: int = 200) -> Response:
    response = Response(json.dumps(data), status=status, mimetype="application/json")
    response.cache_control.no_store = True
    return response


def _error(message: str, status: int) -> Response:
    return _json({"error": message}, status)


def _session(db: sqlite3.Connection, token_hash: bytes, now: int) -> sqlite3.Row | None:
    row: sqlite3.Row | None = db.execute(
        "SELECT users.* FROM sessions JOIN users ON users.id = sessions.user_id "
        "WHERE token_hash = ? AND expires > ?",
        (token_hash, now),
    ).fetchone()
    return row


def _state(db: sqlite3.Connection, user: sqlite3.Row | None, status: int = 200) -> Response:
    if user is None:
        return _json({"user": None, "saved_projects": []})
    saved = db.execute(
        "SELECT project FROM saved WHERE user_id = ? ORDER BY project", (user["id"],)
    )
    return _json(
        {"user": {"username": user["username"]}, "saved_projects": [row[0] for row in saved]},
        status,
    )


def _new_session(
    db: sqlite3.Connection,
    user: sqlite3.Row,
    previous: bytes,
    now: int,
    secure: bool,
    status: int = 200,
) -> Response:
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE token_hash = ? OR expires <= ?", (previous, now))
    db.execute(
        "INSERT INTO sessions VALUES (?, ?, ?)",
        (hashlib.sha256(token.encode()).digest(), user["id"], now + SESSION_SECONDS),
    )
    response = _state(db, user, status)
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_SECONDS,
        path=BASE,
        secure=secure,
        httponly=True,
        samesite="Lax",
    )
    return response


def _rate_limit(
    db: sqlite3.Connection, action: str, username: str, peer: str, now: int
) -> Response | None:
    """Reserve an attempt atomically before doing any password work."""
    key = db.execute("SELECT value FROM settings WHERE name = 'rate_key'").fetchone()[0]
    db.execute("DELETE FROM attempts WHERE expires <= ?", (now,))
    # The peer address and attempted username are never stored in plain text.
    for identity, cap in [
        (f"peer:{peer}", 12 if action == "register" else 60),
        (f"user:{username.lower()}", 8),
    ]:
        bucket = hmac.digest(key, f"{action}:{identity}".encode(), "sha256")
        attempt = db.execute(
            "INSERT INTO attempts VALUES (?, 1, ?) ON CONFLICT(bucket) DO UPDATE "
            "SET total = total + 1 WHERE total < ?",
            (bucket, now + RATE_SECONDS, cap),
        )
        if attempt.rowcount == 0:
            response = _error("Too many attempts. Try again in ten minutes.", 429)
            response.headers["Retry-After"] = str(RATE_SECONDS)
            return response
    return None


def _valid_password(value: object) -> TypeGuard[str]:
    return (
        isinstance(value, str)
        and 12 <= len(value) <= 128
        and not re.search(r"[\ud800-\udfff]", value)
    )


def _change_account(
    db: sqlite3.Connection,
    request: Request,
    action: str,
    data: dict[str, object],
    token_hash: bytes,
    secure: bool,
    now: int,
) -> Response:
    user = _session(db, token_hash, now)
    if action in {"register", "login"}:
        username = data.get("username")
        password = data.get("password")
        if (
            set(data) != {"username", "password"}
            or not isinstance(username, str)
            or not USERNAME.fullmatch(username)
        ):
            return _error(
                "Use 3–32 letters, digits, hyphens or underscores. Start with a letter or digit.",
                400,
            )
        if not _valid_password(password):
            return _error("Use a password with 12–128 characters.", 400)
        blocked = _rate_limit(db, action, username, request.remote_addr or "local", now)
        if blocked is not None:
            return blocked
        account = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if action == "register":
            if account is not None:
                return _error("That username is unavailable.", 409)
            db.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, generate_password_hash(password, method="scrypt")),
            )
            account = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            return _new_session(db, account, token_hash, now, secure, 201)
        known_hash = account["password_hash"] if account is not None else DUMMY_HASH
        if not check_password_hash(known_hash, password) or account is None:
            return _error("Incorrect username or password.", 401)
        return _new_session(db, account, token_hash, now, secure)

    if action == "logout":
        if data:
            return _error("Expected an empty JSON object.", 400)
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        response = _state(db, None)
        response.delete_cookie(COOKIE, path=BASE, secure=secure, httponly=True, samesite="Lax")
        return response
    if user is None:
        return _error("Sign in to manage your account.", 401)
    if action == "password":
        old, new = data.get("current_password"), data.get("new_password")
        if (
            set(data) != {"current_password", "new_password"}
            or not _valid_password(old)
            or not _valid_password(new)
        ):
            return _error(
                "Enter the current password and a new password of 12–128 characters.", 400
            )
        blocked = _rate_limit(db, action, user["username"], request.remote_addr or "local", now)
        if blocked is not None:
            return blocked
        if not check_password_hash(user["password_hash"], old):
            return _error("The current password is incorrect.", 403)
        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (generate_password_hash(new, method="scrypt"), user["id"]),
        )
        db.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
        return _new_session(db, user, token_hash, now, secure)
    if data:
        return _error("Expected an empty JSON object.", 400)
    project = action.removeprefix("saved/")
    if request.method == "PUT":
        db.execute("INSERT OR IGNORE INTO saved VALUES (?, ?)", (user["id"], project))
    else:
        db.execute("DELETE FROM saved WHERE user_id = ? AND project = ?", (user["id"], project))
    return _state(db, user)


def _resident_projects(
    request: Request,
    repository: OfferRepository,
    category_ids: frozenset[str],
    token_hash: bytes,
    data: dict[str, object],
) -> Response:
    if not token_hash:
        return _error("Sign in to manage your projects.", 401)
    with account_database() as db:
        user = _session(db, token_hash, int(time.time()))
        if user is None:
            return _error("Sign in to manage your projects.", 401)
        username = user["username"]
        if request.method in {"GET", "HEAD"}:
            projects = repository.resident_projects(username)
            active = charity.active_project_ids(db)
            for project in projects:
                project["donations_active"] = project["id"] in active
            return _json({"projects": projects, "donations_paused": charity.appeals_paused()})
    if request.headers.get("X-Draft-Owner", username) != username:
        return _error("Your signed-in account changed. Reopen the draft with its owner.", 409)
    try:
        project = repository.publish_project(username, data, category_ids)
    except ProjectConflictError as error:
        return _error(str(error), 409)
    except ValueError as error:
        return _error(str(error), 400)
    path = "/projects/" + project["id"]
    response = _json({"id": project["id"], "name": project["name"], "project_url": path}, 201)
    response.headers["Location"] = path
    return response


def handle_accounts(
    request: Request,
    repository: OfferRepository,
    category_ids: frozenset[str],
) -> Response | None:
    if request.path != BASE and not request.path.startswith(BASE + "/"):
        return None
    action = request.path[len(BASE) :].removeprefix("/")
    withdrawal = re.fullmatch(r"practice-receipts/(CS-[0-9a-f]{32})/withdraw", action)
    visibility = re.fullmatch(r"investor-visibility/([A-Za-z0-9_-]+)", action)
    participation_methods = participation.allowed_methods(action)
    community_route = community.ROUTE.fullmatch(action)
    cooperative_route = cooperatives.ROUTE.fullmatch(action)
    suggestion_route = project_suggestions.ROUTE.fullmatch(action)
    mollie_route = mollie_shares.ROUTE.fullmatch(action)
    contribution_route = contributions.ROUTE.fullmatch(action)
    donation_setting = re.fullmatch(r"projects/([A-Za-z0-9_-]+)/donations", action)
    trial_report = re.fullmatch(r"projects/([A-Za-z0-9_-]+)/trial-report", action)
    resident_project_route = (
        suggestion_route or contribution_route or donation_setting or trial_report
    )
    allowed: tuple[str, ...]
    if request.path == BASE or action in {"practice-settlement", "holdings", "investor-visibility"}:
        allowed = ("GET", "HEAD")
    elif visibility:
        allowed = ("PUT",)
    elif action in {"projects", "practice-receipts"}:
        allowed = ("GET", "HEAD", "POST")
    elif participation_methods:
        allowed = participation_methods
    elif cooperative_route:
        allowed = cooperatives.methods(cooperative_route)
    elif mollie_route:
        allowed = ("GET", "HEAD") if mollie_route[1] else ("POST",)
    elif suggestion_route:
        allowed = project_suggestions.methods(suggestion_route)
    elif contribution_route:
        allowed = ("PUT",) if contribution_route[2] else ("GET", "HEAD", "POST")
    elif donation_setting:
        allowed = ("PUT",)
    elif trial_report:
        allowed = ("GET", "HEAD", "PUT")
    elif community_route and repository.has_project(community_route[1]):
        allowed = community.methods(community_route)
    elif withdrawal or action in {"register", "login", "logout", "password"}:
        allowed = ("POST",)
    elif action.startswith("saved/") and repository.has_project(action.removeprefix("saved/")):
        allowed = ("PUT", "DELETE")
    elif request.method == "DELETE" and re.fullmatch(r"saved/[A-Za-z0-9_-]+", action):
        # Residents can remove a previously saved project after it leaves the catalog.
        allowed = ("DELETE",)
    else:
        return _error("Account resource not found.", 404)
    if request.method not in allowed:
        response = _error("Method not allowed.", 405)
        response.allow.update(allowed)
        return response

    token = request.cookies.get(COOKIE, "")
    token_hash = hashlib.sha256(token.encode()).digest() if TOKEN.fullmatch(token) else b""
    reading = request.method in {"GET", "HEAD"}
    if reading and request.path == BASE and not token_hash:
        return _json({"user": None, "saved_projects": []})

    # Hosted browsers always use HTTPS, including through a TLS-terminating proxy.
    # An untrusted X-Forwarded-Proto or X-Forwarded-For header changes no decision.
    secure = request.is_secure or urlsplit(request.host_url).hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }
    data: dict[str, object] = {}
    if not reading:
        origin = ("https://" if secure else "http://") + request.host
        if secure:
            origin = origin.removesuffix(":443")
        if (
            request.headers.get("X-CSRF-Protection") != "1"
            or request.headers.get("Origin", origin) != origin
        ):
            return _error("A same-origin account request is required.", 403)
        if request.mimetype != "application/json":
            return _error("Send an application/json object.", 415)
        # Allow the full text lengths even with escaped Unicode in JSON.
        body_limit = {"ideas": 32_768, "projects": 65_536}.get(action, BODY_LIMIT)
        if cooperative_route or trial_report or (suggestion_route and suggestion_route[3]):
            body_limit = 32_768
        if suggestion_route and suggestion_route[3] == "/demand/decision":
            body_limit = 65_536
        if cooperative_route and cooperative_route["statutes"]:
            body_limit = 524_288
        body = request.stream.read(body_limit + 1)
        if len(body) > body_limit:
            return _error("The account request is too large.", 413)
        try:
            parsed = json.loads(body)
        except (ValueError, RecursionError):
            return _error("Invalid JSON object.", 400)
        if not isinstance(parsed, dict):
            return _error("Expected a JSON object.", 400)
        data = parsed
    try:
        if action == "projects":
            return _resident_projects(request, repository, category_ids, token_hash, data)
        with account_database() as db:
            if cooperative_route:
                cooperatives.prepare_governance(db)
            if not reading:
                # Serialize mutations, including credential verification and session rotation.
                db.execute("BEGIN IMMEDIATE")
            elif (
                cooperative_route
                or resident_project_route
                or action in {"practice-settlement", "holdings"}
            ):
                db.execute("BEGIN")
            now = int(time.time())
            if mollie_route:
                user = _session(db, token_hash, now)
                if user is None:
                    return _error("Sign in to use your private Mollie test checkout.", 401)
                if (
                    not reading
                    and request.headers.get("X-Draft-Owner", user["username"]) != user["username"]
                ):
                    return _error("Your signed-in account changed. Review the offer again.", 409)
                payload, status = mollie_shares.handle(
                    db, user["id"], data, repository, request, mollie_route[1], now
                )
                return _json(payload, status)
            if cooperative_route:
                user = _session(db, token_hash, now)
                if (
                    not reading
                    and user
                    and request.headers.get("X-Draft-Owner", user["username"]) != user["username"]
                ):
                    return _error("Your signed-in account changed. Reload the workspace.", 409)
                try:
                    payload, status = cooperatives.handle(
                        db, cooperative_route, request.method, data, user, now
                    )
                except ValueError as exc:
                    db.rollback()
                    return _error(str(exc), 400)
                if status >= 400 and not reading:
                    db.rollback()
                return _json(payload, status)
            if community_route or resident_project_route:
                user = _session(db, token_hash, now)
                if (
                    not reading
                    and user
                    and request.headers.get("X-Draft-Owner", user["username"]) != user["username"]
                ):
                    return _error("Your signed-in account changed. Reload the project.", 409)
                if resident_project_route:
                    project_id = resident_project_route[1]
                    author = repository.project_author(project_id)
                    project = repository.project_detail(project_id)
                    if (
                        author is None
                        or project is None
                        or project.get("source") == "public_reference"
                    ):
                        return _error("Resident project not found.", 404)
                    if donation_setting:
                        if user is None:
                            return _error("Sign in to manage your project's donations.", 401)
                        if user["username"] != author:
                            return _error("Only the project organizer can change donations.", 403)
                        if set(data) != {"active"} or type(data["active"]) is not bool:
                            return _error("Choose whether practice donations are active.", 400)
                        charity.set_appeal_active(db, project, data["active"])
                        return _json({"active": data["active"], "paused": charity.appeals_paused()})
                    if suggestion_route:
                        payload, status = project_suggestions.handle(
                            db, suggestion_route, request.method, author, data, user, now
                        )
                    elif project.get("source") != "resident":
                        return _error("Resident project not found.", 404)
                    elif trial_report:
                        payload, status = trial_reports.handle(
                            db, project_id, request.method, author, data, user, now
                        )
                    else:
                        assert contribution_route is not None
                        payload, status = contributions.handle(
                            db, contribution_route, request.method, author, data, user
                        )
                else:
                    assert community_route is not None
                    payload, status = community.handle(
                        db, community_route, request.method, data, user, now
                    )
                return _json(payload, status)
            if (
                action
                in {"practice-receipts", "practice-settlement", "holdings", "investor-visibility"}
                or withdrawal
                or visibility
            ):
                user = _session(db, token_hash, now)
                if user is None:
                    return _error("Sign in to manage your practice investments.", 401)
                if action == "holdings":
                    return _json(practice_reporting.holdings(db, user["id"]))
                if action == "investor-visibility":
                    return _json(practice_reporting.investor_visibility(db, user["id"]))
                if action == "practice-settlement":
                    return _json(practice_settlement.history(db, user["id"]))
                if reading:
                    return _json(practice_receipts.history(db, user["id"]))
                if request.headers.get("X-Draft-Owner", user["username"]) != user["username"]:
                    return _error(
                        "Your signed-in account changed. Review the investment again.", 409
                    )
                if visibility:
                    payload, status = practice_reporting.set_investor_visibility(
                        db, user["id"], visibility[1], data
                    )
                elif withdrawal:
                    if data:
                        return _error("Expected an empty JSON object.", 400)
                    payload, status = practice_receipts.withdraw(db, user["id"], withdrawal[1], now)
                else:
                    payload, status = practice_receipts.confirm(
                        db, user["id"], data, repository, now
                    )
                return _json(payload, status)
            if participation_methods:
                user = _session(db, token_hash, now)
                if action == "ideas" and request.method == "POST" and user is not None:
                    blocked = _rate_limit(
                        db, "ideas", user["username"], request.remote_addr or "local", now
                    )
                    if blocked is not None:
                        return blocked
                payload, status = participation.handle(
                    db,
                    action,
                    request.method,
                    data,
                    user["id"] if user else None,
                    request.args.get("before"),
                    repository.offer,
                )
                return _json(payload, status)
            if reading:
                return _state(db, _session(db, token_hash, now))
            return _change_account(db, request, action, data, token_hash, secure, now)
    except (sqlite3.OperationalError, OSError):
        return _error("Accounts are temporarily unavailable. Please try again.", 503)

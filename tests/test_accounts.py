import hashlib
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest
from werkzeug.test import Client

from citizienshares.accounts import BASE, COOKIE, RATE_SECONDS, SESSION_SECONDS
from citizienshares.map_server import create_app

HEADERS = {"X-CSRF-Protection": "1", "Origin": "http://localhost"}
FIRST = {"username": "Birch_Grove", "password": "three sunlit picnic tables"}
ANON: dict[str, object] = {"user": None, "saved_projects": []}


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "resident-data"
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(directory))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "catalog.sqlite3"))
    return directory


def test_private_bookmarks_survive_restart_and_are_isolated(store: Path) -> None:
    first = Client(create_app())
    assert first.get(BASE).get_json() == ANON
    assert not store.exists()
    created = first.post(f"{BASE}/register", json=FIRST, headers=HEADERS)
    assert created.status_code == 201
    assert created.get_json() == {"user": {"username": FIRST["username"]}, "saved_projects": []}
    assert created.cache_control.no_store
    scope = first.get_cookie(COOKIE, path=BASE)
    assert scope and scope.http_only and scope.same_site == "Lax" and not scope.secure
    with closing(sqlite3.connect(store / "accounts.sqlite3")) as db:
        assert db.execute("SELECT password_hash FROM users").fetchone()[0].startswith("scrypt:")
        assert (
            db.execute("SELECT token_hash FROM sessions").fetchone()[0]
            == hashlib.sha256(scope.value.encode()).digest()
        )
    project = f"{BASE}/saved/mill-roof"
    for _ in range(2):
        assert first.put(project, json={}, headers=HEADERS).get_json()["saved_projects"] == [
            "mill-roof"
        ]
    assert first.put(f"{BASE}/saved/unknown-project", json={}, headers=HEADERS).status_code == 404
    restarted = Client(create_app())
    restarted.set_cookie(COOKIE, scope.value, path=BASE)
    assert restarted.get(BASE).get_json()["saved_projects"] == ["mill-roof"]
    other = Client(create_app())
    assert (
        other.post(
            f"{BASE}/register", json=FIRST | {"username": "Other"}, headers=HEADERS
        ).get_json()["saved_projects"]
        == []
    )
    assert other.delete(project, json={}, headers=HEADERS).get_json()["saved_projects"] == []
    assert restarted.get(BASE).get_json()["saved_projects"] == ["mill-roof"]
    for _ in range(2):
        assert (
            restarted.delete(project, json={}, headers=HEADERS).get_json()["saved_projects"] == []
        )
    assert first.post(f"{BASE}/logout", json={}, headers=HEADERS).get_json() == ANON
    assert restarted.get(BASE).get_json() == ANON


def test_password_rotation_expires_other_sessions_and_preserves_saves(
    store: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = Client(create_app()), Client(create_app())
    first.post(f"{BASE}/register", json=FIRST, headers=HEADERS)
    assert (
        second.post(
            f"{BASE}/login", json=FIRST | {"username": "birch_grove"}, headers=HEADERS
        ).status_code
        == 200
    )
    first.put(f"{BASE}/saved/mill-roof", json={}, headers=HEADERS)
    change = {"current_password": FIRST["password"], "new_password": "new village passphrase"}
    url = f"{BASE}/password"
    assert (
        first.post(
            url, json=change | {"current_password": "incorrect guess"}, headers=HEADERS
        ).status_code
        == 403
    )
    assert first.get(BASE).get_json()["user"] is not None
    before = first.get_cookie(COOKIE, path=BASE)
    changed = first.post(url, json=change, headers=HEADERS)
    after = first.get_cookie(COOKIE, path=BASE)
    assert changed.status_code == 200 and changed.get_json()["saved_projects"] == ["mill-roof"]
    assert before and after and before.value != after.value
    assert second.get(BASE).get_json() == ANON
    assert second.post(url, json=change, headers=HEADERS).status_code == 401
    assert second.post(f"{BASE}/login", json=FIRST, headers=HEADERS).status_code == 401
    assert (
        second.post(
            f"{BASE}/login", json=FIRST | {"password": change["new_password"]}, headers=HEADERS
        ).status_code
        == 200
    )

    later = time.time() + SESSION_SECONDS + 1
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: later)
    assert first.get(BASE).get_json() == ANON


def test_request_guards_and_hosted_cookie(store: Path) -> None:
    client = Client(create_app())
    url = f"{BASE}/register"
    assert client.post(url, json=FIRST).status_code == 403
    assert (
        client.post(
            url, json=FIRST, headers=HEADERS | {"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    assert client.post(url, data=FIRST, headers=HEADERS).status_code == 415
    assert (
        client.post(
            url, data=b"{" + b" " * 4096, content_type="application/json", headers=HEADERS
        ).status_code
        == 413
    )
    assert (
        client.post(url, data=b"{", content_type="application/json", headers=HEADERS).status_code
        == 400
    )
    assert not store.exists()
    for payload in [
        {"username": "test", "password": "short"},
        FIRST | {"email": "unused"},
        FIRST | {"username": "a@b.example"},
    ]:
        assert client.post(url, json=payload, headers=HEADERS).status_code == 400
    # A TLS-terminating host can forward WSGI over HTTP with the original Host.
    hosted = client.post(
        url,
        base_url="http://village.example",
        json=FIRST,
        headers={"X-CSRF-Protection": "1", "Origin": "https://village.example"},
    )
    assert hosted.status_code == 201
    assert all(
        flag in hosted.headers["Set-Cookie"] for flag in ("HttpOnly", "SameSite=Lax", "Secure")
    )
    assert (
        client.post(
            url,
            base_url="http://village.example",
            json=FIRST,
            headers={
                "X-CSRF-Protection": "1",
                "Origin": "http://village.example",
                "X-Forwarded-Proto": "http",
            },
        ).status_code
        == 403
    )


def test_credential_attempts_are_bounded_and_recover(
    store: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    client = Client(create_app())
    initially = time.time()
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: initially)
    client.post(f"{BASE}/register", json=FIRST, headers=HEADERS)
    for _ in range(8):
        assert (
            client.post(
                f"{BASE}/login", json=FIRST | {"password": "incorrect guess"}, headers=HEADERS
            ).status_code
            == 401
        )
    limited = client.post(f"{BASE}/login", json=FIRST, headers=HEADERS)
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0
    for _ in range(7):
        assert client.post(f"{BASE}/register", json=FIRST, headers=HEADERS).status_code == 409
    assert client.post(f"{BASE}/register", json=FIRST, headers=HEADERS).status_code == 429
    monkeypatch.setattr("citizienshares.accounts.time.time", lambda: initially + RATE_SECONDS + 1)
    assert client.post(f"{BASE}/login", json=FIRST, headers=HEADERS).status_code == 200


def test_simultaneous_registration_creates_one_account(store: Path) -> None:
    def attempt(_: int) -> int:
        client = Client(create_app())
        return client.post(f"{BASE}/register", json=FIRST, headers=HEADERS).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(attempt, range(4))) == [201, 409, 409, 409]
    with closing(sqlite3.connect(store / "accounts.sqlite3")) as db:
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1

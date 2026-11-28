import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from werkzeug.test import Client

from citizienshares.accounts import account_database
from citizienshares.map_server import create_app
from citizienshares.waitlist import JOIN, WITHDRAW, export_contacts

HEADERS = {"X-CSRF-Protection": "1", "Origin": "http://localhost"}
ADDRESS = "neighbor@example.org"
ORIGINAL = {"email": ADDRESS, "consent": True, "code": "a" * 64}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Client:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    return Client(create_app())


def test_page_and_assets_are_public_but_contacts_are_private(client: Client) -> None:
    page = client.get("/waitlist")
    assert page.status_code == 200
    assert b'name="consent" type="checkbox" required' in page.data
    assert b'name="referrer" content="no-referrer"' in page.data
    for asset in ["/waitlist.js", "/waitlist.css", "/waitlist-village.jpg"]:
        assert client.get(asset).status_code == 200
    assert client.get(JOIN).status_code == 405
    assert client.get(WITHDRAW).status_code == 405
    assert client.get(JOIN + "/export").status_code == 404


def test_retries_and_duplicate_requests_keep_original_owner(client: Client, tmp_path: Path) -> None:
    first = client.post(JOIN, json=ORIGINAL, headers=HEADERS)
    assert first.status_code == 200 and first.cache_control.no_store
    retry = client.post(JOIN, json=ORIGINAL, headers=HEADERS)
    different = dict(ORIGINAL, email=ADDRESS.upper(), code="b" * 64)
    duplicate = client.post(JOIN, json=different, headers=HEADERS)
    assert first.data == duplicate.data == retry.data
    assert ADDRESS.encode() not in first.data
    outsider = client.post(WITHDRAW, json={"code": different["code"]}, headers=HEADERS)
    export_contacts(tmp_path / "optins")
    assert (tmp_path / "optins").read_text() == ADDRESS + "\n"
    owner = Client(create_app()).post(WITHDRAW, json={"code": ORIGINAL["code"]}, headers=HEADERS)
    again = client.post(WITHDRAW, json={"code": ORIGINAL["code"]}, headers=HEADERS)
    assert outsider.status_code == owner.status_code == again.status_code == 200
    assert outsider.data == owner.data == again.data
    assert client.post(JOIN, json=ORIGINAL, headers=HEADERS).data == first.data
    assert client.post(JOIN, json=different, headers=HEADERS).data == first.data
    export_contacts(tmp_path / "withdrawn")
    assert (tmp_path / "withdrawn").read_text() == ""
    renewed = client.post(JOIN, json=dict(ORIGINAL, code="c" * 64), headers=HEADERS)
    assert renewed.data == first.data
    export_contacts(tmp_path / "renewed")
    assert (tmp_path / "renewed").read_text() == ADDRESS + "\n"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "neighbor@"),
        ("email", "not an email"),
        ("email", "a..b@example.org"),
        ("email", "a@-example.org"),
        ("email", "a@example.org\nother@example.org"),
        ("email", "x" * 65 + "@example.org"),
        ("email", []),
        ("consent", False),
        ("consent", 1),
        ("code", "a" * 63),
    ],
)
def test_requires_email_explicit_consent_and_private_code(
    client: Client, field: str, value: object, tmp_path: Path
) -> None:
    body = {**ORIGINAL, field: value}
    assert client.post(JOIN, json=body, headers=HEADERS).status_code == 400
    export_contacts(tmp_path / "empty")
    assert (tmp_path / "empty").read_bytes() == b""


def test_waitlist_requests_are_private_and_bounded(client: Client) -> None:
    assert client.post(JOIN, json=ORIGINAL).status_code == 403
    headers = dict(HEADERS, Origin="https://different.example")
    assert client.post(JOIN, json=ORIGINAL, headers=headers).status_code == 403
    assert client.post(JOIN, data=ORIGINAL, headers=HEADERS).status_code == 415
    assert client.post(JOIN, json="x" * 3000, headers=HEADERS).status_code == 413
    assert client.post(WITHDRAW, json={"email": ADDRESS}, headers=HEADERS).status_code == 400


def test_simultaneous_signups_have_one_owner_and_one_contact(
    client: Client, tmp_path: Path
) -> None:
    def signup(i: int) -> bytes:
        # Each worker has its own HTTP client and database connection.
        response = Client(client.application).post(
            JOIN, json=dict(ORIGINAL, code=f"{i:064x}"), headers=HEADERS
        )
        assert response.status_code == 200
        return bytes(response.data)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(signup, range(12)))
    assert len(set(results)) == 1
    with account_database() as db:
        rows = db.execute("SELECT * FROM launch_waitlist WHERE email IS NOT NULL").fetchall()
    assert len(rows) == 1
    assert rows[0]["email"] == ADDRESS
    assert rows[0]["consented_at"] and rows[0]["consent_version"] == "launch-email-v1"
    assert len(rows[0]["code_hash"]) == 32
    export_contacts(tmp_path / "concurrent")
    assert (tmp_path / "concurrent").read_text() == ADDRESS + "\n"


def test_local_export_is_private_and_never_overwrites(client: Client, tmp_path: Path) -> None:
    client.post(JOIN, json=ORIGINAL, headers=HEADERS)
    output = tmp_path / "private-list"
    command = [sys.executable, "-m", "citizienshares.waitlist", "export", str(output)]
    run = subprocess.run(command, capture_output=True, check=True)
    assert run.stdout == run.stderr == b""
    assert output.read_text() == ADDRESS + "\n"
    assert os.stat(output).st_mode & 0o777 == 0o600
    output.write_text("keep this file")
    second = subprocess.run(command, capture_output=True)
    assert second.returncode == 1 and ADDRESS.encode() not in second.stderr
    assert output.read_text() == "keep this file"

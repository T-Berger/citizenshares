from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from PIL import Image
from werkzeug.test import Client

from citizienshares.accounts import BASE
from citizienshares.map_server import create_app

HEADERS = {"Origin": "http://localhost", "X-CSRF-Protection": "1"}
TITLE = 'A repair café for bikes & "odd jobs"'
BODY = "Could we open the old workshop on Saturdays? Bring your tools. </textarea>"


class PreviewParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "meta":
            key = values.get("property") or values.get("name")
            if key and (value := values.get("content")):
                self.meta[key] = value
        if tag == "a" and (href := values.get("href")):
            self.links.append(href)


@pytest.fixture
def published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Client, Client, str]:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "catalog.sqlite3"))
    app = create_app()
    owner = Client(app)
    account = {"username": "ElmLane", "password": "a fictional workshop password"}
    assert owner.post(f"{BASE}/register", json=account, headers=HEADERS).status_code == 201
    result = owner.post(f"{BASE}/ideas", json={"title": TITLE, "body": BODY}, headers=HEADERS)
    assert result.status_code == 201
    return owner, Client(app), f"/ideas/{result.get_json()['idea']['id']}"


def test_public_link_preview_and_platform_destinations(
    published: tuple[Client, Client, str],
) -> None:
    _, visitor, path = published
    response = visitor.get(
        path + "?ref=neighbors",
        base_url="http://village.example",
        headers={"X-Forwarded-Host": "elsewhere.example"},
    )
    assert response.status_code == 200
    page = PreviewParser()
    page.feed(response.get_data(as_text=True))
    url = "https://village.example" + path
    assert TITLE in page.meta["og:title"]
    assert "old workshop" in page.meta["og:description"]
    assert page.meta["og:url"] == url
    assert page.meta["og:image"] == url + "/card/landscape.png"
    assert page.meta["twitter:card"] == "summary_large_image"
    assert page.meta["twitter:image"] == page.meta["og:image"]
    assert BODY not in response.get_data(as_text=True)
    composers = {
        parts.netloc: parse_qs(parts.query)
        for href in page.links
        if (parts := urlsplit(href)).scheme == "https"
    }
    assert composers["www.facebook.com"]["u"] == [url]
    assert composers["www.linkedin.com"]["url"] == [url]
    assert composers["x.com"] == {"url": [url], "text": [TITLE]}
    assert url in composers["wa.me"]["text"][0].split()


def test_public_cards_and_deleted_idea(published: tuple[Client, Client, str]) -> None:
    owner, visitor, path = published
    second = owner.post(
        f"{BASE}/ideas", headers=HEADERS, json={"title": "A tool library on Elm Lane", "body": BODY}
    ).get_json()["idea"]
    other_card = visitor.get(f"/ideas/{second['id']}/card/landscape.png")
    assert other_card.status_code == 200
    formats = {"landscape": (1200, 630), "square": (1080, 1080), "story": (1080, 1920)}
    for name, size in formats.items():
        card = visitor.get(f"{path}/card/{name}.png")
        assert card.status_code == 200 and card.mimetype == "image/png"
        if name == "landscape":
            assert card.data != other_card.data
        with Image.open(BytesIO(card.data)) as image:
            assert image.format == "PNG" and image.size == size
            image.verify()
    assert visitor.get(f"{path}/card/unknown.png").status_code == 404
    assert visitor.get("/ideas/9999999999999999999").status_code == 404
    assert visitor.post(path).status_code == 405
    assert owner.delete(BASE + path, json={}, headers=HEADERS).status_code == 200
    assert visitor.get(path).status_code == 404
    for name in formats:
        assert visitor.get(f"{path}/card/{name}.png").status_code == 404

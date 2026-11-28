"""Public permalinks and social cards for published village ideas."""

import re
import sqlite3
from datetime import datetime
from html import escape
from string import Template
from urllib.parse import quote, urlencode, urlsplit

from werkzeug.exceptions import NotFound, ServiceUnavailable
from werkzeug.wrappers import Request, Response

from .accounts import account_database
from .idea_cards import render_idea_card
from .participation import find_idea
from .responses import LAYOUT, page_response

IDEA_ROUTE = re.compile(r"/ideas/([1-9][0-9]{0,18})(?:/card/(landscape|square|story)\.png)?")


def _idea_page(request: Request, idea: sqlite3.Row) -> Response:
    # Production terminates TLS at the proxy. Only local previews use HTTP.
    origin = request.host_url.rstrip("/")
    if urlsplit(origin).hostname not in {"localhost", "127.0.0.1", "::1"}:
        origin = "https://" + request.host.removesuffix(":443")
    url = f"{origin}/ideas/{idea['id']}"
    title = idea["title"]
    description = " ".join(idea["body"].split())
    if len(description) > 200:
        description = description[:199].rstrip() + "…"
    caption = f"{title}\n\n{description}\n\nWould this work in your village? {url}"
    date = datetime.fromisoformat(idea["created_at"])
    values = {
        "idea_id": str(idea["id"]),
        "title": title,
        "body": idea["body"],
        "description": description,
        "caption": caption,
        "card_alt": f"“{title}” — a village idea on CitizenShares.",
        "username": idea["username"],
        "created_at": idea["created_at"],
        "date_label": f"{date.day} {date:%B %Y}",
        "idea_url": url,
        "landscape_url": f"{url}/card/landscape.png",
        "square_url": f"{url}/card/square.png",
        "story_url": f"{url}/card/story.png",
        "facebook_url": "https://www.facebook.com/sharer/sharer.php?" + urlencode({"u": url}),
        "linkedin_url": "https://www.linkedin.com/sharing/share-offsite/?"
        + urlencode({"url": url}),
        "x_url": "https://x.com/intent/tweet?" + urlencode({"text": title, "url": url}),
        "whatsapp_url": "https://wa.me/?" + urlencode({"text": caption}),
    }
    fields = {key: escape(value) for key, value in values.items()}
    fields["conversation_link"] = ""
    if project_id := idea["project_id"]:
        path = f"/projects/{quote(project_id, safe='')}#suggestion-{idea['id']}"
        fields["conversation_link"] = (
            f'<p class="project-conversation"><a href="{escape(path)}">'
            "View project conversation</a></p>"
        )
    page = page_response(LAYOUT / "idea-share.html")
    page.set_data(Template(page.get_data(as_text=True)).substitute(fields))
    return page


def handle_idea_share(request: Request) -> Response | None:
    match = IDEA_ROUTE.fullmatch(request.path)
    if match is None:
        return None
    try:
        with account_database() as db:
            idea = find_idea(db, int(match[1]))
    except (sqlite3.Error, OSError) as error:
        raise ServiceUnavailable("The village ideas board is temporarily unavailable.") from error
    if idea is None:
        raise NotFound("This village idea is no longer available.")
    if format_name := match[2]:
        response = Response(render_idea_card(idea["title"], format_name), mimetype="image/png")
    else:
        response = _idea_page(request, idea)
    # A removed idea and its card should disappear on the next visit.
    response.cache_control.no_cache = True
    return response

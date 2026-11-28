"""Render a resident's shared practice participation and public suggestions."""

from datetime import date
from html import escape
from string import Template

from werkzeug.wrappers import Response

from .offer_repository import Record
from .responses import LAYOUT, page_response


def _investment_item(investment: Record) -> str:
    name = escape(investment["project_name"])
    version = escape(str(investment["version"]))
    status = {
        "open": "Practice subscription · Open offer",
        "awaiting_closing": "Practice subscription · Awaiting closing decision",
        "successful": "Practice shares allocated at closing",
    }[investment["status"]]
    return (
        f'<li><h3><a href="{escape(investment["project_url"])}">{name}</a></h3>'
        f"<p>{status}</p>"
        f'<p><a href="{escape(investment["offer_url"])}" '
        f'aria-label="Offer terms for {name}, version {version}">'
        f"Offer terms · Version {version}</a></p></li>"
    )


def _suggestion_item(suggestion: Record) -> str:
    excerpt = " ".join(suggestion["body"].split())
    if len(excerpt) > 240:
        prefix = excerpt[:239]
        excerpt = (prefix.rsplit(" ", 1)[0] if " " in prefix else prefix) + "…"
    published = date.fromisoformat(suggestion["created_at"][:10])
    source = escape(suggestion["project_name"] or "Village ideas")
    return (
        f'<li><h3><a href="{escape(suggestion["source_url"])}">'
        f"{escape(suggestion['title'])}</a></h3>"
        f"<p>{escape(excerpt)}</p>"
        f'<p class="source">{source} · <time datetime="{published.isoformat()}">'
        f"{published.day} {published.strftime('%B %Y')}</time></p></li>"
    )


def resident_profile_page(profile: Record) -> Response:
    projects = "".join(_investment_item(item) for item in profile["investments"])
    suggestions = "".join(_suggestion_item(item) for item in profile["suggestions"])
    page = page_response(LAYOUT / "resident-profile.html")
    page.set_data(
        Template(page.get_data(as_text=True)).substitute(
            username=escape(profile["username"]),
            investments=(
                f'<ul role="list">{projects}</ul>'
                if projects
                else '<p class="empty">This resident has no shared practice projects.</p>'
            ),
            suggestions=(
                f'<ul role="list">{suggestions}</ul>'
                if suggestions
                else '<p class="empty">This resident has no public suggestions.</p>'
            ),
        )
    )
    page.cache_control.no_store = True
    return page
